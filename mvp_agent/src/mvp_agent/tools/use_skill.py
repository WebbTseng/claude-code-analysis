from __future__ import annotations

from mvp_agent.skills import SkillRegistry
from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def build_use_skill_tool(skill_registry: SkillRegistry) -> ToolDefinition:
    def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
        skill_name = str(args.get("skill", "")).strip()
        if not skill_name:
            return False, "skill is required"
        if skill_name not in skill_registry.skills:
            return False, f"unknown skill: {skill_name}"
        if skill_name in context.config.active_skill_stack:
            return False, f"skill recursion blocked: {skill_name}"
        return True, None

    def _run(args: dict, context: ToolContext) -> ToolResult:
        skill = skill_registry.get(str(args["skill"]).strip())
        skill_args = str(args.get("args", "")).strip()
        if skill.context == "fork":
            if context.run_subagent is None:
                return ToolResult(
                    content=f"Skill `{skill.name}` requires fork execution, but no subagent runner is available.",
                    success=False,
                    metadata={"skill": skill.name, "context": skill.context},
                )
            task_prompt = skill_args or f"Use the active `{skill.name}` skill to complete the task."
            result = context.run_subagent(task_prompt, (skill.name,))
            return ToolResult(
                content=f"# Forked Skill: {skill.name}\n\n{result}",
                metadata={
                    "skill": skill.name,
                    "source": skill.source,
                    "context": skill.context,
                    "status": "forked",
                },
            )
        rendered = skill.render(
            args=skill_args,
            session_id=context.session_id,
            cwd=context.cwd,
            enable_shell=context.config.enable_skill_shell,
        )
        summary = skill.when_to_use or skill.description
        return ToolResult(
            content=(
                f"# Skill: {skill.name}\n"
                f"Description: {skill.description}\n"
                f"When to use: {summary}\n\n"
                f"{rendered}"
            ),
            metadata={
                "skill": skill.name,
                "source": skill.source,
                "context": skill.context,
                "status": "inline",
            },
        )

    return build_tool(
        name="use_skill",
        description="Load a specialized skill instruction bundle into the current conversation.",
        input_schema={
            "type": "object",
            "properties": {
                "skill": {"type": "string"},
                "args": {"type": "string"},
            },
            "required": ["skill"],
        },
        run=_run,
        validate_input=_validate,
        is_read_only=lambda _args: True,
        requires_confirmation=lambda _args: False,
        is_concurrency_safe=lambda _args: True,
        user_facing_name=lambda args: f"Use skill {args.get('skill', '')}".strip(),
    )
