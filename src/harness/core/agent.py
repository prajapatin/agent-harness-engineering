"""Core HarnessAgent: LangGraph-based agent with tool orchestration, guardrails, and verification."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from harness.core.config import HarnessConfig
from harness.core.llm_provider import LLMProvider
from harness.core.state import AgentState, VerificationResult
from harness.guardrails.input_guard import InputGuard
from harness.guardrails.output_guard import OutputGuard
from harness.memory.long_term import LongTermMemory
from harness.memory.short_term import ShortTermMemory
from harness.observability.tracer import HarnessTracer
from harness.tools.registry import ToolRegistry
from harness.verification.human_in_loop import HumanInTheLoop
from harness.verification.loops import VerificationLoop

logger = logging.getLogger(__name__)


class HarnessAgent:
    """Production-grade agent with full harness infrastructure.

    Wires together:
    - LLM provider (multi-model support)
    - Tool registry (dynamic tool orchestration)
    - Short-term memory (conversation checkpointing)
    - Long-term memory (semantic RAG)
    - Input/output guardrails
    - Verification loops (self-critique, retry)
    - Human-in-the-loop approval gates
    - Observability (LangFuse tracing)
    """

    def __init__(
        self,
        config: Optional[HarnessConfig] = None,
        system_prompt: str = "You are a helpful AI assistant.",
        tool_registry: Optional[ToolRegistry] = None,
        langfuse_prompt_name: Optional[str] = None,
    ) -> None:
        self.config = config or HarnessConfig()
        self.system_prompt = system_prompt
        self._langfuse_prompt_name = langfuse_prompt_name

        # Core components
        self.llm_provider = LLMProvider(self.config)
        self.tool_registry = tool_registry or ToolRegistry()

        # Memory
        self.short_term_memory = ShortTermMemory(self.config)
        self.long_term_memory = LongTermMemory(self.config)

        # Guardrails
        self.input_guard = InputGuard(self.config)
        self.output_guard = OutputGuard(self.config)

        # Verification
        self.verification_loop = VerificationLoop(
            llm=None,  # Set after LLM init
            max_retries=3,
            confidence_threshold=0.7,
        )
        self.human_in_loop = HumanInTheLoop()

        # Observability
        self.tracer = HarnessTracer(self.config)

        # Graph (compiled after initialization)
        self._graph = None
        self._llm = None
        self._current_thread_id: Optional[str] = None

    async def initialize(self) -> None:
        """Initialize all harness components."""
        logger.info("Initializing HarnessAgent...")

        # Initialize LLM
        self._llm = self.llm_provider.get_chat_model()

        # Bind tools to LLM if any registered
        lc_tools = self.tool_registry.to_langchain_tools()
        if lc_tools:
            self._llm = self._llm.bind_tools(lc_tools)

        # Initialize verification with LLM
        self.verification_loop.llm = self.llm_provider.get_chat_model(temperature=0.0)

        # Initialize memory
        await self.short_term_memory.initialize()
        self.long_term_memory.initialize()

        # Initialize observability
        self.tracer.initialize()

        # If a Langfuse prompt name is configured, always push the local
        # prompt as a new version so code changes take effect immediately.
        # The latest version in Langfuse will therefore always match the
        # code-defined system_prompt.
        if self._langfuse_prompt_name and self.tracer.enabled:
            self.tracer.create_or_update_prompt(
                self._langfuse_prompt_name,
                self.system_prompt,
            )
            logger.info(
                "Synced system_prompt to Langfuse prompt '%s'.",
                self._langfuse_prompt_name,
            )

        # Build the agent graph
        self._graph = self._build_graph()

        logger.info(
            "HarnessAgent initialized. Provider=%s, Tools=%d, Guardrails=%s",
            self.config.llm_provider.value,
            len(self.tool_registry),
            self.config.guardrails_enabled,
        )

    def _build_graph(self) -> Any:
        """Build the LangGraph agent graph with all harness nodes."""
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("input_guard", self._input_guard_node)
        workflow.add_node("retrieve_context", self._retrieve_context_node)
        workflow.add_node("agent", self._agent_node)
        workflow.add_node("approval_gate", self._approval_gate_node)
        workflow.add_node("tools", self._create_tool_node())
        workflow.add_node("output_guard", self._output_guard_node)
        workflow.add_node("verification", self._verification_node)

        # Set entry point
        workflow.set_entry_point("input_guard")

        # Define edges
        workflow.add_edge("input_guard", "retrieve_context")
        workflow.add_edge("retrieve_context", "agent")

        # Conditional: after agent, either call tools or go to output guard
        workflow.add_conditional_edges(
            "agent",
            self._should_use_tools,
            {
                "approval_gate": "approval_gate",
                "output_guard": "output_guard",
            },
        )

        # After approval gate, either proceed to tools or block with message
        workflow.add_conditional_edges(
            "approval_gate",
            self._approval_decision,
            {
                "tools": "tools",
                "output_guard": "output_guard",
            },
        )

        # After tools, go back to agent
        workflow.add_edge("tools", "agent")

        # After output guard, verify
        workflow.add_edge("output_guard", "verification")

        # After verification, either retry or finish
        workflow.add_conditional_edges(
            "verification",
            self._should_retry,
            {
                "retry": "agent",
                "end": END,
            },
        )

        # Compile with checkpointer for memory
        return workflow.compile(checkpointer=self.short_term_memory.saver)

    def _create_tool_node(self) -> ToolNode:
        """Create a LangGraph ToolNode from the registry."""
        lc_tools = self.tool_registry.to_langchain_tools()
        if lc_tools:
            return ToolNode(lc_tools)
        # Return a no-op node if no tools
        return ToolNode([])

    async def _input_guard_node(self, state: AgentState) -> dict:
        """Node: validate and sanitize user input."""
        messages = state["messages"]
        if not messages:
            return {}

        last_message = messages[-1]
        if not isinstance(last_message, HumanMessage):
            return {}

        user_input = last_message.content
        is_safe, sanitized, violations = self.input_guard.validate_and_sanitize(user_input)

        if not is_safe:
            violation_desc = "; ".join(v.description for v in violations)
            self.tracer.log_event(
                name="input_guard_blocked",
                level="WARNING",
                input={"user_input": user_input},
                output={"violations": violation_desc},
            )
            return {
                "messages": [
                    AIMessage(content=f"Input blocked by safety policy: {violation_desc}")
                ]
            }

        # If input was sanitized (different from original), replace the message
        if sanitized != user_input:
            logger.info("User input was sanitized before processing.")

        return {}

    async def _retrieve_context_node(self, state: AgentState) -> dict:
        """Node: retrieve relevant context from long-term memory."""
        messages = state["messages"]
        if not messages:
            return {}

        last_message = messages[-1]
        if not isinstance(last_message, HumanMessage):
            return {}

        # Query long-term memory for relevant context
        try:
            if self.long_term_memory.count() > 0:
                results = self.long_term_memory.query(last_message.content, n_results=3)
                if results:
                    context_parts = [r["document"] for r in results if r.get("document")]
                    if context_parts:
                        context = "\n\nRelevant context from memory:\n" + "\n---\n".join(
                            context_parts
                        )
                        return {
                            "messages": [
                                SystemMessage(content=context)
                            ]
                        }
        except Exception as e:
            logger.warning("Context retrieval failed: %s", e)

        return {}

    async def _agent_node(self, state: AgentState) -> dict:
        """Node: invoke the LLM with the current state."""
        messages = state["messages"]

        # Prepend system prompt if not already present
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=self.system_prompt)] + list(messages)

        # Get callbacks for observability
        callbacks = self.tracer.get_callbacks()

        response = await self._llm.ainvoke(messages, config={"callbacks": callbacks})
        logger.debug(
            "LLM response: tool_calls=%s, content_len=%d",
            [tc["name"] for tc in response.tool_calls] if response.tool_calls else None,
            len(response.content) if response.content else 0,
        )
        return {"messages": [response]}

    def _should_use_tools(self, state: AgentState) -> str:
        """Conditional edge: decide if the agent wants to call tools."""
        messages = state["messages"]
        last_message = messages[-1]

        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            return "approval_gate"
        return "output_guard"

    async def _approval_gate_node(self, state: AgentState) -> dict:
        """Node: check if any pending tool calls require human approval.

        If a tool has requires_approval=True, an approval request is created
        and the agent waits for resolution before proceeding.
        """
        messages = state["messages"]
        last_message = messages[-1]

        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            return {}

        # Check each tool call against the registry
        approval_tools = {
            t.name for t in self.tool_registry.get_tools_requiring_approval()
        }

        needs_approval = []
        for tc in last_message.tool_calls:
            if tc["name"] in approval_tools:
                # Skip if this tool was recently approved (prevents re-approval loop)
                if self.human_in_loop.has_recent_approval(tc["name"]):
                    logger.info(
                        "Tool '%s' has a recent approval — consuming and proceeding.",
                        tc["name"],
                    )
                    self.human_in_loop.consume_approval(tc["name"])
                else:
                    needs_approval.append(tc)

        if not needs_approval:
            return {}  # No approval needed (or already approved), proceed to tools

        # Create approval requests for each tool that needs it
        for tc in needs_approval:
            req = self.human_in_loop.create_request(
                action_type=tc["name"],
                description=(
                    f"Tool '{tc['name']}' requires human approval before execution. "
                    f"Arguments: {json.dumps(tc.get('args', {}), indent=2)}"
                ),
                details=tc.get("args", {}),
                thread_id=self._current_thread_id,
            )
            logger.info(
                "Approval request created: id=%s, tool=%s", req.id, tc["name"]
            )
            self.tracer.log_event(
                name="approval_request_created",
                level="WARNING",
                input={"tool": tc["name"], "args": tc.get("args", {})},
                output={"request_id": req.id},
                metadata={"tool": tc["name"]},
            )

        return {"awaiting_human_approval": True}

    def _approval_decision(self, state: AgentState) -> str:
        """Conditional edge: check if approval is pending or granted."""
        if not state.get("awaiting_human_approval"):
            return "tools"  # No approval was needed

        # Check if all pending requests are resolved
        pending = self.human_in_loop.get_pending_requests()
        if pending:
            # There are still unresolved requests — block tool execution
            # Return a message telling the user approval is needed
            return "output_guard"

        # All approved — proceed
        return "tools"

    async def _output_guard_node(self, state: AgentState) -> dict:
        """Node: validate agent output against safety policies."""
        # If we arrived here because approval is pending, inject an approval message
        if state.get("awaiting_human_approval"):
            pending = self.human_in_loop.get_pending_requests()
            if pending:
                details = []
                for req in pending:
                    details.append(
                        f"- **{req.action_type}**: {req.description} (approval id: `{req.id}`)"
                    )
                approval_msg = (
                    "The following actions require human approval before they can be executed:\n\n"
                    + "\n".join(details)
                    + "\n\nPlease approve or reject these requests in the Approvals tab."
                )

                # Add stub ToolMessages for each orphaned tool_call so the
                # LLM conversation history stays valid (OpenAI requires every
                # tool_call to have a corresponding ToolMessage).
                stub_messages: list = []
                for msg in reversed(state["messages"]):
                    if isinstance(msg, AIMessage) and msg.tool_calls:
                        for tc in msg.tool_calls:
                            stub_messages.append(
                                ToolMessage(
                                    content="Awaiting human approval.",
                                    tool_call_id=tc["id"],
                                )
                            )
                        break

                return {
                    "messages": stub_messages + [AIMessage(content=approval_msg)],
                    "awaiting_human_approval": False,
                }

        messages = state["messages"]
        last_message = messages[-1]

        if not isinstance(last_message, AIMessage):
            return {}

        is_safe, sanitized, violations = self.output_guard.validate_and_sanitize(
            last_message.content
        )

        if not is_safe or sanitized != last_message.content:
            return {"messages": [AIMessage(content=sanitized)]}

        return {}

    async def _verification_node(self, state: AgentState) -> dict:
        """Node: run self-critique verification on the agent's output."""
        messages = state["messages"]
        retry_count = state.get("retry_count", 0)

        # Skip verification for system-generated messages (approval prompts) and
        # responses that directly follow tool execution (tool results are
        # factual data; re-verifying them causes unnecessary retry loops).
        last_ai = None
        has_tool_results = False
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and last_ai is None:
                last_ai = msg
            elif isinstance(msg, ToolMessage):
                has_tool_results = True
                break
            elif isinstance(msg, HumanMessage):
                break

        skip_reason = None
        if last_ai and "require human approval" in (last_ai.content or "").lower():
            skip_reason = "Approval gate message — skip verification"
        elif has_tool_results:
            skip_reason = "Response follows tool execution — skip verification"

        if skip_reason:
            return {
                "verification_result": VerificationResult(
                    passed=True, reason=skip_reason, confidence=1.0
                ),
                "retry_count": retry_count,
            }

        if retry_count >= self.verification_loop.max_retries:
            return {"retry_count": retry_count}

        # Find the last user message and AI response
        user_request = ""
        ai_response = ""
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and not ai_response:
                ai_response = msg.content
            elif isinstance(msg, HumanMessage) and not user_request:
                user_request = msg.content
            if user_request and ai_response:
                break

        if not ai_response or not user_request:
            return {"retry_count": retry_count}

        result, should_proceed = await self.verification_loop.verify_and_gate(
            ai_response, user_request
        )

        self.tracer.log_event(
            name="verification_result",
            level="DEFAULT" if should_proceed else "WARNING",
            input={"user_request": user_request},
            output={
                "passed": result.passed,
                "confidence": result.confidence,
                "reason": result.reason,
            },
        )

        return {
            "verification_result": result,
            "retry_count": retry_count + (0 if should_proceed else 1),
            "awaiting_human_approval": result.requires_human_review,
        }

    def _should_retry(self, state: AgentState) -> str:
        """Conditional edge: decide if verification passed or needs retry."""
        verification = state.get("verification_result")
        retry_count = state.get("retry_count", 0)

        if verification and not verification.passed and retry_count < self.verification_loop.max_retries:
            return "retry"
        return "end"

    async def chat(
        self,
        message: str,
        thread_id: str = "default",
    ) -> str:
        """Send a message and get a response through the full harness pipeline.

        Args:
            message: User message
            thread_id: Conversation thread ID for memory continuity

        Returns:
            Agent response string
        """
        if not self._graph:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        self._current_thread_id = thread_id

        callbacks = self.tracer.get_callbacks()
        config = {
            "configurable": {"thread_id": thread_id},
            "callbacks": callbacks,
        }

        input_state = {
            "messages": [HumanMessage(content=message)],
            "current_tool": None,
            "verification_result": None,
            "retry_count": 0,
            "awaiting_human_approval": False,
            "metadata": {},
        }

        # Run the graph inside a Langfuse observation context so that
        # all LLM / tool spans are grouped under the thread's session.
        with self.tracer.observation_context(
            name="agent-chat",
            session_id=thread_id,
            input={"message": message, "thread_id": thread_id},
        ):
            result = await self._graph.ainvoke(input_state, config=config)

            # Extract the last AI message
            messages = result.get("messages", [])
            response_text = "No response generated."
            for msg in reversed(messages):
                if isinstance(msg, AIMessage):
                    response_text = msg.content
                    # Store in long-term memory for future RAG
                    self.long_term_memory.store(
                        text=f"Q: {message}\nA: {msg.content}",
                        metadata={"thread_id": thread_id, "type": "conversation"},
                    )
                    break

            self.tracer.update_trace_output({"response": response_text})

        self.tracer.flush()
        return response_text

    async def resume_after_approval(self, thread_id: str = "default", approved: bool = True) -> str:
        """Resume agent execution after a human approval decision.

        Re-invokes the graph on the same thread with a follow-up message,
        so the agent can proceed with (or acknowledge rejection of) the
        previously blocked tool calls.
        """
        if not self._graph:
            raise RuntimeError("Agent not initialized. Call initialize() first.")

        # Gather details of the approved/rejected requests so the LLM knows
        # exactly which tool call to re-execute.
        approved_details = []
        for req in self.human_in_loop._pending_requests.values():
            if req.status.value == "approved":
                approved_details.append(
                    f"Tool: {req.action_type}, Arguments: {json.dumps(req.details)}"
                )

        if approved:
            details_str = "\n".join(approved_details) if approved_details else "(see conversation history)"
            resume_msg = (
                "The human operator has APPROVED the pending action. "
                "You MUST now call the tool again with the exact same arguments to execute it. "
                "Do NOT just describe what will happen — actually invoke the tool.\n\n"
                f"Approved tool call details:\n{details_str}"
            )
        else:
            resume_msg = (
                "The human operator has REJECTED the pending action. "
                "Do NOT execute it. Acknowledge the rejection and suggest alternatives if appropriate."
            )

        return await self.chat(resume_msg, thread_id=thread_id)

    async def shutdown(self) -> None:
        """Graceful shutdown of all components."""
        await self.short_term_memory.shutdown()
        self.tracer.shutdown()
        logger.info("HarnessAgent shut down.")
