from __future__ import annotations

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    pattern = str(args.get("pattern", "")).strip()
    if not pattern:
        return False, "pattern is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    pattern = args["pattern"]
    limit = int(args.get("limit", 200))
    matches = sorted(str(path.relative_to(context.cwd)) for path in context.cwd.glob(pattern))[:limit]
    return ToolResult(
        content="\n".join(matches),
        metadata={"pattern": pattern, "count": len(matches)},
    )


GlobFilesTool: ToolDefinition = build_tool(
    name="glob_files",
    description="Find files in the workspace using a glob pattern.",
    input_schema={
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "limit": {"type": "integer"},
        },
        "required": ["pattern"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: True,
    requires_confirmation=lambda _args: False,
    is_concurrency_safe=lambda _args: True,
    user_facing_name=lambda args: f"Glob {args.get('pattern', '')}".strip(),
)
