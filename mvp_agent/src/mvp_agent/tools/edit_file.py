from __future__ import annotations

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    for key in ("path", "old_text", "new_text"):
        if key not in args or args[key] == "":
            return False, f"{key} is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    path = (context.cwd / args["path"]).resolve()
    original = path.read_text(encoding="utf-8")
    old_text = args["old_text"]
    new_text = args["new_text"]
    replace_all = bool(args.get("replace_all", False))

    match_count = original.count(old_text)
    if match_count == 0:
        return ToolResult(content=f"Edit failed: text not found in {path}", success=False)
    if match_count > 1 and not replace_all:
        return ToolResult(
            content=(
                f"Edit failed: found {match_count} matches in {path}. "
                "Set replace_all=true or provide a more specific old_text."
            ),
            success=False,
        )

    updated = original.replace(old_text, new_text) if replace_all else original.replace(old_text, new_text, 1)
    path.write_text(updated, encoding="utf-8")
    return ToolResult(
        content=f"Edited file: {path} (matches={match_count}, replace_all={replace_all})",
        artifact_path=str(path),
    )


EditFileTool: ToolDefinition = build_tool(
    name="edit_file",
    description="Replace text in an existing UTF-8 text file.",
    input_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old_text": {"type": "string"},
            "new_text": {"type": "string"},
            "replace_all": {"type": "boolean"},
        },
        "required": ["path", "old_text", "new_text"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=lambda _args: True,
    user_facing_name=lambda args: f"Edit {args.get('path', '')}".strip(),
)
