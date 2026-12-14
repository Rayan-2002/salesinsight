from typing import Annotated

from mcp.server.fastmcp import FastMCP

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field, ValidationError


# Protection 2. Pydantic checks both operands before the tool executes.
# Strict integers exclude booleans, decimal values and strings such as "5".
MAX_OPERAND = 1_000_000
Operand = Annotated[int, Field(strict=True, ge=-MAX_OPERAND, le=MAX_OPERAND)]


class CalculatorServer(FastMCP):
    """Apply the rules to every MCP caller, including the Inspector."""

    async def call_tool(self, name, arguments):
        if name != "add":
            raise ToolError("Only add is enabled.")

        # FastMCP can discard unexpected fields during argument conversion.
        if set(arguments) != {"a", "b"}:
            raise ToolError("Supply exactly two arguments named a and b.")

        try:
            return await super().call_tool(name, arguments)
        except ToolError as error:
            if isinstance(error.__cause__, ValidationError):
                # The default validation error can echo the original input.
                raise ToolError(
                    f"Use integers from {-MAX_OPERAND} to {MAX_OPERAND} for a and b."
                ) from None
            raise


mcp = CalculatorServer("Demo", log_level="WARNING")


@mcp.tool()
def add(a: Operand, b: Operand) -> int:
    """Add two integers and return their sum."""
    return a + b


@mcp.resource("greeting://{name}")
def get_greeting(name: str) -> str:
    """Get a personalized greeting."""
    return f"Hello, {name}!"


@mcp.prompt()
def explain_addition(a: int, b: int) -> str:
    """Create a prompt asking the model to explain an addition."""
    return (
        f"use the add tool to calculate {a} + {b}, "
        "then explain the result in simple terms."
    )

if __name__ == "__main__":
    mcp.run(transport="stdio")