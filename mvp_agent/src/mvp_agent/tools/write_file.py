from __future__ import annotations

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    if not args.get("path"):
        return False, "path is required"
    if "content" not in args:
        return False, "content is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    path = (context.cwd / args["path"]).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(args["content"], encoding="utf-8")
    return ToolResult(content=f"Wrote file: {path}", artifact_path=str(path))


WriteFileTool: ToolDefinition = build_tool(
    name="write_file",
    description="Write UTF-8 text to a file, replacing previous contents.",
    input_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        },
        "required": ["path", "content"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=lambda _args: True,
    user_facing_name=lambda args: f"Write {args.get('path', '')}".strip(),
)
