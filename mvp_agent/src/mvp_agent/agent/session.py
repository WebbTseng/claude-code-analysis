from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from mvp_agent.config import Config
from mvp_agent.storage.paths import ensure_dir
from mvp_agent.types import Message

from .transcript import TranscriptStore


@dataclass(slots=True)
class SessionState:
    session_id: str
    config: Config
    transcript: TranscriptStore
    messages: list[Message] = field(default_factory=list)

    @classmethod
    def create(cls, config: Config) -> "SessionState":
        ensure_dir(config.session_root)
        session_id = uuid4().hex[:12]
        transcript_path = config.session_root / f"{session_id}.jsonl"
        return cls(
            session_id=session_id,
            config=config,
            transcript=TranscriptStore(transcript_path),
        )

    @classmethod
    def resume(cls, config: Config, session_id: str) -> "SessionState":
        ensure_dir(config.session_root)
        transcript_path = config.session_root / f"{session_id}.jsonl"
        state = cls(
            session_id=session_id,
            config=config,
            transcript=TranscriptStore(transcript_path),
        )
        state.messages = state.transcript.load()
        return state

    def append(self, message: Message) -> None:
        self.messages.append(message)
        self.transcript.append(message)

    @property
    def transcript_path(self) -> Path:
        return self.transcript.path
