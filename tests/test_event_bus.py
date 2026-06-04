"""Tests for the pluggable event bus."""

import asyncio
import json

import pytest

from harness.core.config import EventBusBackend
from harness.core.event_bus import (
    EventBus,
    InMemoryEventBus,
    RedisEventBus,
    create_event_bus,
)


class TestInMemoryEventBus:
    @pytest.fixture
    def bus(self):
        return InMemoryEventBus()

    @pytest.mark.asyncio
    async def test_publish_subscribe(self, bus):
        received = []

        async def reader():
            async for event in bus.subscribe():
                received.append(json.loads(event))
                if len(received) >= 2:
                    break

        task = asyncio.create_task(reader())
        await asyncio.sleep(0.05)

        await bus.publish("test_event", {"key": "value1"})
        await bus.publish("test_event", {"key": "value2"})

        await asyncio.wait_for(task, timeout=2.0)

        assert len(received) == 2
        assert received[0]["type"] == "test_event"
        assert received[0]["key"] == "value1"
        assert received[1]["key"] == "value2"

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self, bus):
        results_a = []
        results_b = []

        async def reader(target):
            async for event in bus.subscribe():
                target.append(json.loads(event))
                if len(target) >= 1:
                    break

        task_a = asyncio.create_task(reader(results_a))
        task_b = asyncio.create_task(reader(results_b))
        await asyncio.sleep(0.05)

        await bus.publish("ping", {"n": 1})

        await asyncio.wait_for(asyncio.gather(task_a, task_b), timeout=2.0)

        assert len(results_a) == 1
        assert len(results_b) == 1
        assert results_a[0]["type"] == "ping"
        assert results_b[0]["type"] == "ping"

    @pytest.mark.asyncio
    async def test_no_subscribers(self, bus):
        # Should not raise
        await bus.publish("lonely_event", {"data": True})

    @pytest.mark.asyncio
    async def test_shutdown_clears_subscribers(self, bus):
        # Start a subscription to add a subscriber
        async def reader():
            async for event in bus.subscribe():
                break

        task = asyncio.create_task(reader())
        await asyncio.sleep(0.05)
        assert len(bus._subscribers) == 1

        await bus.shutdown()
        assert len(bus._subscribers) == 0
        task.cancel()

    @pytest.mark.asyncio
    async def test_full_queue_drops_gracefully(self):
        bus = InMemoryEventBus(max_queue_size=1)

        async def lazy_reader():
            async for event in bus.subscribe():
                await asyncio.sleep(10)  # never actually consumes fast enough

        task = asyncio.create_task(lazy_reader())
        await asyncio.sleep(0.05)

        # First message fills the queue
        await bus.publish("msg", {"n": 1})
        # Second should trigger the full-queue cleanup
        await bus.publish("msg", {"n": 2})

        # Subscriber was dropped because queue was full
        assert len(bus._subscribers) == 0
        task.cancel()


class TestFactory:
    def test_create_memory_bus(self):
        bus = create_event_bus(backend=EventBusBackend.MEMORY)
        assert isinstance(bus, InMemoryEventBus)

    def test_create_redis_bus(self):
        bus = create_event_bus(
            backend=EventBusBackend.REDIS,
            redis_url="redis://localhost:6379/1",
        )
        assert isinstance(bus, RedisEventBus)

    def test_unknown_backend_raises(self):
        with pytest.raises(ValueError):
            create_event_bus(backend="kafka")
