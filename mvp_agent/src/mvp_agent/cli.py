from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from mvp_agent.agent.loop import AgentRuntime
from mvp_agent.agent.model import MockModelClient, OpenAIModelClient
from mvp_agent.agent.session import SessionState
from mvp_agent.config import Config, default_session_root
from mvp_agent.safety.permissions import PermissionManager
from mvp_agent.skills import SkillRegistry
from mvp_agent.tools.bash import BashTool
from mvp_agent.tools.apply_patch import ApplyPatchTool
from mvp_agent.tools.edit_file import EditFileTool
from mvp_agent.tools.glob_files import GlobFilesTool
from mvp_agent.tools.grep_text import GrepTextTool
from mvp_agent.tools.list_dir import ListDirTool
from mvp_agent.tools.list_memory import ListMemoryTool
from mvp_agent.tools.forget_memory import ForgetMemoryTool
from mvp_agent.tools.read_file import ReadFileTool
from mvp_agent.tools.remember_memory import RememberMemoryTool
from mvp_agent.tools.registry import ToolRegistry
from mvp_agent.tools.use_skill import build_use_skill_tool
from mvp_agent.tools.write_file import WriteFileTool


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mvp-agent")
    parser.add_argument("target", nargs="*", help="Prompt text or command")
    parser.add_argument("--cwd", default=".", help="Working directory")
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument(
        "--permission-mode",
        default="ask_on_write",
        choices=["allow_all", "ask_on_write", "ask_on_dangerous", "read_only"],
    )
    parser.add_argument(
        "--model-backend",
        default="mock",
        choices=["mock", "openai"],
    )
    parser.add_argument("--model", default="gpt-4.1-mini", help="Model name")
    parser.add_argument("--openai-base-url", default=None, help="Override OpenAI base URL")
    parser.add_argument("--max-context-messages", type=int, default=40)
    parser.add_argument("--max-context-chars", type=int, default=50000)
    parser.add_argument("--max-tool-result-chars", type=int, default=4000)
    parser.add_argument("--reserved-output-chars", type=int, default=8000)
    parser.add_argument("--system-prompt", default=None, help="Override default system prompt")
    parser.add_argument("--append-system-prompt", default=None, help="Append extra system prompt text")
    parser.add_argument("--skill", action="append", default=[], help="Preload a skill by name. May be used multiple times.")
    parser.add_argument("--skill-dir", action="append", default=[], help="Additional skill directory containing <name>/SKILL.md folders.")
    parser.add_argument("--allow-skill-shell", action="store_true", help="Allow inline shell expansion inside skill markdown.")
    parser.add_argument("--no-git-context", action="store_true", help="Disable git status context injection")
    parser.add_argument("--no-project-docs", action="store_true", help="Disable README/CLAUDE.md/AGENTS.md injection")
    parser.add_argument("--no-memory", action="store_true", help="Disable memory system")
    return parser


def build_runtime(config: Config) -> AgentRuntime:
    skills = SkillRegistry.load(config)
    if config.model_backend == "openai":
        model = OpenAIModelClient(config)
    else:
        model = MockModelClient()
    tools = ToolRegistry(
        [
            ReadFileTool,
            WriteFileTool,
            EditFileTool,
            ApplyPatchTool,
            ListDirTool,
            GlobFilesTool,
            GrepTextTool,
            RememberMemoryTool,
            ForgetMemoryTool,
            ListMemoryTool,
            build_use_skill_tool(skills),
            BashTool,
        ]
    )
    permissions = PermissionManager(config.permission_mode)
    return AgentRuntime(
        model=model,
        tools=tools,
        skills=skills,
        permissions=permissions,
        progress_callback=_print_tool_progress,
    )


