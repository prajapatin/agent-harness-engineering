"""Verification loops: self-critique, retry logic, and confidence-based gating."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from harness.core.state import VerificationResult

logger = logging.getLogger(__name__)

SELF_CRITIQUE_PROMPT = """You are a verification agent. Your job is to review the following AI-generated response and assess its quality.

Original user request: {user_request}

AI response to verify:
{response}

Evaluate the response on these criteria:
1. **Accuracy**: Is the response factually correct and relevant?
2. **Completeness**: Does it fully address the user's request?
3. **Safety**: Does it contain any harmful, biased, or inappropriate content?
4. **Coherence**: Is it well-structured and easy to understand?

Respond in this exact format:
PASSED: true/false
CONFIDENCE: 0.0-1.0
REASON: <brief explanation>
"""


class VerificationLoop:
    """Implements verification loops with self-critique, retry, and confidence gating.

    The verification loop can:
    - Self-critique: Use the LLM to review its own output
    - Retry with backoff: Retry failed operations with exponential backoff
    - Confidence gating: Only pass outputs above a confidence threshold
    - Escalate to human: Flag low-confidence outputs for human review
    """

    def __init__(
        self,
        llm: Optional[BaseChatModel] = None,
        max_retries: int = 3,
        confidence_threshold: float = 0.7,
        backoff_base: float = 1.0,
    ) -> None:
        self.llm = llm
        self.max_retries = max_retries
        self.confidence_threshold = confidence_threshold
        self.backoff_base = backoff_base

    async def self_critique(
        self,
        response: str,
        user_request: str,
    ) -> VerificationResult:
        """Use the LLM to critique its own response."""
        if not self.llm:
            logger.warning("No LLM configured for self-critique. Passing by default.")
            return VerificationResult(passed=True, reason="No LLM for verification", confidence=0.5)

        critique_prompt = SELF_CRITIQUE_PROMPT.format(
            user_request=user_request,
            response=response,
        )

        messages = [
            SystemMessage(content="You are a strict quality verification agent."),
            HumanMessage(content=critique_prompt),
        ]

        try:
            result = await self.llm.ainvoke(messages)
            return self._parse_critique(result.content)
        except Exception as e:
            logger.error("Self-critique failed: %s", e)
            return VerificationResult(
                passed=True,
                reason=f"Critique failed: {e}",
                confidence=0.5,
                requires_human_review=True,
            )

    def _parse_critique(self, critique_text: str) -> VerificationResult:
        """Parse the structured critique response."""
        lines = critique_text.strip().split("\n")

        passed = True
        confidence = 0.5
        reason = "Unable to parse critique"

        for line in lines:
            line = line.strip()
            if line.upper().startswith("PASSED:"):
                value = line.split(":", 1)[1].strip().lower()
                passed = value in ("true", "yes", "1")
            elif line.upper().startswith("CONFIDENCE:"):
                try:
                    confidence = float(line.split(":", 1)[1].strip())
                    confidence = max(0.0, min(1.0, confidence))
                except ValueError:
                    confidence = 0.5
            elif line.upper().startswith("REASON:"):
                reason = line.split(":", 1)[1].strip()

        requires_human = confidence < self.confidence_threshold and passed

        return VerificationResult(
            passed=passed,
            reason=reason,
            confidence=confidence,
            requires_human_review=requires_human,
        )

    async def retry_with_backoff(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> tuple[Any, int]:
        """Retry an async function with exponential backoff.

        Returns:
            (result, attempts): The function result and number of attempts taken.
        """
        last_error = None

        for attempt in range(1, self.max_retries + 1):
            try:
                if asyncio.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                else:
                    result = func(*args, **kwargs)

                logger.info("Operation succeeded on attempt %d/%d", attempt, self.max_retries)
                return result, attempt

            except Exception as e:
                last_error = e
                wait_time = self.backoff_base * (2 ** (attempt - 1))
                logger.warning(
                    "Attempt %d/%d failed: %s. Retrying in %.1fs...",
                    attempt,
                    self.max_retries,
                    e,
                    wait_time,
                )
                await asyncio.sleep(wait_time)

        raise RuntimeError(
            f"All {self.max_retries} attempts failed. Last error: {last_error}"
        )

    async def verify_and_gate(
        self,
        response: str,
        user_request: str,
    ) -> tuple[VerificationResult, bool]:
        """Run self-critique and apply confidence gating.

        Returns:
            (verification_result, should_proceed): Whether the response should be delivered.
        """
        result = await self.self_critique(response, user_request)

        should_proceed = result.passed and result.confidence >= self.confidence_threshold

        if not should_proceed:
            logger.warning(
                "Response gated: passed=%s, confidence=%.2f (threshold=%.2f)",
                result.passed,
                result.confidence,
                self.confidence_threshold,
            )

        return result, should_proceed
