from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from mvp_agent.config import Config
from mvp_agent.storage.paths import ensure_dir, project_slug, slugify
from mvp_agent.types import Message


ENTRYPOINT_NAME = "MEMORY.md"


@dataclass(slots=True)
class MemoryRecord:
    slug: str
    title: str
    memory_type: str
    summary: str
    path: Path
    content: str


def get_project_memory_dir(config: Config) -> Path:
    root = ensure_dir(config.session_root.parent / "projects")
    return ensure_dir(root / project_slug(config.cwd) / "memory")


def get_session_memory_path(config: Config, session_id: str) -> Path:
    root = ensure_dir(config.session_root.parent / "session_memory")
    return root / f"{session_id}.md"


def ensure_memory_files(config: Config) -> Path:
    memory_dir = get_project_memory_dir(config)
    entrypoint = memory_dir / ENTRYPOINT_NAME
    if not entrypoint.exists():
        entrypoint.write_text(
            "# Project Memory\n\nThis MEMORY.md is currently empty.\n",
            encoding="utf-8",
        )
    return memory_dir


def remember_memory(
    config: Config,
    *,
    title: str,
    content: str,
    memory_type: str = "project",
) -> MemoryRecord:
    memory_dir = ensure_memory_files(config)
    record_slug = slugify(title)
    file_path = memory_dir / f"{record_slug}.md"
    summary = _first_line_summary(content)
    body = (
        f"---\n"
        f"title: {title}\n"
        f"type: {memory_type}\n"
        f"summary: {summary}\n"
        f"---\n\n"
        f"{content.strip()}\n"
    )
    file_path.write_text(body, encoding="utf-8")
    _upsert_memory_index(memory_dir / ENTRYPOINT_NAME, title=title, slug=record_slug, summary=summary)
    return MemoryRecord(
        slug=record_slug,
        title=title,
        memory_type=memory_type,
        summary=summary,
        path=file_path,
        content=content,
    )


def forget_memory(config: Config, slug_or_title: str) -> bool:
    memory_dir = ensure_memory_files(config)
    records = load_memory_records(config)
    match = next(
        (
            record
            for record in records
            if record.slug == slug_or_title or record.title.lower() == slug_or_title.lower()
        ),
        None,
    )
    if not match:
        return False
    if match.path.exists():
        match.path.unlink()
    _remove_memory_index(memory_dir / ENTRYPOINT_NAME, match.slug)
    return True


def load_memory_records(config: Config) -> list[MemoryRecord]:
    memory_dir = ensure_memory_files(config)
    records: list[MemoryRecord] = []
    for path in sorted(memory_dir.glob("*.md")):
        if path.name == ENTRYPOINT_NAME:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        title = _extract_frontmatter(text, "title") or path.stem
        memory_type = _extract_frontmatter(text, "type") or "project"
        summary = _extract_frontmatter(text, "summary") or _first_line_summary(text)
        records.append(
            MemoryRecord(
                slug=path.stem,
                title=title,
                memory_type=memory_type,
                summary=summary,
                path=path,
                content=text,
            )
        )
    return records


def build_memory_prompt(config: Config) -> str | None:
    if not config.enable_memory:
        return None
    memory_dir = ensure_memory_files(config)
    entrypoint = memory_dir / ENTRYPOINT_NAME
    content = entrypoint.read_text(encoding="utf-8", errors="ignore")
    truncated = truncate_memory_entrypoint(
        content,
        max_lines=config.memory_entrypoint_max_lines,
        max_chars=config.memory_entrypoint_max_chars,
    )
    return (
        f"# Project Memory\n"
        f"You have a persistent, file-based memory system at `{memory_dir}`.\n"
        f"Use it to preserve durable project or user knowledge that matters across sessions.\n\n"
        f"## {ENTRYPOINT_NAME}\n{truncated}"
    )


def find_relevant_memories(config: Config, query: str) -> list[MemoryRecord]:
    if not config.enable_memory:
        return []
    query_terms = {term for term in re.findall(r"[a-zA-Z0-9_]+", query.lower()) if len(term) >= 3}
    if not query_terms:
        return []
    scored: list[tuple[int, MemoryRecord]] = []
    for record in load_memory_records(config):
        haystack = f"{record.title}\n{record.summary}\n{record.content}".lower()
        score = sum(1 for term in query_terms if term in haystack)
        if score > 0:
            scored.append((score, record))
    scored.sort(key=lambda item: (-item[0], item[1].title))
    return [record for _, record in scored[: config.max_recalled_memories]]


def build_relevant_memory_context(config: Config, query: str) -> str | None:
    records = find_relevant_memories(config, query)
    if not records:
        return None
    parts = ["Relevant memories:"]
    for record in records:
        body = record.content[:1200]
        parts.append(f"- {record.title} ({record.memory_type})\n{body}")
    return "\n\n".join(parts)


def update_session_memory(config: Config, session_id: str, messages: list[Message]) -> Path:
    path = get_session_memory_path(config, session_id)
    lines = ["# Session Memory", ""]
    for message in messages[-12:]:
        if message.role == "system":
            continue
        snippet = message.content.strip().replace("\n", " ")[:240]
        if not snippet:
            continue
        lines.append(f"- {message.role}: {snippet}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def load_session_memory(config: Config, session_id: str) -> str | None:
    path = get_session_memory_path(config, session_id)
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8", errors="ignore")[:4000]


def truncate_memory_entrypoint(content: str, *, max_lines: int, max_chars: int) -> str:
    trimmed = content.strip()
    lines = trimmed.splitlines()
    if len(lines) > max_lines:
        trimmed = "\n".join(lines[:max_lines])
    if len(trimmed) > max_chars:
        trimmed = trimmed[:max_chars]
    return trimmed


def _upsert_memory_index(entrypoint: Path, *, title: str, slug: str, summary: str) -> None:
    lines = entrypoint.read_text(encoding="utf-8", errors="ignore").splitlines()
    memory_line = f"- [{title}]({slug}.md) - {summary}"
    replaced = False
    updated: list[str] = []
    for line in lines:
        if f"({slug}.md)" in line:
            updated.append(memory_line)
            replaced = True
        else:
            updated.append(line)
    if not replaced:
        if updated and updated[-1].strip():
            updated.append("")
        updated.append(memory_line)
    entrypoint.write_text("\n".join(updated).rstrip() + "\n", encoding="utf-8")


def _remove_memory_index(entrypoint: Path, slug: str) -> None:
    lines = entrypoint.read_text(encoding="utf-8", errors="ignore").splitlines()
    updated = [line for line in lines if f"({slug}.md)" not in line]
    entrypoint.write_text("\n".join(updated).rstrip() + "\n", encoding="utf-8")


def _first_line_summary(content: str) -> str:
    for line in content.splitlines():
        line = line.strip()
        if line:
            return line[:140]
    return "memory entry"


def _extract_frontmatter(text: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)}:\s*(.+)$", text, re.MULTILINE)
    return match.group(1).strip() if match else None