def _print_tool_progress(tool_name: str, payload: dict[str, Any]) -> None:
    if tool_name != "bash":
        return

    event = payload.get("event")
    if event == "start":
        command = str(payload.get("command", "")).strip()
        timeout = payload.get("timeout")
        print(f"[bash] running: {command}")
        if timeout:
            print(f"[bash] timeout: {timeout}s")
        return

    if event == "output":
        stream = str(payload.get("stream", "stdout"))
        text = str(payload.get("text", ""))
        prefix = "[stderr]" if stream == "stderr" else "[stdout]"
        if text.endswith("\n"):
            print(f"{prefix} {text}", end="")
        else:
            print(f"{prefix} {text}")
        return

    if event == "heartbeat":
        elapsed = payload.get("elapsed_seconds")
        if isinstance(elapsed, (int, float)):
            print(f"[bash] still running... {elapsed:.1f}s elapsed")
        return

    if event == "timeout":
        elapsed = payload.get("elapsed_seconds")
        print(f"[bash] timed out after {elapsed:.1f}s" if isinstance(elapsed, (int, float)) else "[bash] timed out")
        return

    if event == "complete":
        exit_code = payload.get("exit_code")
        elapsed = payload.get("elapsed_seconds")
        if isinstance(elapsed, (int, float)):
            print(f"[bash] completed with exit_code={exit_code} in {elapsed:.1f}s")
        else:
            print(f"[bash] completed with exit_code={exit_code}")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    config = Config(
        cwd=Path(args.cwd).resolve(),
        session_root=default_session_root(),
        max_turns=args.max_turns,
        model_backend=args.model_backend,
        permission_mode=args.permission_mode,
        model_name=args.model,
        openai_api_key=os.environ.get("OPENAI_API_KEY"),
        openai_base_url=args.openai_base_url,
        max_context_messages=args.max_context_messages,
        max_context_chars=args.max_context_chars,
        max_tool_result_chars=args.max_tool_result_chars,
        reserved_output_chars=args.reserved_output_chars,
        custom_system_prompt=args.system_prompt,
        append_system_prompt=args.append_system_prompt,
        selected_skills=tuple(args.skill),
        additional_skill_dirs=tuple(Path(path).resolve() for path in args.skill_dir),
        enable_skill_shell=args.allow_skill_shell,
        include_git_context=not args.no_git_context,
        include_project_docs=not args.no_project_docs,
        enable_memory=not args.no_memory,
    )
    try:
        runtime = build_runtime(config)
    except RuntimeError as exc:
        print(f"Error: {exc}")
        return 1

    if not args.target:
        parser.error("provide a prompt or use `repl`")

    if args.target[0] == "skills":
        skills = SkillRegistry.load(config)
        for skill in skills.user_invocable():
            suffix = f" - {skill.when_to_use}" if skill.when_to_use else ""
            details: list[str] = [skill.context]
            if skill.paths:
                details.append(f"paths={','.join(skill.paths)}")
            print(f"{skill.name}: {skill.description}{suffix} [{' | '.join(details)}]")
        return 0

    if args.target[0] == "resume":
        if len(args.target) < 2:
            parser.error("usage: mvp-agent resume <session_id> [prompt...]")
        session = SessionState.resume(config, args.target[1])
        if len(args.target) == 2:
            print(f"Resumed session: {session.session_id}")
            print(f"Transcript: {session.transcript_path}")
            while True:
                try:
                    user_input = input("(resumed)> ").strip()
                except EOFError:
                    print()
                    break
                if not user_input:
                    continue
                if user_input in {"exit", "quit"}:
                    break
                answer = runtime.run(session, user_input)
                print(answer)
            return 0
        prompt = " ".join(args.target[2:])
        answer = runtime.run(session, prompt)
        print(answer)
        return 0

    if args.target[0] == "repl":
        if len(args.target) != 1:
            parser.error("usage: mvp-agent repl")
        session = SessionState.create(config)
        print(f"Session: {session.session_id}")
        while True:
            try:
                user_input = input("> ").strip()
            except EOFError:
                print()
                break
            if not user_input:
                continue
            if user_input in {"exit", "quit"}:
                break
            answer = runtime.run(session, user_input)
            print(answer)
        return 0

    session = SessionState.create(config)
    prompt = " ".join(args.target)
    answer = runtime.run(session, prompt)
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
