from __future__ import annotations

from mvp_agent.agent.memory import remember_memory
from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    if not str(args.get("title", "")).strip():
        return False, "title is required"
    if not str(args.get("content", "")).strip():
        return False, "content is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    record = remember_memory(
        context.config,
        title=args["title"],
        content=args["content"],
        memory_type=str(args.get("memory_type", "project")),
    )
    return ToolResult(
        content=f"Saved memory: {record.title} -> {record.path}",
        artifact_path=str(record.path),
        metadata={"slug": record.slug, "summary": record.summary},
    )


RememberMemoryTool: ToolDefinition = build_tool(
    name="remember_memory",
    description="Save durable project or user memory to the persistent memory system.",
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "content": {"type": "string"},
            "memory_type": {"type": "string"},
        },
        "required": ["title", "content"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=lambda _args: False,
    user_facing_name=lambda args: f"Remember {args.get('title', '')}".strip(),
)
