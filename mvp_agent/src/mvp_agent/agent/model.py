from __future__ import annotations

import json
import re
from typing import Protocol
from uuid import uuid4

from mvp_agent.config import Config
from mvp_agent.types import Message, ModelResponse, ToolCall


class ModelClient(Protocol):
    def complete(
        self,
        messages: list[Message],
        tools: list[dict],
        system_prompt: str,
    ) -> ModelResponse:
        ...


class OpenAIModelClient:
    def __init__(self, config: Config) -> None:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "openai package is not installed. Run `pip install -e .` in a virtualenv."
            ) from exc

        if not config.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when --model-backend=openai")

        self._client = OpenAI(api_key=config.openai_api_key, base_url=config.openai_base_url)
        self._model_name = config.model_name

    def complete(
        self,
        messages: list[Message],
        tools: list[dict],
        system_prompt: str,
    ) -> ModelResponse:
        response = self._client.chat.completions.create(
            model=self._model_name,
            messages=self._to_openai_messages(messages, system_prompt),
            tools=[self._to_openai_tool(tool) for tool in tools],
            tool_choice="auto",
        )
        choice = response.choices[0].message
        tool_calls = [
            ToolCall(
                id=tool_call.id,
                name=tool_call.function.name,
                arguments=json.loads(tool_call.function.arguments),
            )
            for tool_call in (choice.tool_calls or [])
        ]
        assistant_text = choice.content or ""
        return ModelResponse(
            assistant_text=assistant_text,
            tool_calls=tool_calls,
            usage=(response.usage.model_dump() if response.usage else {}),
            raw=response,
        )

    def _to_openai_messages(self, messages: list[Message], system_prompt: str) -> list[dict]:
        converted: list[dict] = [{"role": "system", "content": system_prompt}]
        for message in messages:
            if message.role == "system":
                continue
            if message.role == "user":
                converted.append({"role": message.role, "content": message.content})
                continue

            if message.role == "assistant":
                payload: dict = {"role": "assistant", "content": message.content or ""}
                tool_calls = message.metadata.get("tool_calls")
                if tool_calls:
                    payload["tool_calls"] = tool_calls
                converted.append(payload)
                continue

            converted.append(
                {
                    "role": "tool",
                    "tool_call_id": message.tool_call_id,
                    "content": message.content,
                }
            )
        return converted

    def _to_openai_tool(self, tool: dict) -> dict:
        return {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }


