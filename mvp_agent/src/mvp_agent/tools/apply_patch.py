from __future__ import annotations

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    for key in ("path", "patch"):
        if not str(args.get(key, "")).strip():
            return False, f"{key} is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    path = (context.cwd / args["path"]).resolve()
    original = path.read_text(encoding="utf-8")
    patch = args["patch"]

    working = original
    replacements = 0
    for block in patch.split("\n---\n"):
        if ">>>" not in block:
            continue
        old_text, new_text = block.split(">>>", 1)
        old_text = old_text.strip("\n")
        new_text = new_text.strip("\n")
        if old_text not in working:
            return ToolResult(
                content=f"Patch failed: block not found in {path}",
                success=False,
            )
        working = working.replace(old_text, new_text, 1)
        replacements += 1

    if replacements == 0:
        return ToolResult(content="Patch failed: no valid blocks found", success=False)

    path.write_text(working, encoding="utf-8")
    return ToolResult(
        content=f"Applied patch to {path} (blocks={replacements})",
        metadata={"path": str(path), "blocks": replacements},
    )


ApplyPatchTool: ToolDefinition = build_tool(
    name="apply_patch",
    description=(
        "Apply a simple patch to a text file. Format patch as one or more blocks "
        "joined by '\\n---\\n', where each block is 'old text>>>new text'."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "patch": {"type": "string"},
        },
        "required": ["path", "patch"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=lambda _args: True,
    user_facing_name=lambda args: f"Patch {args.get('path', '')}".strip(),
)
