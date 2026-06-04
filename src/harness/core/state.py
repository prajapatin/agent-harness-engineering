"""Agent state schema for LangGraph-based harness agents."""

from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Annotated, Any, Optional, Sequence

from langchain_core.messages import BaseMessage


@dataclass
class VerificationResult:
    """Result of a verification check on agent output."""

    passed: bool
    reason: str
    confidence: float = 1.0
    requires_human_review: bool = False


class AgentState:
    """TypedDict-style state for LangGraph agent graphs.

    Uses Annotated types with reducer functions for message accumulation.
    """

    pass


# LangGraph requires TypedDict for state, so we define it properly:
from typing import TypedDict


class AgentState(TypedDict):
    """State schema for the harness agent graph."""

    # Accumulated conversation messages (append-only via operator.add)
    messages: Annotated[Sequence[BaseMessage], operator.add]

    # Current tool being executed (if any)
    current_tool: Optional[str]

    # Verification status
    verification_result: Optional[VerificationResult]

    # Number of retry attempts for the current step
    retry_count: int

    # Whether human approval is required before proceeding
    awaiting_human_approval: bool

    # Arbitrary metadata for extensibility
    metadata: dict[str, Any]
