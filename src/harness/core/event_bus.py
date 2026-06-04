"""Pluggable event bus for broadcasting agent lifecycle events.

Provides an in-memory implementation (default) and a Redis-backed
implementation for multi-process / distributed deployments.

Usage:
    bus = create_event_bus(config)       # factory picks backend from config
    await bus.publish("approval_created", {"id": "abc"})
    async for event in bus.subscribe():  # yields JSON strings
        ...
"""

from __future__ import annotations

import abc
import asyncio
import json
import logging
from typing import Any, AsyncIterator, Optional

from harness.core.config import EventBusBackend

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class EventBus(abc.ABC):
    """Abstract event bus interface."""

    @abc.abstractmethod
    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        """Broadcast an event to all subscribers."""

    @abc.abstractmethod
    async def subscribe(self) -> AsyncIterator[str]:
        """Yield JSON-encoded event strings as they arrive."""

    @abc.abstractmethod
    async def shutdown(self) -> None:
        """Release resources."""


# ---------------------------------------------------------------------------
# In-memory implementation (single-process, default)
# ---------------------------------------------------------------------------

class InMemoryEventBus(EventBus):
    """Broadcast events via in-process asyncio.Queues."""

    def __init__(self, max_queue_size: int = 256) -> None:
        self._subscribers: list[asyncio.Queue[str]] = []
        self._max_queue_size = max_queue_size

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        payload = json.dumps({"type": event_type, **data})
        dead: list[asyncio.Queue[str]] = []
        for q in self._subscribers:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._subscribers.remove(q)

    async def subscribe(self) -> AsyncIterator[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers.append(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            if queue in self._subscribers:
                self._subscribers.remove(queue)

    async def shutdown(self) -> None:
        self._subscribers.clear()
        logger.info("InMemoryEventBus shut down.")


# ---------------------------------------------------------------------------
# Redis implementation (multi-process / distributed)
# ---------------------------------------------------------------------------

class RedisEventBus(EventBus):
    """Broadcast events via Redis Pub/Sub.

    Requires the ``redis`` package (``pip install redis``).
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/0",
        channel: str = "harness:events",
    ) -> None:
        self._redis_url = redis_url
        self._channel = channel
        self._redis: Any = None
        self._pubsub: Any = None

    async def _ensure_connection(self) -> None:
        if self._redis is None:
            try:
                import redis.asyncio as aioredis
            except ImportError as exc:
                raise ImportError(
                    "Redis event bus requires the 'redis' package. "
                    "Install it with: pip install redis"
                ) from exc
            self._redis = aioredis.from_url(self._redis_url, decode_responses=True)
            logger.info("RedisEventBus connected to %s", self._redis_url)

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        await self._ensure_connection()
        payload = json.dumps({"type": event_type, **data})
        await self._redis.publish(self._channel, payload)

    async def subscribe(self) -> AsyncIterator[str]:
        await self._ensure_connection()
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(self._channel)
        try:
            while True:
                try:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=5.0
                    )
                    if message and message["type"] == "message":
                        yield message["data"]
                    else:
                        # No message within timeout — loop and retry
                        await asyncio.sleep(0.1)
                except Exception as e:
                    logger.warning("Redis subscribe error (will retry): %s", e)
                    await asyncio.sleep(1.0)
        finally:
            await pubsub.unsubscribe(self._channel)
            await pubsub.close()

    async def shutdown(self) -> None:
        if self._redis is not None:
            await self._redis.close()
            self._redis = None
            logger.info("RedisEventBus shut down.")


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_event_bus(
    backend: EventBusBackend = EventBusBackend.MEMORY,
    redis_url: str = "redis://localhost:6379/0",
    redis_channel: str = "harness:events",
) -> EventBus:
    """Instantiate the appropriate event bus from configuration."""
    match backend:
        case EventBusBackend.MEMORY:
            logger.info("Using in-memory event bus.")
            return InMemoryEventBus()
        case EventBusBackend.REDIS:
            logger.info("Using Redis event bus at %s", redis_url)
            return RedisEventBus(redis_url=redis_url, channel=redis_channel)
        case _:
            raise ValueError(f"Unknown event bus backend: {backend}")
