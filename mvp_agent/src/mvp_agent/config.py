from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


PermissionMode = Literal["allow_all", "ask_on_write", "ask_on_dangerous", "read_only"]
ModelBackend = Literal["mock", "openai"]


@dataclass(slots=True)
class Config:
    cwd: Path
    session_root: Path
    max_turns: int = 8
    model_backend: ModelBackend = "mock"
    permission_mode: PermissionMode = "ask_on_write"
    model_name: str = "gpt-4.1-mini"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    max_tool_result_chars: int = 4000
    max_context_messages: int = 40
    max_context_chars: int = 50000
    reserved_output_chars: int = 8000
    custom_system_prompt: str | None = None
    append_system_prompt: str | None = None
    include_git_context: bool = True
    include_project_docs: bool = True
    enable_memory: bool = True
    selected_skills: tuple[str, ...] = ()
    additional_skill_dirs: tuple[Path, ...] = ()
    enable_skill_shell: bool = False
    active_skill_stack: tuple[str, ...] = ()
    memory_entrypoint_max_lines: int = 200
    memory_entrypoint_max_chars: int = 25000
    max_recalled_memories: int = 3


def default_session_root() -> Path:
    return Path.home() / ".mvp-agent" / "sessions"
