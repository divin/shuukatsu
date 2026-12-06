"""Runtime state, persisted as state.json in the data directory."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from .config import Settings, atomic_write_json


def utcnow() -> datetime:
    """Current UTC time, timezone-aware."""
    return datetime.now(UTC)


class State(BaseModel):
    """What the switch is doing right now.

    Only one thing can be pending at a time: a live check-in (with its
    deadline), a pause (with its deadline), or a triggered package.
    """

    last_checkin_sent_at: datetime | None = None
    confirm_token: str | None = None
    pause_token: str | None = None
    paused_until: datetime | None = None
    triggered_at: datetime | None = None
    last_event: str | None = None

    @property
    def is_triggered(self) -> bool:
        """True once the package has been sent and is awaiting re-arm."""
        return self.triggered_at is not None

    def deadline(self, settings: Settings) -> datetime | None:
        """Moment the package goes out, or None when nothing is pending."""
        deadlines: list[datetime] = []
        if self.last_checkin_sent_at is not None:
            deadlines.append(
                self.last_checkin_sent_at
                + timedelta(days=settings.check_in.deadline_window_days)
            )
        if self.paused_until is not None:
            deadlines.append(self.paused_until)
        if not deadlines:
            return None
        return max(deadlines)


def state_path(data_dir: Path) -> Path:
    """Path of state.json inside the data directory."""
    return data_dir / "state.json"


def load_state(data_dir: Path) -> State:
    """Load state from disk, returning a fresh state when the file is absent."""
    path = state_path(data_dir)
    if not path.exists():
        return State()
    return State.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_state(data_dir: Path, state: State) -> None:
    """Persist state atomically (temp file + rename)."""
    atomic_write_json(state_path(data_dir), state.model_dump_json(indent=2))


def reset_state(data_dir: Path) -> None:
    """Remove state.json so the next load starts fresh."""
    path = state_path(data_dir)
    if path.exists():
        path.unlink()
    for stale in (path.with_name(path.name + ".tmp"),):
        if stale.exists():
            stale.unlink()
