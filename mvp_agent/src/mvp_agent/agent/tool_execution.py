from __future__ import annotations

from dataclasses import dataclass

from mvp_agent.tools.base import ToolContext, ToolDefinition
from mvp_agent.types import PermissionDecision, ToolCall, ToolResult


@dataclass(slots=True)
class ToolExecutionOutcome:
    tool_call: ToolCall
    result: ToolResult
    permission_decision: PermissionDecision | None = None
    validation_error: str | None = None
    execution_error: str | None = None


def execute_tool_call(
    tool: ToolDefinition,
    tool_call: ToolCall,
    context: ToolContext,
) -> ToolExecutionOutcome:
    is_valid, validation_error = tool.validate_input(tool_call.arguments, context)
    if not is_valid:
        return ToolExecutionOutcome(
            tool_call=tool_call,
            result=ToolResult(content=f"Validation failed: {validation_error}", success=False),
            validation_error=validation_error,
        )

    try:
        result = tool.run(tool_call.arguments, context)
        return ToolExecutionOutcome(tool_call=tool_call, result=result)
    except Exception as exc:
        return ToolExecutionOutcome(
            tool_call=tool_call,
            result=ToolResult(content=f"Tool execution failed: {exc}", success=False),
            execution_error=str(exc),
        )
