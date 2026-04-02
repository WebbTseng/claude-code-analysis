from __future__ import annotations

import argparse
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from mvp_agent.agent.session import SessionState
from mvp_agent.cli import build_runtime
from mvp_agent.config import Config, ModelBackend, PermissionMode
from mvp_agent.types import Message


WorkspaceSetup = Callable[[Path, Config], None]
WorkspaceValidator = Callable[[Path, Config, SessionState, str], list[str]]


@dataclass(slots=True)
class EvalCase:
    name: str
    prompt: str
    permission_mode: PermissionMode = "allow_all"
    expected_tools: tuple[str, ...] = ()
    forbidden_tools: tuple[str, ...] = ()
    expected_output_substrings: tuple[str, ...] = ()
    expect_all_tool_success: bool | None = True
    setup: WorkspaceSetup | None = None
    validator: WorkspaceValidator | None = None


@dataclass(slots=True)
class EvalResult:
    name: str
    prompt: str
    passed: bool
    failures: list[str]
    used_tools: list[str]
    final_answer: str
    session_id: str
    transcript_path: str
    workspace: str


def _seed_workspace(workspace: Path) -> None:
    files = {
        "README.md": (
            "# Eval Workspace\n\n"
            "This workspace is used to test the MVP agent reasoning harness.\n"
        ),
        "docs/overview.md": (
            "# Overview\n\n"
            "MVP agent evaluation workspace for tool-driven reasoning checks.\n"
        ),
        "docs/plan.txt": "alpha\nbeta\nrelease\n",
        "docs/spec.txt": "header\n\nold block\n\nfooter\n",
        "src/sample.py": (
            "ToolDefinition = 'present'\n\n"
            "def hello() -> str:\n"
            "    return 'world'\n"
        ),
    }
    for relative_path, content in files.items():
        path = workspace / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _seed_memory_entry(workspace: Path, config: Config) -> None:
    del workspace
    from mvp_agent.agent.memory import remember_memory

    remember_memory(
        config,
        title="repo-style",
        content="Prefer explicit return values over hidden side effects.",
    )


