from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

from mvp_agent.config import Config
from mvp_agent.types import ToolResult


ProgressReporter = Callable[[str, dict[str, Any]], None]
SubagentRunner = Callable[[str, tuple[str, ...]], str]


ValidationResult = tuple[bool, str | None]
InterruptBehavior = Literal["block", "cancel"]


@dataclass(slots=True)
class ToolContext:
    cwd: Path
    session_id: str
    config: Config
    report_progress: ProgressReporter | None = None
    run_subagent: SubagentRunner | None = None


@dataclass(slots=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    run: Callable[[dict[str, Any], ToolContext], ToolResult]
    is_read_only: Callable[[dict[str, Any]], bool]
    requires_confirmation: Callable[[dict[str, Any]], bool]
    validate_input: Callable[[dict[str, Any], ToolContext], ValidationResult]
    is_concurrency_safe: Callable[[dict[str, Any]], bool]
    is_destructive: Callable[[dict[str, Any]], bool]
    interrupt_behavior: Callable[[], InterruptBehavior]
    user_facing_name: Callable[[dict[str, Any]], str]


def default_validate_input(args: dict[str, Any], context: ToolContext) -> ValidationResult:
    del args, context
    return True, None


def build_tool(
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any],
    run: Callable[[dict[str, Any], ToolContext], ToolResult],
    is_read_only: Callable[[dict[str, Any]], bool] | None = None,
    requires_confirmation: Callable[[dict[str, Any]], bool] | None = None,
    validate_input: Callable[[dict[str, Any], ToolContext], ValidationResult] | None = None,
    is_concurrency_safe: Callable[[dict[str, Any]], bool] | None = None,
    is_destructive: Callable[[dict[str, Any]], bool] | None = None,
    interrupt_behavior: Callable[[], InterruptBehavior] | None = None,
    user_facing_name: Callable[[dict[str, Any]], str] | None = None,
) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description=description,
        input_schema=input_schema,
        run=run,
        is_read_only=is_read_only or (lambda _args: False),
        requires_confirmation=requires_confirmation or (lambda _args: False),
        validate_input=validate_input or default_validate_input,
        is_concurrency_safe=is_concurrency_safe or (lambda _args: False),
        is_destructive=is_destructive or (lambda _args: False),
        interrupt_behavior=interrupt_behavior or (lambda: "block"),
        user_facing_name=user_facing_name or (lambda _args: name),
    )
