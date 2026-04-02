from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any

from mvp_agent.safety.permissions import PermissionManager
from mvp_agent.agent.memory import update_session_memory
from mvp_agent.skills import SkillRegistry
from mvp_agent.tools.base import ToolContext, ToolDefinition
from mvp_agent.tools.registry import ToolRegistry
from mvp_agent.types import Message

from .context_manager import apply_context_budget, prepend_runtime_context
from .model import ModelClient
from .prompt_builder import build_effective_system_prompt
from .query_context import build_query_context
from .session import SessionState
from .tool_orchestration import ToolOrchestrator


@dataclass(slots=True)
class AgentRuntime:
    model: ModelClient
    tools: ToolRegistry
    skills: SkillRegistry
    permissions: PermissionManager
    session_allowlist: set[str] = field(default_factory=set)
    progress_callback: callable | None = None

    def run(self, session: SessionState, user_input: str) -> str:
        session.append(Message(role="user", content=user_input))
        orchestrator = ToolOrchestrator(
            tools=self.tools,
            permissions=self.permissions,
            confirm_tool_call=self._confirm,
        )

        for turn_index in range(session.config.max_turns):
            query_context = build_query_context(
                session.config,
                skills=self.skills,
                session_id=session.session_id,
                latest_query=user_input,
                touched_paths=_collect_touched_paths(session.messages),
            )
            effective_system_prompt = build_effective_system_prompt(
                session.config,
                tools=self.tools,
                skills=self.skills,
                query_context=query_context,
            )
            _set_system_message(session, effective_system_prompt)
            session.messages = apply_context_budget(
                session.messages,
                max_messages=session.config.max_context_messages,
                max_chars=session.config.max_context_chars,
                reserved_output_chars=session.config.reserved_output_chars,
            )
            response = self.model.complete(
                messages=prepend_runtime_context(
                    session.messages,
                    user_context=query_context.user_context,
                    system_context=query_context.system_context,
                ),
                tools=self.tools.specs(),
                system_prompt=effective_system_prompt,
            )

            if response.assistant_text or response.tool_calls:
                session.append(
                    Message(
                        role="assistant",
                        content=response.assistant_text,
                        metadata={
                            "tool_calls": [
                                {
                                    "id": call.id,
                                    "type": "function",
                                    "function": {
                                        "name": call.name,
                                        "arguments": json.dumps(call.arguments),
                                    },
                                }
                                for call in response.tool_calls
                            ]
                        }
                        if response.tool_calls
                        else {},
                    )
                )

            if not response.tool_calls:
                update_session_memory(session.config, session.session_id, session.messages)
                return response.assistant_text

            batch = orchestrator.run_batch(
                response.tool_calls,
                ToolContext(
                    cwd=session.config.cwd,
                    session_id=session.session_id,
                    config=session.config,
                    report_progress=self.progress_callback,
                    run_subagent=lambda prompt, selected_skills: self._run_subagent(
                        session,
                        prompt,
                        selected_skills,
                    ),
                ),
            )

            for outcome in batch.outcomes:
                session.append(
                    Message(
                        role="tool",
                        content=outcome.result.display_content or outcome.result.content,
                        tool_call_id=outcome.tool_call.id,
                        tool_name=outcome.tool_call.name,
                        metadata={
                            "success": outcome.result.success,
                            "artifact_path": outcome.result.artifact_path,
                            "truncated": outcome.result.truncated,
                            "tool_metadata": outcome.result.metadata,
                            "turn_index": turn_index,
                            "validation_error": outcome.validation_error,
                            "execution_error": outcome.execution_error,
                            "permission_reason": (
                                outcome.permission_decision.reason
                                if outcome.permission_decision
                                else None
                            ),
                        },
                    )
                )
            update_session_memory(session.config, session.session_id, session.messages)

        raise RuntimeError("Max turns reached without final answer")

    def _run_subagent(
        self,
        parent_session: SessionState,
        prompt: str,
        selected_skills: tuple[str, ...],
    ) -> str:
        fork_config = replace(
            parent_session.config,
            selected_skills=selected_skills,
            active_skill_stack=parent_session.config.active_skill_stack + selected_skills,
        )
        fork_session = SessionState.create(fork_config)
        return self.run(fork_session, prompt)

    def _confirm(self, tool: ToolDefinition, args: dict, reason: str) -> bool:
        tool_name = tool.name
        if tool_name in self.session_allowlist:
            return True

        preview = self._format_approval_preview(tool_name, args)
        while True:
            print(preview)
            choice = input(
                f"Approve {tool_name}? [{reason}] [y]es/[a]lways this session/[p]rint args/[n]o: "
            ).strip().lower()
            if choice in {"y", "yes"}:
                return True
            if choice in {"a", "always"}:
                self.session_allowlist.add(tool_name)
                return True
            if choice in {"n", "no", ""}:
                return False
            if choice in {"p", "print"}:
                print(json.dumps(args, indent=2, ensure_ascii=True))
                continue
            print("Invalid choice. Use y, a, p, or n.")

    def _format_approval_preview(self, tool_name: str, args: dict) -> str:
        if tool_name == "bash":
            return f"\nTool: bash\nCommand: {args.get('command', '')}\n"
        if tool_name in {"write_file", "edit_file"}:
            path = args.get("path", "")
            if tool_name == "write_file":
                snippet = str(args.get("content", ""))[:240]
                return f"\nTool: write_file\nPath: {path}\nContent preview:\n{snippet}\n"
            snippet_old = str(args.get("old_text", ""))[:120]
            snippet_new = str(args.get("new_text", ""))[:120]
            return (
                f"\nTool: edit_file\nPath: {path}\n"
                f"Old text preview:\n{snippet_old}\n\nNew text preview:\n{snippet_new}\n"
            )
        return f"\nTool: {tool_name}\nArgs: {args}\n"


def _set_system_message(session: SessionState, system_prompt: str) -> None:
    system_message = Message(role="system", content=system_prompt)
    if session.messages and session.messages[0].role == "system":
        session.messages[0] = system_message
        return
    session.messages.insert(0, system_message)


def _collect_touched_paths(messages: list[Message]) -> list[str]:
    touched_paths: list[str] = []
    seen: set[str] = set()
    for message in messages:
        if message.role != "tool":
            continue
        tool_metadata = message.metadata.get("tool_metadata")
        if isinstance(tool_metadata, dict):
            value = tool_metadata.get("path")
            if isinstance(value, str) and value and value not in seen:
                seen.add(value)
                touched_paths.append(value)
        artifact_path = message.metadata.get("artifact_path")
        if isinstance(artifact_path, str) and artifact_path and artifact_path not in seen:
            seen.add(artifact_path)
            touched_paths.append(artifact_path)
    return touched_paths
