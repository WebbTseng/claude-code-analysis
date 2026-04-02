from __future__ import annotations

from mvp_agent.agent.memory import load_memory_records
from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _run(args: dict, context: ToolContext) -> ToolResult:
    del args
    records = load_memory_records(context.config)
    lines = [f"- {record.title} ({record.memory_type}) [{record.slug}] - {record.summary}" for record in records]
    return ToolResult(content="\n".join(lines), metadata={"count": len(records)})


ListMemoryTool: ToolDefinition = build_tool(
    name="list_memory",
    description="List persistent memory entries available to the agent.",
    input_schema={"type": "object", "properties": {}, "required": []},
    run=_run,
    is_read_only=lambda _args: True,
    requires_confirmation=lambda _args: False,
    is_concurrency_safe=lambda _args: True,
    user_facing_name=lambda _args: "List memory",
)
