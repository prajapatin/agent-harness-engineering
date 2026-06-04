"""Tests for the harness tool system: base tool, registry, and LangChain conversion."""

import pytest

from harness.tools.base import HarnessTool, ToolInput
from harness.tools.registry import ToolRegistry


class EchoInput(ToolInput):
    message: str = "hello"


class EchoTool(HarnessTool):
    name = "echo"
    description = "Echoes back the input message."
    input_schema = EchoInput

    def execute(self, message: str = "hello") -> str:
        return f"Echo: {message}"


class MathInput(ToolInput):
    a: int = 0
    b: int = 0


class AddTool(HarnessTool):
    name = "add"
    description = "Adds two numbers."
    input_schema = MathInput
    requires_approval = True

    def execute(self, a: int = 0, b: int = 0) -> str:
        return str(a + b)


class TestHarnessTool:
    def test_execute(self):
        tool = EchoTool()
        result = tool.run(message="world")
        assert result == "Echo: world"

    def test_call_count(self):
        tool = EchoTool()
        assert tool.call_count == 0
        tool.run(message="test")
        assert tool.call_count == 1
        tool.run(message="test2")
        assert tool.call_count == 2

    def test_to_langchain_tool(self):
        tool = EchoTool()
        lc_tool = tool.to_langchain_tool()
        assert lc_tool.name == "echo"
        assert lc_tool.description == "Echoes back the input message."

    def test_input_validation(self):
        tool = AddTool()
        result = tool.run(a=3, b=5)
        assert result == "8"


class TestToolRegistry:
    def setup_method(self):
        self.registry = ToolRegistry()
        self.echo = EchoTool()
        self.add = AddTool()

    def test_register(self):
        self.registry.register(self.echo)
        assert "echo" in self.registry
        assert len(self.registry) == 1

    def test_unregister(self):
        self.registry.register(self.echo)
        self.registry.unregister("echo")
        assert "echo" not in self.registry

    def test_get(self):
        self.registry.register(self.echo)
        tool = self.registry.get("echo")
        assert tool is self.echo
        assert self.registry.get("nonexistent") is None

    def test_list_tools(self):
        self.registry.register(self.echo)
        self.registry.register(self.add)
        names = self.registry.list_tools()
        assert "echo" in names
        assert "add" in names

    def test_to_langchain_tools(self):
        self.registry.register(self.echo)
        self.registry.register(self.add)
        lc_tools = self.registry.to_langchain_tools()
        assert len(lc_tools) == 2

    def test_get_tools_requiring_approval(self):
        self.registry.register(self.echo)
        self.registry.register(self.add)
        approval_tools = self.registry.get_tools_requiring_approval()
        assert len(approval_tools) == 1
        assert approval_tools[0].name == "add"
