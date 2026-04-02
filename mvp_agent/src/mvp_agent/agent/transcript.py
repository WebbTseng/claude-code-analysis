from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from mvp_agent.types import Message


class TranscriptStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def append(self, message: Message) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(message), ensure_ascii=True) + "\n")

    def load(self) -> list[Message]:
        if not self.path.exists():
            return []
        messages: list[Message] = []
        with self.path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                messages.append(Message(**payload))
        return messages
