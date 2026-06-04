"""Dynamic tool registry for managing and discovering available tools at runtime."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import StructuredTool

from harness.tools.base import HarnessTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Central registry for all harness tools.

    Supports registration, lookup, listing, and bulk conversion
    to LangChain tools for use in LangGraph agents.
    """

    def __init__(self) -> None:
        self._tools: dict[str, HarnessTool] = {}

    def register(self, tool: HarnessTool) -> None:
        """Register a tool instance."""
        if tool.name in self._tools:
            logger.warning("Tool '%s' is being re-registered (overwritten).", tool.name)
        self._tools[tool.name] = tool
        logger.info("Registered tool: '%s'", tool.name)

    def unregister(self, name: str) -> None:
        """Remove a tool by name."""
        if name in self._tools:
            del self._tools[name]
            logger.info("Unregistered tool: '%s'", name)

    def get(self, name: str) -> Optional[HarnessTool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    def get_all(self) -> list[HarnessTool]:
        """Return all registered tool instances."""
        return list(self._tools.values())

    def to_langchain_tools(self) -> list[StructuredTool]:
        """Convert all registered tools to LangChain StructuredTools."""
        lc_tools = [tool.to_langchain_tool() for tool in self._tools.values()]
        logger.info("Converted %d tools to LangChain format.", len(lc_tools))
        return lc_tools

    def get_tools_requiring_approval(self) -> list[HarnessTool]:
        """Return tools that require human approval before execution."""
        return [t for t in self._tools.values() if t.requires_approval]

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools
