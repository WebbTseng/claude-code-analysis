from __future__ import annotations

from mvp_agent.agent.memory import forget_memory
from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    if not str(args.get("slug_or_title", "")).strip():
        return False, "slug_or_title is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    deleted = forget_memory(context.config, args["slug_or_title"])
    if not deleted:
        return ToolResult(content="Memory not found.", success=False)
    return ToolResult(content=f"Forgot memory: {args['slug_or_title']}")


ForgetMemoryTool: ToolDefinition = build_tool(
    name="forget_memory",
    description="Delete a memory entry from the persistent memory system.",
    input_schema={
        "type": "object",
        "properties": {"slug_or_title": {"type": "string"}},
        "required": ["slug_or_title"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=lambda _args: True,
    user_facing_name=lambda args: f"Forget {args.get('slug_or_title', '')}".strip(),
)
