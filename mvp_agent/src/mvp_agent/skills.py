from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path
import re
import subprocess

from mvp_agent.config import Config


FRONTMATTER_PATTERN = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
INLINE_SHELL_PATTERN = re.compile(r"!\`([^`]+)\`")


@dataclass(slots=True)
class SkillDefinition:
    name: str
    description: str
    content: str
    path: Path
    source: str
    when_to_use: str = ""
    allowed_tools: tuple[str, ...] = ()
    user_invocable: bool = True
    context: str = "inline"
    shell: str = "bash"
    version: str | None = None
    paths: tuple[str, ...] = ()

    def render(
        self,
        *,
        args: str = "",
        session_id: str,
        cwd: Path,
        enable_shell: bool,
    ) -> str:
        rendered = self.content
        rendered = rendered.replace("${CLAUDE_SKILL_DIR}", str(self.path.parent))
        rendered = rendered.replace("${CLAUDE_SESSION_ID}", session_id)
        rendered = rendered.replace("${ARGUMENTS}", args.strip())
        if enable_shell:
            rendered = _execute_inline_shell_commands(rendered, cwd=cwd, shell=self.shell)
        return rendered


@dataclass(slots=True)
class SkillRegistry:
    skills: dict[str, SkillDefinition] = field(default_factory=dict)

    @classmethod
    def load(cls, config: Config) -> "SkillRegistry":
        skills: dict[str, SkillDefinition] = {}
        for skill in _load_bundled_skills():
            skills[skill.name] = skill
        for directory in _discover_project_skill_dirs(config):
            for skill in _load_skills_from_dir(directory, source="project"):
                skills[skill.name] = skill
        for directory in config.additional_skill_dirs:
            for skill in _load_skills_from_dir(directory, source="additional"):
                skills[skill.name] = skill
        return cls(skills=skills)

    def all(self) -> list[SkillDefinition]:
        return sorted(self.skills.values(), key=lambda skill: skill.name)

    def available(self, *, activated_names: set[str] | None = None) -> list[SkillDefinition]:
        activated = activated_names or set()
        return [
            skill
            for skill in self.all()
            if not skill.paths or skill.name in activated
        ]

    def user_invocable(self) -> list[SkillDefinition]:
        return [skill for skill in self.all() if skill.user_invocable]

    def available_user_invocable(
        self,
        *,
        activated_names: set[str] | None = None,
    ) -> list[SkillDefinition]:
        return [skill for skill in self.available(activated_names=activated_names) if skill.user_invocable]

    def get(self, name: str) -> SkillDefinition:
        try:
            return self.skills[name]
        except KeyError as exc:
            raise KeyError(f"Unknown skill: {name}") from exc

    def maybe_from_query(self, query: str) -> list[SkillDefinition]:
        requested: list[SkillDefinition] = []
        lowered = query.lower()
        for skill in self.user_invocable():
            if f"/{skill.name.lower()}" in lowered or f"skill {skill.name.lower()}" in lowered:
                requested.append(skill)
        return requested

    def resolve_selected(self, config: Config, latest_query: str) -> list[SkillDefinition]:
        selected_names = list(config.selected_skills)
        selected_names.extend(skill.name for skill in self.maybe_from_query(latest_query))
        seen: set[str] = set()
        selected: list[SkillDefinition] = []
        for name in selected_names:
            if name in seen or name not in self.skills:
                continue
            seen.add(name)
            selected.append(self.skills[name])
        return selected

    def activate_for_paths(self, file_paths: list[str], cwd: Path) -> list[SkillDefinition]:
        activated: list[SkillDefinition] = []
        seen: set[str] = set()
        for file_path in file_paths:
            relative_path = _to_relative_path(file_path, cwd)
            if not relative_path:
                continue
            for skill in self.all():
                if skill.name in seen or not skill.paths:
                    continue
                if any(_path_matches(pattern, relative_path) for pattern in skill.paths):
                    activated.append(skill)
                    seen.add(skill.name)
        return activated


def _load_bundled_skills() -> list[SkillDefinition]:
    bundled_dir = Path(__file__).resolve().parents[2] / "skills"
    return _load_skills_from_dir(bundled_dir, source="bundled")


