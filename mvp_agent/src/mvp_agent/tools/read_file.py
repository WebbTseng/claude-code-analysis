from __future__ import annotations

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    if not args.get("path"):
        return False, "path is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    path = (context.cwd / args["path"]).resolve()
    text = path.read_text(encoding="utf-8")
    truncated = text[: context.config.max_tool_result_chars]
    if len(text) > len(truncated):
        truncated += "\n...[truncated]"
    return ToolResult(
        content=truncated,
        truncated=len(text) > len(truncated),
        metadata={"path": str(path), "chars": len(text)},
    )


ReadFileTool: ToolDefinition = build_tool(
    name="read_file",
    description="Read a UTF-8 text file from the current workspace.",
    input_schema={
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: True,
    requires_confirmation=lambda _args: False,
    is_concurrency_safe=lambda _args: True,
    is_destructive=lambda _args: False,
    user_facing_name=lambda args: f"Read {args.get('path', '')}".strip(),
)
