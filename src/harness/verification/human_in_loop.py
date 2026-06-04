"""Human-in-the-loop approval gates for high-stakes agent actions."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import uuid4

logger = logging.getLogger(__name__)


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass
class ApprovalRequest:
    """A request for human approval of an agent action."""

    id: str = field(default_factory=lambda: str(uuid4()))
    action_type: str = ""
    description: str = ""
    details: dict[str, Any] = field(default_factory=dict)
    thread_id: Optional[str] = None
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: Optional[datetime] = None
    resolved_by: Optional[str] = None
    rejection_reason: Optional[str] = None


class HumanInTheLoop:
    """Manages human approval gates for agent actions.

    When an agent proposes a high-stakes action (e.g., scheduling maintenance,
    triggering a plant shutdown), this module pauses execution and waits
    for human approval via the API/dashboard.
    """

    def __init__(self, timeout_seconds: float = 300.0) -> None:
        self.timeout_seconds = timeout_seconds
        self._pending_requests: dict[str, ApprovalRequest] = {}
        self._approval_events: dict[str, asyncio.Event] = {}

    def create_request(
        self,
        action_type: str,
        description: str,
        details: Optional[dict[str, Any]] = None,
        thread_id: Optional[str] = None,
    ) -> ApprovalRequest:
        """Create a new approval request."""
        request = ApprovalRequest(
            action_type=action_type,
            description=description,
            details=details or {},
            thread_id=thread_id,
        )
        self._pending_requests[request.id] = request
        self._approval_events[request.id] = asyncio.Event()

        logger.info(
            "Created approval request '%s': action='%s', desc='%s'",
            request.id,
            action_type,
            description,
        )
        return request

    async def wait_for_approval(self, request_id: str) -> ApprovalRequest:
        """Wait for a human to approve or reject the request.

        Blocks until the request is resolved or the timeout expires.
        """
        if request_id not in self._pending_requests:
            raise ValueError(f"Unknown approval request: {request_id}")

        event = self._approval_events[request_id]

        try:
            await asyncio.wait_for(event.wait(), timeout=self.timeout_seconds)
        except asyncio.TimeoutError:
            request = self._pending_requests[request_id]
            request.status = ApprovalStatus.EXPIRED
            request.resolved_at = datetime.now(timezone.utc)
            logger.warning("Approval request '%s' expired after %.0fs", request_id, self.timeout_seconds)

        return self._pending_requests[request_id]

    def approve(self, request_id: str, approved_by: str = "human") -> ApprovalRequest:
        """Approve a pending request."""
        request = self._pending_requests.get(request_id)
        if not request:
            raise ValueError(f"Unknown approval request: {request_id}")

        request.status = ApprovalStatus.APPROVED
        request.resolved_at = datetime.now(timezone.utc)
        request.resolved_by = approved_by

        self._approval_events[request_id].set()
        logger.info("Request '%s' APPROVED by '%s'", request_id, approved_by)
        return request

    def reject(
        self,
        request_id: str,
        reason: str = "",
        rejected_by: str = "human",
    ) -> ApprovalRequest:
        """Reject a pending request."""
        request = self._pending_requests.get(request_id)
        if not request:
            raise ValueError(f"Unknown approval request: {request_id}")

        request.status = ApprovalStatus.REJECTED
        request.resolved_at = datetime.now(timezone.utc)
        request.resolved_by = rejected_by
        request.rejection_reason = reason

        self._approval_events[request_id].set()
        logger.info("Request '%s' REJECTED by '%s': %s", request_id, rejected_by, reason)
        return request

    def get_pending_requests(self) -> list[ApprovalRequest]:
        """Return all pending approval requests."""
        return [
            r for r in self._pending_requests.values()
            if r.status == ApprovalStatus.PENDING
        ]

    def has_recent_approval(self, action_type: str) -> bool:
        """Check if an action type was recently approved (not yet cleaned up).

        This prevents the approval gate from re-requesting approval for a tool
        call that was just approved and is being re-invoked by the agent.
        """
        return any(
            r.action_type == action_type and r.status == ApprovalStatus.APPROVED
            for r in self._pending_requests.values()
        )

    def consume_approval(self, action_type: str) -> None:
        """Remove approved requests for an action type after they've been used."""
        ids_to_remove = [
            rid
            for rid, r in self._pending_requests.items()
            if r.action_type == action_type and r.status == ApprovalStatus.APPROVED
        ]
        for rid in ids_to_remove:
            del self._pending_requests[rid]
            self._approval_events.pop(rid, None)

    def get_request(self, request_id: str) -> Optional[ApprovalRequest]:
        """Get a specific request by ID."""
        return self._pending_requests.get(request_id)

    def cleanup_resolved(self) -> int:
        """Remove resolved requests from memory. Returns count removed."""
        resolved_ids = [
            rid
            for rid, req in self._pending_requests.items()
            if req.status != ApprovalStatus.PENDING
        ]
        for rid in resolved_ids:
            del self._pending_requests[rid]
            self._approval_events.pop(rid, None)
        return len(resolved_ids)
