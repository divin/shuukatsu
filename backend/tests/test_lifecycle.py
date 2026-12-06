"""Tests for the pure state transitions behind the token endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from shuukatsu.config import Settings
from shuukatsu.lifecycle import InvalidToken, confirm, pause, rearm
from shuukatsu.state import State

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def make_settings() -> Settings:
    return Settings(check_in={"pause_days": 30, "interval_days": 30})


def active_state() -> State:
    return State(
        last_checkin_sent_at=NOW,
        confirm_token="c" * 64,
        pause_token="p" * 64,
    )


def test_confirm_with_valid_token_restarts_cycle() -> None:
    updated = confirm(active_state(), NOW, token="c" * 64)
    assert updated.last_checkin_sent_at == NOW
    assert updated.confirm_token is None
    assert updated.pause_token is None
    assert updated.last_event == "check-in confirmed"


def test_confirm_with_wrong_token_fails() -> None:
    with pytest.raises(InvalidToken):
        confirm(active_state(), NOW, token="x" * 64)


def test_confirm_without_active_checkin_fails() -> None:
    with pytest.raises(InvalidToken):
        confirm(State(), NOW, token="c" * 64)


def test_pause_with_valid_token_sets_pause() -> None:
    updated = pause(make_settings(), active_state(), NOW, token="p" * 64)
    assert updated.paused_until is not None
    assert (updated.paused_until - NOW).days == 30
    assert updated.confirm_token is None
    assert updated.pause_token is None
    assert updated.last_event == "check-in paused"


def test_pause_with_wrong_token_fails() -> None:
    with pytest.raises(InvalidToken):
        pause(make_settings(), active_state(), NOW, token="x" * 64)


def test_rearm_with_valid_token_clears_triggered() -> None:
    state = State(triggered_at=NOW, confirm_token="r" * 64)
    updated = rearm(state, NOW, token="r" * 64)
    assert updated.triggered_at is None
    assert updated.last_checkin_sent_at == NOW
    assert updated.confirm_token is None
    assert updated.last_event == "re-armed"


def test_rearm_with_wrong_token_fails() -> None:
    state = State(triggered_at=NOW, confirm_token="r" * 64)
    with pytest.raises(InvalidToken):
        rearm(state, NOW, token="x" * 64)