class MockModelClient:
    """Rule-based backend for validating the agent loop before wiring a real LLM."""

    def complete(
        self,
        messages: list[Message],
        tools: list[dict],
        system_prompt: str,
    ) -> ModelResponse:
        del tools, system_prompt
        if messages and messages[-1].role == "tool":
            tool_name = messages[-1].tool_name
            return ModelResponse(
                assistant_text=f"Tool `{tool_name}` completed. Result:\n\n{messages[-1].content}"
            )

        user_message = next(message for message in reversed(messages) if message.role == "user")
        content = user_message.content.strip()

        skill_match = re.search(
            r"(?:^/\s*|use\s+/?skill\s+|use\s+/)([a-zA-Z0-9_.:-]+)(?:\s+(.*))?$",
            content,
            re.IGNORECASE | re.DOTALL,
        )
        if skill_match:
            skill_name = skill_match.group(1).strip()
            skill_args = (skill_match.group(2) or "").strip()
            return ModelResponse(
                assistant_text=f"I will load the `{skill_name}` skill.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="use_skill",
                        arguments={"skill": skill_name, "args": skill_args},
                    )
                ],
            )

        read_match = re.search(r"\bread\s+(.+)$", content, re.IGNORECASE)
        if read_match:
            path = read_match.group(1).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will read `{path}`.",
                tool_calls=[ToolCall(id=self._id(), name="read_file", arguments={"path": path})],
            )

        list_memory_match = re.search(r"\b(list memory|show memories)\b", content, re.IGNORECASE)
        if list_memory_match:
            return ModelResponse(
                assistant_text="I will list memory entries.",
                tool_calls=[ToolCall(id=self._id(), name="list_memory", arguments={})],
            )

        remember_match = re.search(
            r"\bremember\s+(.+?)\s*:\s*(.+)$",
            content,
            re.IGNORECASE | re.DOTALL,
        )
        if remember_match:
            title = remember_match.group(1).strip().strip("'\"")
            memory_content = remember_match.group(2).strip()
            return ModelResponse(
                assistant_text=f"I will remember `{title}`.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="remember_memory",
                        arguments={"title": title, "content": memory_content},
                    )
                ],
            )

        forget_match = re.search(r"\bforget\s+(.+)$", content, re.IGNORECASE)
        if forget_match:
            slug_or_title = forget_match.group(1).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will forget `{slug_or_title}`.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="forget_memory",
                        arguments={"slug_or_title": slug_or_title},
                    )
                ],
            )

        list_match = re.search(r"\b(list|ls)\s+(.+)$", content, re.IGNORECASE)
        if list_match:
            path = list_match.group(2).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will list `{path}`.",
                tool_calls=[ToolCall(id=self._id(), name="list_dir", arguments={"path": path})],
            )

        glob_match = re.search(r"\bglob\s+(.+)$", content, re.IGNORECASE)
        if glob_match:
            pattern = glob_match.group(1).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will glob `{pattern}`.",
                tool_calls=[ToolCall(id=self._id(), name="glob_files", arguments={"pattern": pattern})],
            )

        grep_match = re.search(r"\bgrep\s+(.+)$", content, re.IGNORECASE)
        if grep_match:
            pattern = grep_match.group(1).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will grep for `{pattern}`.",
                tool_calls=[ToolCall(id=self._id(), name="grep_text", arguments={"pattern": pattern})],
            )

        bash_match = re.search(r"\b(run|exec|execute)\s+(.+)$", content, re.IGNORECASE)
        if bash_match:
            command = bash_match.group(2).strip()
            return ModelResponse(
                assistant_text=f"I will run `{command}`.",
                tool_calls=[ToolCall(id=self._id(), name="bash", arguments={"command": command})],
            )

        write_match = re.search(
            r"\bwrite\s+(.+?)\s*:\s*(.+)$",
            content,
            re.IGNORECASE | re.DOTALL,
        )
        if write_match:
            path = write_match.group(1).strip().strip("'\"")
            file_content = write_match.group(2)
            return ModelResponse(
                assistant_text=f"I will write `{path}`.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="write_file",
                        arguments={"path": path, "content": file_content},
                    )
                ],
            )

        edit_match = re.search(
            r"\bedit\s+(.+?)\s*:\s*replace\s+(.+?)\s+with\s+(.+)$",
            content,
            re.IGNORECASE | re.DOTALL,
        )
        if edit_match:
            path = edit_match.group(1).strip().strip("'\"")
            old_text = edit_match.group(2).strip().strip("'\"")
            new_text = edit_match.group(3).strip().strip("'\"")
            return ModelResponse(
                assistant_text=f"I will edit `{path}`.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="edit_file",
                        arguments={
                            "path": path,
                            "old_text": old_text,
                            "new_text": new_text,
                        },
                    )
                ],
            )

        patch_match = re.search(
            r"\bpatch\s+(.+?)\s*:\s*(.+)$",
            content,
            re.IGNORECASE | re.DOTALL,
        )
        if patch_match:
            path = patch_match.group(1).strip().strip("'\"")
            patch = patch_match.group(2)
            return ModelResponse(
                assistant_text=f"I will patch `{path}`.",
                tool_calls=[
                    ToolCall(
                        id=self._id(),
                        name="apply_patch",
                        arguments={"path": path, "patch": patch},
                    )
                ],
            )

        return ModelResponse(
            assistant_text=(
                "Mock backend active. Try commands like:\n"
                "- read README.md\n"
                "- list .\n"
                "- glob src/**/*.py\n"
                "- grep ToolResult\n"
                "- /investigate\n"
                "- use skill code_review\n"
                "- remember user-preference: prefers concise answers\n"
                "- list memory\n"
                "- forget user-preference\n"
                "- run ls\n"
                "- write notes.txt: hello\n"
                "- edit notes.txt: replace hello with hi\n"
                "- patch notes.txt: old text>>>new text"
            )
        )

    def _id(self) -> str:
        return uuid4().hex[:8]
