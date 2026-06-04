"""Output guardrails: validate LLM outputs before returning to the user."""

from __future__ import annotations

import logging
import re
from typing import Optional

from harness.core.config import HarnessConfig
from harness.guardrails.policies import (
    DEFAULT_POLICIES,
    PolicyAction,
    PolicyViolation,
    SafetyPolicy,
)

logger = logging.getLogger(__name__)


class OutputGuard:
    """Validates LLM outputs against safety policies and structural expectations.

    Applied after LLM generation to catch hallucinations, PII leakage in outputs,
    overly long responses, and policy-violating content.
    """

    def __init__(
        self,
        config: HarnessConfig,
        policies: Optional[list[SafetyPolicy]] = None,
    ) -> None:
        self.config = config
        self.policies = policies or DEFAULT_POLICIES.copy()
        self.enabled = config.guardrails_enabled

    def check(self, output: str) -> tuple[bool, list[PolicyViolation]]:
        """Check LLM output against all active policies.

        Returns:
            (is_safe, violations): True if output passes all checks.
        """
        if not self.enabled:
            return True, []

        violations: list[PolicyViolation] = []

        for policy in self.policies:
            violation = policy.check(output)
            if violation:
                violations.append(violation)
                logger.warning(
                    "Output guardrail triggered: policy='%s', action='%s', desc='%s'",
                    violation.policy_name,
                    violation.action.value,
                    violation.description,
                )

        is_safe = not any(v.action == PolicyAction.BLOCK for v in violations)
        return is_safe, violations

    def sanitize(self, output: str) -> str:
        """Sanitize LLM output by redacting policy-violating content."""
        if not self.enabled:
            return output

        sanitized = output
        for policy in self.policies:
            if policy.action != PolicyAction.REDACT or not policy.enabled:
                continue

            for pattern in policy.patterns:
                sanitized = re.sub(pattern, "[REDACTED]", sanitized, flags=re.IGNORECASE)

        return sanitized

    def validate_and_sanitize(self, output: str) -> tuple[bool, str, list[PolicyViolation]]:
        """Full output validation pipeline.

        Returns:
            (is_safe, sanitized_output, violations)
        """
        is_safe, violations = self.check(output)

        if not is_safe:
            blocked_reasons = [
                v.description for v in violations if v.action == PolicyAction.BLOCK
            ]
            blocked_msg = (
                "I cannot provide this response due to safety policy violations: "
                + "; ".join(blocked_reasons)
            )
            return False, blocked_msg, violations

        sanitized = self.sanitize(output)
        return True, sanitized, violations

    def check_structured_output(
        self,
        output: str,
        required_fields: Optional[list[str]] = None,
    ) -> tuple[bool, list[str]]:
        """Check if output contains required structural elements.

        Returns:
            (is_valid, missing_fields)
        """
        if not required_fields:
            return True, []

        missing = [field for field in required_fields if field.lower() not in output.lower()]
        return len(missing) == 0, missing
