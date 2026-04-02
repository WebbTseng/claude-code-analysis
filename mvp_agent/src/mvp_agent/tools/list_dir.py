from __future__ import annotations

from pathlib import Path

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    target = args.get("path", ".")
    path = (context.cwd / target).resolve()
    entries = []
    for child in sorted(path.iterdir(), key=lambda item: item.name):
        suffix = "/" if child.is_dir() else ""
        entries.append(f"{child.name}{suffix}")
    return ToolResult(
        content="\n".join(entries),
        metadata={"path": str(path), "count": len(entries)},
    )


ListDirTool: ToolDefinition = build_tool(
    name="list_dir",
    description="List files and directories in a workspace path.",
    input_schema={
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": [],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: True,
    requires_confirmation=lambda _args: False,
    is_concurrency_safe=lambda _args: True,
    user_facing_name=lambda args: f"List {args.get('path', '.')}".strip(),
)
