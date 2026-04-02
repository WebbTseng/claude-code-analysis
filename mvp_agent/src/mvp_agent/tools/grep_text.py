from __future__ import annotations

import re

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
    include = str(args.get("include", "**/*"))
    limit = int(args.get("limit", 200))
    regex = re.compile(pattern)
    results: list[str] = []

    for path in sorted(context.cwd.glob(include)):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                results.append(f"{path.relative_to(context.cwd)}:{lineno}:{line}")
                if len(results) >= limit:
                    return ToolResult(
                        content="\n".join(results),
                        truncated=True,
                        metadata={"pattern": pattern, "count": len(results), "limit": limit},
                    )

    return ToolResult(
        content="\n".join(results),
        metadata={"pattern": pattern, "count": len(results), "limit": limit},
    )


GrepTextTool: ToolDefinition = build_tool(
    name="grep_text",
    description="Search workspace files for a regex pattern.",
    input_schema={
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "include": {"type": "string"},
            "limit": {"type": "integer"},
        },
        "required": ["pattern"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: True,
    requires_confirmation=lambda _args: False,
    is_concurrency_safe=lambda _args: True,
    user_facing_name=lambda args: f"Grep {args.get('pattern', '')}".strip(),
)
