from __future__ import annotations

from mvp_agent.types import Message


def prepend_runtime_context(
    messages: list[Message],
    *,
    user_context: dict[str, str],
    system_context: dict[str, str],
) -> list[Message]:
    prefixed: list[Message] = []
    if system_context:
        prefixed.append(
            Message(
                role="system",
                content=_render_context_block("Runtime system context", system_context),
            )
        )
    if user_context:
        prefixed.append(
            Message(
                role="user",
                content=_render_context_block("Runtime user context", user_context),
            )
        )
    return prefixed + messages


def _render_context_block(title: str, context: dict[str, str]) -> str:
    lines = [f"{title}:"]
    for key, value in context.items():
        lines.append(f"[{key}]")
        lines.append(value)
        lines.append("")
    return "\n".join(lines).strip()


def trim_messages(
    messages: list[Message],
    *,
    max_messages: int,
    max_chars: int,
) -> list[Message]:
    if len(messages) <= max_messages and sum(len(message.content) for message in messages) <= max_chars:
        return messages

    system_messages = [message for message in messages if message.role == "system"]
    non_system = [message for message in messages if message.role != "system"]

    trimmed: list[Message] = non_system[-max_messages:]
    total_chars = sum(len(message.content) for message in system_messages + trimmed)
    while trimmed and total_chars > max_chars:
        removed = trimmed.pop(0)
        total_chars -= len(removed.content)

    return system_messages + trimmed


def apply_context_budget(
    messages: list[Message],
    *,
    max_messages: int,
    max_chars: int,
    reserved_output_chars: int,
) -> list[Message]:
    effective_chars = max(1000, max_chars - reserved_output_chars)
    return trim_messages(
        messages,
        max_messages=max_messages,
        max_chars=effective_chars,
    )