def _discover_project_skill_dirs(config: Config) -> list[Path]:
    result: list[Path] = []
    seen: set[Path] = set()
    current = config.cwd.resolve()
    home = Path.home().resolve()
    while True:
        candidate = current / ".claude" / "skills"
        if candidate.is_dir() and candidate not in seen:
            result.append(candidate)
            seen.add(candidate)
        if current == current.parent or current == home:
            break
        current = current.parent
    return result


def _load_skills_from_dir(base_dir: Path, *, source: str) -> list[SkillDefinition]:
    if not base_dir.exists():
        return []
    skills: list[SkillDefinition] = []
    for child in sorted(base_dir.iterdir(), key=lambda path: path.name):
        if not child.is_dir():
            continue
        skill_file = child / "SKILL.md"
        if not skill_file.exists():
            continue
        skills.append(_parse_skill_file(skill_file, source=source))
    return skills


def _parse_skill_file(path: Path, *, source: str) -> SkillDefinition:
    text = path.read_text(encoding="utf-8", errors="ignore")
    frontmatter, body = _split_frontmatter(text)
    name = str(frontmatter.get("name") or path.parent.name).strip()
    description = str(frontmatter.get("description") or f"Skill {name}").strip()
    when_to_use = str(frontmatter.get("when_to_use") or "").strip()
    allowed_tools = _as_string_tuple(frontmatter.get("allowed_tools"))
    user_invocable = _as_bool(frontmatter.get("user_invocable"), default=True)
    context = str(frontmatter.get("context") or "inline").strip() or "inline"
    shell = str(frontmatter.get("shell") or "bash").strip() or "bash"
    version = frontmatter.get("version")
    paths = _as_string_tuple(frontmatter.get("paths"))
    return SkillDefinition(
        name=name,
        description=description,
        content=body.strip(),
        path=path,
        source=source,
        when_to_use=when_to_use,
        allowed_tools=allowed_tools,
        user_invocable=user_invocable,
        context=context,
        shell=shell,
        version=str(version).strip() if version is not None else None,
        paths=paths,
    )


def _split_frontmatter(text: str) -> tuple[dict[str, object], str]:
    match = FRONTMATTER_PATTERN.match(text)
    if not match:
        return {}, text
    raw_frontmatter = match.group(1)
    body = text[match.end():]
    parsed: dict[str, object] = {}
    for line in raw_frontmatter.splitlines():
        if ":" not in line:
            continue
        key, raw_value = line.split(":", 1)
        parsed[key.strip()] = _parse_frontmatter_value(raw_value.strip())
    return parsed, body


def _parse_frontmatter_value(value: str) -> object:
    if not value:
        return ""
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return tuple(part.strip().strip("'\"") for part in inner.split(","))
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return value.strip().strip("'\"")


def _as_string_tuple(value: object) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, tuple):
        return tuple(str(item).strip() for item in value if str(item).strip())
    if isinstance(value, list):
        return tuple(str(item).strip() for item in value if str(item).strip())
    rendered = str(value).strip()
    return (rendered,) if rendered else ()


def _as_bool(value: object, *, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    lowered = str(value).strip().lower()
    if lowered in {"true", "1", "yes"}:
        return True
    if lowered in {"false", "0", "no"}:
        return False
    return default


def _execute_inline_shell_commands(text: str, *, cwd: Path, shell: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        command = match.group(1).strip()
        if not command:
            return ""
        completed = subprocess.run(
            [shell, "-lc", command],
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        output = completed.stdout.strip()
        if completed.returncode != 0:
            stderr = completed.stderr.strip()
            return f"[inline-shell-error] {stderr or f'exit_code={completed.returncode}'}"
        return output

    return INLINE_SHELL_PATTERN.sub(_replace, text)


def _to_relative_path(file_path: str, cwd: Path) -> str | None:
    try:
        resolved = Path(file_path).resolve()
        relative = resolved.relative_to(cwd.resolve())
    except Exception:
        return None
    return relative.as_posix()


def _path_matches(pattern: str, relative_path: str) -> bool:
    normalized_pattern = pattern.strip().lstrip("./")
    normalized_path = relative_path.strip().lstrip("./")
    if not normalized_pattern:
        return False
    if normalized_pattern.endswith("/**"):
        prefix = normalized_pattern[:-3].rstrip("/")
        return normalized_path == prefix or normalized_path.startswith(f"{prefix}/")
    return fnmatch(normalized_path, normalized_pattern)
