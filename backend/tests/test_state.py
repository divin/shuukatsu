"""Tests for the state model (state.json)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from shuukatsu.config import Settings
from shuukatsu.state import State, load_state, save_state


def test_default_state_is_idle() -> None:
    state = State()
    assert state.is_triggered is False
    assert state.deadline(Settings()) is None


def test_deadline_is_checkin_plus_window() -> None:
    settings = Settings(check_in={"deadline_window_days": 60})
    state = State(last_checkin_sent_at=datetime(2026, 12, 1, tzinfo=UTC))
    deadline = state.deadline(settings)
    assert deadline is not None
    assert deadline == datetime(2027, 1, 30, tzinfo=UTC)


def test_pause_deadline_overrides_checkin_deadline() -> None:
    settings = Settings()
    state = State(
        last_checkin_sent_at=datetime(2026, 12, 1, tzinfo=UTC),
        paused_until=datetime(2027, 2, 1, tzinfo=UTC),
    )
    deadline = state.deadline(settings)
    assert deadline is not None
    assert deadline == datetime(2027, 2, 1, tzinfo=UTC)


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    state = State(
        last_checkin_sent_at=datetime(2026, 12, 1, tzinfo=UTC),
        confirm_token="ab" * 32,
        pause_token="cd" * 32,
        triggered_at=datetime(2027, 1, 1, tzinfo=UTC),
        last_event="check-in sent",
    )
    save_state(tmp_path, state)
    loaded = load_state(tmp_path)
    assert loaded == state
    assert loaded.is_triggered is True
