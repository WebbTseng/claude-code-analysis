from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import subprocess

from mvp_agent.agent.memory import build_memory_prompt, build_relevant_memory_context, load_session_memory
from mvp_agent.config import Config
from mvp_agent.skills import SkillDefinition, SkillRegistry


@dataclass(slots=True)
class QueryContext:
    cwd: Path
    session_id: str
    enable_skill_shell: bool
    user_context: dict[str, str]
    system_context: dict[str, str]
    activated_skills: list[SkillDefinition]
    selected_skills: list[SkillDefinition]


def build_query_context(
    config: Config,
    *,
    skills: SkillRegistry,
    session_id: str,
    latest_query: str,
    touched_paths: list[str],
) -> QueryContext:
    cwd = config.cwd
    user_context: dict[str, str] = {
        "currentDate": f"Today's date is {date.today().isoformat()}.",
    }
    system_context: dict[str, str] = {
        "workingDirectory": f"Current working directory: {cwd}",
    }

    if config.include_project_docs:
        project_doc = _read_project_doc(cwd)
        if project_doc:
            user_context["projectInstructions"] = project_doc

    if config.include_git_context:
        git_status = _git_status_snapshot(cwd)
        if git_status:
            system_context["gitStatus"] = git_status

    if config.enable_memory:
        memory_prompt = build_memory_prompt(config)
        if memory_prompt:
            user_context["projectMemory"] = memory_prompt
        relevant = build_relevant_memory_context(config, latest_query)
        if relevant:
            user_context["relevantMemories"] = relevant
        session_memory = load_session_memory(config, session_id)
        if session_memory:
            user_context["sessionMemory"] = session_memory

    activated_skills = skills.activate_for_paths(touched_paths, cwd)

    return QueryContext(
        cwd=cwd,
        session_id=session_id,
        enable_skill_shell=config.enable_skill_shell,
        user_context=user_context,
        system_context=system_context,
        activated_skills=activated_skills,
        selected_skills=skills.resolve_selected(config, latest_query),
    )


def _read_project_doc(cwd: Path) -> str | None:
    for name in ("CLAUDE.md", "AGENTS.md", "README.md"):
        path = cwd / name
        if path.exists() and path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")[:5000]
            return f"{name}:\n{text}"
    return None


def _git_status_snapshot(cwd: Path) -> str | None:
    try:
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        ).stdout.strip()
        if not branch:
            return None
        status = subprocess.run(
            ["git", "status", "--short"],
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        ).stdout.strip()[:2000]
        return f"Current branch: {branch}\nStatus:\n{status or '(clean)'}"
    except Exception:
        return None
