"""Tests for the verification system: loops, retry logic, and human-in-the-loop."""

import asyncio

import pytest

from harness.core.state import VerificationResult
from harness.verification.human_in_loop import ApprovalStatus, HumanInTheLoop
from harness.verification.loops import VerificationLoop


class TestVerificationLoop:
    def setup_method(self):
        self.loop = VerificationLoop(
            llm=None,
            max_retries=3,
            confidence_threshold=0.7,
            backoff_base=0.01,  # Fast for tests
        )

    @pytest.mark.asyncio
    async def test_self_critique_no_llm(self):
        """Without an LLM, self-critique should pass by default."""
        result = await self.loop.self_critique("Some response", "Some request")
        assert result.passed is True
        assert result.confidence == 0.5

    def test_parse_critique_passed(self):
        critique = "PASSED: true\nCONFIDENCE: 0.9\nREASON: Good response"
        result = self.loop._parse_critique(critique)
        assert result.passed is True
        assert result.confidence == 0.9
        assert "Good response" in result.reason

    def test_parse_critique_failed(self):
        critique = "PASSED: false\nCONFIDENCE: 0.3\nREASON: Inaccurate information"
        result = self.loop._parse_critique(critique)
        assert result.passed is False
        assert result.confidence == 0.3

    def test_parse_critique_low_confidence_needs_human(self):
        critique = "PASSED: true\nCONFIDENCE: 0.5\nREASON: Uncertain"
        result = self.loop._parse_critique(critique)
        assert result.passed is True
        assert result.confidence == 0.5
        assert result.requires_human_review is True  # Below 0.7 threshold

    @pytest.mark.asyncio
    async def test_retry_with_backoff_success(self):
        call_count = 0

        async def flaky_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary failure")
            return "success"

        result, attempts = await self.loop.retry_with_backoff(flaky_func)
        assert result == "success"
        assert attempts == 3

    @pytest.mark.asyncio
    async def test_retry_with_backoff_all_fail(self):
        async def always_fail():
            raise ValueError("Permanent failure")

        with pytest.raises(RuntimeError, match="All 3 attempts failed"):
            await self.loop.retry_with_backoff(always_fail)

    @pytest.mark.asyncio
    async def test_retry_with_sync_function(self):
        def sync_func():
            return 42

        result, attempts = await self.loop.retry_with_backoff(sync_func)
        assert result == 42
        assert attempts == 1


class TestHumanInTheLoop:
    def setup_method(self):
        self.hitl = HumanInTheLoop(timeout_seconds=1.0)

    def test_create_request(self):
        req = self.hitl.create_request(
            action_type="emergency_shutdown",
            description="Machine 01 overheating",
            details={"temperature": 105.2},
        )
        assert req.status == ApprovalStatus.PENDING
        assert req.action_type == "emergency_shutdown"

    def test_approve(self):
        req = self.hitl.create_request(
            action_type="maintenance",
            description="Schedule repair",
        )
        result = self.hitl.approve(req.id, approved_by="operator1")
        assert result.status == ApprovalStatus.APPROVED
        assert result.resolved_by == "operator1"

    def test_reject(self):
        req = self.hitl.create_request(
            action_type="shutdown",
            description="Proposed shutdown",
        )
        result = self.hitl.reject(req.id, reason="Not needed", rejected_by="supervisor")
        assert result.status == ApprovalStatus.REJECTED
        assert result.rejection_reason == "Not needed"

    def test_get_pending_requests(self):
        self.hitl.create_request(action_type="a", description="req1")
        req2 = self.hitl.create_request(action_type="b", description="req2")
        self.hitl.approve(req2.id)

        pending = self.hitl.get_pending_requests()
        assert len(pending) == 1
        assert pending[0].action_type == "a"

    @pytest.mark.asyncio
    async def test_wait_for_approval_timeout(self):
        req = self.hitl.create_request(
            action_type="test",
            description="Will timeout",
        )
        result = await self.hitl.wait_for_approval(req.id)
        assert result.status == ApprovalStatus.EXPIRED

    @pytest.mark.asyncio
    async def test_wait_for_approval_approved(self):
        req = self.hitl.create_request(
            action_type="test",
            description="Will be approved",
        )

        async def approve_after_delay():
            await asyncio.sleep(0.1)
            self.hitl.approve(req.id)

        asyncio.create_task(approve_after_delay())
        result = await self.hitl.wait_for_approval(req.id)
        assert result.status == ApprovalStatus.APPROVED

    def test_cleanup_resolved(self):
        req1 = self.hitl.create_request(action_type="a", description="1")
        req2 = self.hitl.create_request(action_type="b", description="2")
        self.hitl.approve(req1.id)

        removed = self.hitl.cleanup_resolved()
        assert removed == 1
        assert len(self.hitl.get_pending_requests()) == 1

    def test_unknown_request_raises(self):
        with pytest.raises(ValueError):
            self.hitl.approve("nonexistent_id")
