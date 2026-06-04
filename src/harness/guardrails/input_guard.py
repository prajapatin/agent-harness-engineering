"""Input guardrails: validate and sanitize user inputs before they reach the LLM."""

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


class InputGuard:
    """Validates and sanitizes user inputs against safety policies.

    Applied before messages reach the LLM to prevent prompt injection,
    PII leakage, and other input-side risks.
    """

    def __init__(
        self,
        config: HarnessConfig,
        policies: Optional[list[SafetyPolicy]] = None,
    ) -> None:
        self.config = config
        self.policies = policies or [p for p in DEFAULT_POLICIES if p.name != "output_length"]
        self.enabled = config.guardrails_enabled

    def check(self, user_input: str) -> tuple[bool, list[PolicyViolation]]:
        """Check user input against all active policies.

        Returns:
            (is_safe, violations): True if input passes all checks.
        """
        if not self.enabled:
            return True, []

        violations: list[PolicyViolation] = []

        for policy in self.policies:
            violation = policy.check(user_input)
            if violation:
                violations.append(violation)
                logger.warning(
                    "Input guardrail triggered: policy='%s', action='%s', desc='%s'",
                    violation.policy_name,
                    violation.action.value,
                    violation.description,
                )

        # Input is safe if there are no BLOCK violations
        is_safe = not any(v.action == PolicyAction.BLOCK for v in violations)
        return is_safe, violations

    def sanitize(self, user_input: str) -> str:
        """Sanitize user input by redacting content that matches REDACT policies."""
        if not self.enabled:
            return user_input

        sanitized = user_input
        for policy in self.policies:
            if policy.action != PolicyAction.REDACT or not policy.enabled:
                continue

            for pattern in policy.patterns:
                sanitized = re.sub(pattern, "[REDACTED]", sanitized, flags=re.IGNORECASE)

        if sanitized != user_input:
            logger.info("Input sanitized: %d characters redacted.", len(user_input) - len(sanitized))

        return sanitized

    def validate_and_sanitize(self, user_input: str) -> tuple[bool, str, list[PolicyViolation]]:
        """Full validation pipeline: check safety, then sanitize.

        Returns:
            (is_safe, sanitized_input, violations)
        """
        is_safe, violations = self.check(user_input)

        if not is_safe:
            return False, user_input, violations

        sanitized = self.sanitize(user_input)
        return True, sanitized, violations
