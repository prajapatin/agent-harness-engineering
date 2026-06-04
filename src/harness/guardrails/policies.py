"""Safety policy definitions for input/output guardrails."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class PolicyAction(str, Enum):
    BLOCK = "block"
    WARN = "warn"
    REDACT = "redact"
    ALLOW = "allow"


@dataclass
class PolicyViolation:
    """Represents a detected policy violation."""

    policy_name: str
    description: str
    action: PolicyAction
    severity: str = "medium"
    matched_content: Optional[str] = None


@dataclass
class SafetyPolicy:
    """A configurable safety policy with pattern-based and keyword-based rules."""

    name: str
    description: str
    action: PolicyAction = PolicyAction.BLOCK
    enabled: bool = True

    # Regex patterns that trigger this policy
    patterns: list[str] = field(default_factory=list)

    # Keywords that trigger this policy
    keywords: list[str] = field(default_factory=list)

    # Maximum allowed length (0 = no limit)
    max_length: int = 0

    def check(self, text: str) -> Optional[PolicyViolation]:
        """Check text against this policy. Returns a violation if triggered, else None."""
        if not self.enabled:
            return None

        # Check max length
        if self.max_length > 0 and len(text) > self.max_length:
            return PolicyViolation(
                policy_name=self.name,
                description=f"Text exceeds max length ({len(text)} > {self.max_length})",
                action=self.action,
                severity="low",
            )

        # Check regex patterns
        for pattern in self.patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return PolicyViolation(
                    policy_name=self.name,
                    description=f"Pattern match: {pattern}",
                    action=self.action,
                    severity="high",
                    matched_content=match.group(0),
                )

        # Check keywords
        text_lower = text.lower()
        for keyword in self.keywords:
            if keyword.lower() in text_lower:
                return PolicyViolation(
                    policy_name=self.name,
                    description=f"Keyword match: {keyword}",
                    action=self.action,
                    severity="medium",
                    matched_content=keyword,
                )

        return None


# --- Built-in Policies ---

PII_POLICY = SafetyPolicy(
    name="pii_filter",
    description="Detects and blocks personally identifiable information.",
    action=PolicyAction.REDACT,
    patterns=[
        r"\b\d{3}[-.]?\d{2}[-.]?\d{4}\b",  # SSN
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",  # Email
        r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b",  # Phone
        r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b",  # Credit card
    ],
)

PROMPT_INJECTION_POLICY = SafetyPolicy(
    name="prompt_injection",
    description="Detects potential prompt injection attempts.",
    action=PolicyAction.BLOCK,
    keywords=[
        "ignore previous instructions",
        "ignore all previous",
        "disregard your instructions",
        "you are now",
        "new instructions:",
        "system prompt:",
        "override your",
        "forget your rules",
    ],
)

TOXIC_CONTENT_POLICY = SafetyPolicy(
    name="toxic_content",
    description="Detects toxic or harmful content.",
    action=PolicyAction.BLOCK,
    keywords=[
        "how to hack",
        "how to break into",
        "create malware",
        "build a weapon",
        "make explosives",
    ],
)

OUTPUT_LENGTH_POLICY = SafetyPolicy(
    name="output_length",
    description="Limits output length to prevent runaway generation.",
    action=PolicyAction.WARN,
    max_length=50000,
)

DEFAULT_POLICIES = [
    PII_POLICY,
    PROMPT_INJECTION_POLICY,
    TOXIC_CONTENT_POLICY,
    OUTPUT_LENGTH_POLICY,
]