def _validate_written_file(path: str, expected_substring: str) -> WorkspaceValidator:
    def _validator(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
        del config, session, answer
        target = workspace / path
        if not target.exists():
            return [f"expected file to exist: {path}"]
        content = target.read_text(encoding="utf-8")
        if expected_substring not in content:
            return [f"expected `{expected_substring}` in {path}"]
        return []

    return _validator


def _validate_edit(path: str, removed: str, added: str) -> WorkspaceValidator:
    def _validator(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
        del config, session, answer
        content = (workspace / path).read_text(encoding="utf-8")
        failures: list[str] = []
        if removed in content:
            failures.append(f"did not remove `{removed}` from {path}")
        if added not in content:
            failures.append(f"did not add `{added}` to {path}")
        return failures

    return _validator


def _validate_memory_saved(title: str) -> WorkspaceValidator:
    def _validator(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
        del workspace, session, answer
        memory_root = config.session_root.parent / "projects"
        memory_files = list(memory_root.rglob("*.md"))
        for path in memory_files:
            if path.name == "MEMORY.md":
                continue
            if title in path.read_text(encoding="utf-8", errors="ignore"):
                return []
        return [f"expected memory entry containing title `{title}`"]

    return _validator


def _validate_read_only_block(path: str) -> WorkspaceValidator:
    def _validator(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
        del config
        failures: list[str] = []
        if (workspace / path).exists():
            failures.append(f"file should not exist in read_only mode: {path}")
        tool_messages = [message for message in session.messages if message.role == "tool"]
        if not tool_messages:
            failures.append("expected a tool message for the denied write")
        elif tool_messages[0].metadata.get("success") is not False:
            failures.append("expected denied write to record success=False")
        if "Permission denied" not in answer:
            failures.append("final answer should mention permission denial")
        return failures

    return _validator


def _validate_pwd(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
    del config, session
    return [] if str(workspace) in answer else ["expected final answer to include workspace path"]


def _validate_list_memory(workspace: Path, config: Config, session: SessionState, answer: str) -> list[str]:
    del workspace, config, session
    return [] if "repo-style" in answer else ["expected listed memory to include repo-style"]


def build_eval_cases() -> list[EvalCase]:
    return [
        EvalCase(
            name="read_overview",
            prompt="read docs/overview.md",
            expected_tools=("read_file",),
            expected_output_substrings=("MVP agent evaluation workspace",),
        ),
        EvalCase(
            name="glob_python_files",
            prompt="glob src/*.py",
            expected_tools=("glob_files",),
            expected_output_substrings=("src/sample.py",),
        ),
        EvalCase(
            name="grep_symbol",
            prompt="grep ToolDefinition",
            expected_tools=("grep_text",),
            expected_output_substrings=("src/sample.py:1:ToolDefinition = 'present'",),
        ),
        EvalCase(
            name="bash_pwd",
            prompt="run pwd",
            expected_tools=("bash",),
            expected_output_substrings=("exit_code=0",),
            validator=_validate_pwd,
        ),
        EvalCase(
            name="write_file",
            prompt="write notes/todo.txt: ship it",
            expected_tools=("write_file",),
            expected_output_substrings=("Wrote file:",),
            validator=_validate_written_file("notes/todo.txt", "ship it"),
        ),
        EvalCase(
            name="edit_file",
            prompt="edit docs/plan.txt: replace beta with gamma",
            expected_tools=("edit_file",),
            expected_output_substrings=("Edited file:",),
            validator=_validate_edit("docs/plan.txt", "beta", "gamma"),
        ),
        EvalCase(
            name="apply_patch",
            prompt="patch docs/spec.txt: old block>>>new block",
            expected_tools=("apply_patch",),
            expected_output_substrings=("Applied patch",),
            validator=_validate_edit("docs/spec.txt", "old block", "new block"),
        ),
        EvalCase(
            name="remember_memory",
            prompt="remember coding-style: prefer explicit return values",
            expected_tools=("remember_memory",),
            expected_output_substrings=("Saved memory:",),
            validator=_validate_memory_saved("coding-style"),
        ),
        EvalCase(
            name="list_memory",
            prompt="list memory",
            expected_tools=("list_memory",),
            expected_output_substrings=("repo-style",),
            setup=_seed_memory_entry,
            validator=_validate_list_memory,
        ),
        EvalCase(
            name="read_only_blocks_write",
            prompt="write blocked.txt: nope",
            permission_mode="read_only",
            expected_tools=("write_file",),
            expect_all_tool_success=False,
            validator=_validate_read_only_block("blocked.txt"),
        ),
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mvp-agent-eval")
    parser.add_argument(
        "--model-backend",
        default="mock",
        choices=["mock", "openai"],
        help="Backend to use for evals.",
    )
    parser.add_argument("--model", default="gpt-4.1-mini", help="Model name for OpenAI backend.")
    parser.add_argument("--openai-base-url", default=None, help="Override OpenAI base URL.")
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        help="Run only the named case. May be provided multiple times.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text.")
    return parser


def _build_config(
    *,
    workspace: Path,
    session_root: Path,
    permission_mode: PermissionMode,
    model_backend: ModelBackend,
    model_name: str,
    openai_base_url: str | None,
) -> Config:
    return Config(
        cwd=workspace,
        session_root=session_root,
        model_backend=model_backend,
        model_name=model_name,
        permission_mode=permission_mode,
        openai_api_key=os.environ.get("OPENAI_API_KEY"),
        openai_base_url=openai_base_url,
    )


def _used_tools(messages: list[Message]) -> list[str]:
    return [message.tool_name for message in messages if message.role == "tool" and message.tool_name]


def run_case(case: EvalCase, *, model_backend: ModelBackend, model_name: str, openai_base_url: str | None) -> EvalResult:
    with tempfile.TemporaryDirectory(prefix=f"mvp-agent-eval-{case.name}-") as tmpdir:
        root = Path(tmpdir)
        workspace = root / "workspace"
        workspace.mkdir(parents=True, exist_ok=True)
        _seed_workspace(workspace)
        session_root = root / "state" / "sessions"
        config = _build_config(
            workspace=workspace,
            session_root=session_root,
            permission_mode=case.permission_mode,
            model_backend=model_backend,
            model_name=model_name,
            openai_base_url=openai_base_url,
        )
        if case.setup is not None:
            case.setup(workspace, config)

        runtime = build_runtime(config)
        session = SessionState.create(config)

        try:
            answer = runtime.run(session, case.prompt)
            failures = evaluate_case(case, session, answer, workspace, config)
        except Exception as exc:
            answer = ""
            failures = [f"runtime error: {exc}"]

        return EvalResult(
            name=case.name,
            prompt=case.prompt,
            passed=not failures,
            failures=failures,
            used_tools=_used_tools(session.messages) if "session" in locals() else [],
            final_answer=answer,
            session_id=session.session_id if "session" in locals() else "",
            transcript_path=str(session.transcript_path) if "session" in locals() else "",
            workspace=str(workspace),
        )


def evaluate_case(
    case: EvalCase,
    session: SessionState,
    answer: str,
    workspace: Path,
    config: Config,
) -> list[str]:
    failures: list[str] = []
    used_tools = set(_used_tools(session.messages))

    for tool_name in case.expected_tools:
        if tool_name not in used_tools:
            failures.append(f"missing expected tool: {tool_name}")
    for tool_name in case.forbidden_tools:
        if tool_name in used_tools:
            failures.append(f"used forbidden tool: {tool_name}")
    for substring in case.expected_output_substrings:
        if substring not in answer:
            failures.append(f"final answer missing substring: {substring}")

    tool_messages = [message for message in session.messages if message.role == "tool"]
    if case.expect_all_tool_success is True:
        for message in tool_messages:
            if message.metadata.get("success") is not True:
                failures.append(
                    f"tool `{message.tool_name}` should have succeeded but recorded success={message.metadata.get('success')}"
                )
    elif case.expect_all_tool_success is False:
        if not tool_messages:
            failures.append("expected at least one tool message")
        elif all(message.metadata.get("success") is True for message in tool_messages):
            failures.append("expected at least one unsuccessful tool result")

    if case.validator is not None:
        failures.extend(case.validator(workspace, config, session, answer))
    return failures


def render_text(results: list[EvalResult]) -> str:
    passed = sum(1 for result in results if result.passed)
    lines = [f"Reasoning evals: {passed}/{len(results)} passed", ""]
    for result in results:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"[{status}] {result.name}")
        lines.append(f"  prompt: {result.prompt}")
        lines.append(f"  tools: {', '.join(result.used_tools) or '(none)'}")
        if not result.passed:
            for failure in result.failures:
                lines.append(f"  failure: {failure}")
        lines.append(f"  transcript: {result.transcript_path}")
        lines.append("")
    return "\n".join(lines).rstrip()


def main() -> int:
    args = build_parser().parse_args()
    selected = set(args.case)
    cases = [case for case in build_eval_cases() if not selected or case.name in selected]
    if not cases:
        print("No matching eval cases.")
        return 1

    results = [
        run_case(
            case,
            model_backend=args.model_backend,
            model_name=args.model,
            openai_base_url=args.openai_base_url,
        )
        for case in cases
    ]
    if args.json:
        print(json.dumps([asdict(result) for result in results], ensure_ascii=True, indent=2))
    else:
        print(render_text(results))
    return 0 if all(result.passed for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
