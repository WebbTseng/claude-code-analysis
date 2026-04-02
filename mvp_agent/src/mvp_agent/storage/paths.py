from __future__ import annotations

from pathlib import Path
import re


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-").lower()
    return slug or "default"


def project_slug(cwd: Path) -> str:
    return slugify(str(cwd.resolve()))
