"""Base tool class for the harness framework with Pydantic schema validation."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Optional, Type

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

logger = logging.getLogger(__name__)


class ToolInput(BaseModel):
    """Base schema for tool inputs. Subclass this for each tool."""

    pass


class HarnessTool(ABC):
    """Abstract base class for all harness tools.

    Provides a uniform interface with Pydantic-validated inputs,
    automatic LangChain tool conversion, and execution logging.
    """

    name: str = "base_tool"
    description: str = "A base harness tool."
    input_schema: Type[ToolInput] = ToolInput
    requires_approval: bool = False

    def __init__(self) -> None:
        self._call_count = 0

    @abstractmethod
    def execute(self, **kwargs: Any) -> str:
        """Execute the tool with validated inputs. Must be implemented by subclasses."""
        ...

    def run(self, **kwargs: Any) -> str:
        """Run the tool with logging and input validation."""
        logger.info("Executing tool '%s' with inputs: %s", self.name, kwargs)
        self._call_count += 1

        # Validate inputs via Pydantic
        validated = self.input_schema(**kwargs)
        result = self.execute(**validated.model_dump())

        logger.info("Tool '%s' completed. Result length: %d chars", self.name, len(str(result)))
        return result

    def to_langchain_tool(self) -> StructuredTool:
        """Convert this harness tool to a LangChain StructuredTool for use in LangGraph."""
        return StructuredTool.from_function(
            func=self.run,
            name=self.name,
            description=self.description,
            args_schema=self.input_schema,
        )

    @property
    def call_count(self) -> int:
        return self._call_count
