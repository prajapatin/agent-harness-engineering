"""Short-term conversation memory using LangGraph's SQLite checkpointer."""

from __future__ import annotations

import logging
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from harness.core.config import HarnessConfig

logger = logging.getLogger(__name__)


class ShortTermMemory:
    """Manages short-term conversation state via SQLite-backed checkpointing.

    This wraps LangGraph's AsyncSqliteSaver to provide persistent
    conversation history across agent sessions.
    """

    def __init__(self, config: HarnessConfig) -> None:
        self.config = config
        self.db_path = config.short_term_memory_db
        self._saver: AsyncSqliteSaver | None = None
        self._ctx = None

    async def initialize(self) -> None:
        """Initialize the SQLite checkpointer, creating the DB file if needed."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ctx = AsyncSqliteSaver.from_conn_string(str(self.db_path))
        self._saver = await self._ctx.__aenter__()
        logger.info("Short-term memory initialized at: %s", self.db_path)

    @property
    def saver(self) -> AsyncSqliteSaver:
        """Return the underlying checkpointer for LangGraph graph compilation."""
        if self._saver is None:
            raise RuntimeError("ShortTermMemory not initialized. Call initialize() first.")
        return self._saver

    async def get_thread_history(self, thread_id: str) -> list[dict]:
        """Retrieve conversation history for a specific thread."""
        if self._saver is None:
            raise RuntimeError("ShortTermMemory not initialized.")

        config = {"configurable": {"thread_id": thread_id}}
        checkpoint = await self._saver.aget(config)

        if checkpoint and "channel_values" in checkpoint:
            messages = checkpoint["channel_values"].get("messages", [])
            return [
                {"role": getattr(m, "type", "unknown"), "content": getattr(m, "content", "")}
                for m in messages
            ]
        return []

    async def shutdown(self) -> None:
        """Close the SQLite connection."""
        if self._ctx is not None:
            await self._ctx.__aexit__(None, None, None)
            self._ctx = None
            self._saver = None
            logger.info("Short-term memory shut down.")

    async def list_threads(self) -> list[str]:
        """List all conversation thread IDs."""
        if self._saver is None:
            raise RuntimeError("ShortTermMemory not initialized.")

        # Query SQLite directly for distinct thread IDs (much faster than
        # iterating all checkpoints via alist).
        assert self._saver.conn is not None
        cursor = await self._saver.conn.execute(
            "SELECT DISTINCT thread_id FROM checkpoints ORDER BY thread_id"
        )
        rows = await cursor.fetchall()
        return [row[0] for row in rows]
