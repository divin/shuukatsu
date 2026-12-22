"""Tests for the scheduler's due-date logic and cycle run."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from shuukatsu.config import Settings
from shuukatsu.scheduler import (
    run_cycle,
    run_due_cycle,
    should_send_checkin,
    should_trigger,
)
from shuukatsu.state import State, load_state

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def make_settings() -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={
            "recipient": "me@example.com",
            "interval_days": 30,
            "deadline_window_days": 60,
        },
        package={
            "packages": [
                {"id": "a", "email": "a@example.com", "subject": "s", "body": "b"}
            ]
        },
    )


def capturing_transport() -> tuple[
    list[object], Callable[[str, int, str, str, object], None]
]:
    """A transport that records messages instead of sending them."""
    captured: list[object] = []

    def transport(
        host: str, port: int, username: str, password: str, message: object
    ) -> None:
        captured.append(message)

    return captured, transport


def test_should_send_checkin_on_fresh_state() -> None:
    assert should_send_checkin(make_settings(), State(), NOW) is True


def test_should_not_send_checkin_when_recent() -> None:
    state = State(last_checkin_sent_at=NOW - timedelta(days=1))
    assert should_send_checkin(make_settings(), state, NOW) is False


def test_should_send_checkin_when_interval_elapsed() -> None:
    state = State(last_checkin_sent_at=NOW - timedelta(days=31))
    assert should_send_checkin(make_settings(), state, NOW) is True


def test_should_not_send_checkin_while_paused() -> None:
    state = State(
        last_checkin_sent_at=NOW - timedelta(days=31),
        paused_until=NOW + timedelta(days=5),
    )
    assert should_send_checkin(make_settings(), state, NOW) is False


def test_should_send_checkin_after_pause_with_interval_elapsed() -> None:
    state = State(
        last_checkin_sent_at=NOW - timedelta(days=31),
        paused_until=NOW - timedelta(days=1),
    )
    assert should_send_checkin(make_settings(), state, NOW) is True


def test_should_not_send_checkin_when_triggered() -> None:
    state = State(triggered_at=NOW)
    assert should_send_checkin(make_settings(), state, NOW) is False


def test_should_trigger_when_deadline_passed() -> None:
    state = State(last_checkin_sent_at=NOW - timedelta(days=61))
    assert should_trigger(make_settings(), state, NOW) is True


def test_should_not_trigger_before_deadline() -> None:
    state = State(last_checkin_sent_at=NOW - timedelta(days=10))
    assert should_trigger(make_settings(), state, NOW) is False


def test_should_not_trigger_again_when_already_triggered() -> None:
    state = State(triggered_at=NOW - timedelta(days=2))
    assert should_trigger(make_settings(), state, NOW) is False


def test_run_cycle_sends_checkin_when_due() -> None:
    captured, transport = capturing_transport()
    updated = run_cycle(make_settings(), State(), NOW, transport=transport)
    assert len(captured) == 1
    assert updated.last_checkin_sent_at is not None
    assert updated.last_event == "check-in sent"


def test_run_cycle_is_idle_when_not_due() -> None:
    captured, transport = capturing_transport()
    state = State(last_checkin_sent_at=NOW - timedelta(days=1))
    updated = run_cycle(make_settings(), state, NOW, transport=transport)
    assert len(captured) == 0
    assert updated == state


def test_run_cycle_calls_trigger_when_deadline_passed() -> None:
    captured, transport = capturing_transport()
    state = State(last_checkin_sent_at=NOW - timedelta(days=61))

    def fake_trigger(settings, current, now, transport):
        current.triggered_at = now
        current.last_event = "package sent"
        return current

    updated = run_cycle(
        make_settings(), state, NOW, transport=transport, trigger=fake_trigger
    )
    assert updated.triggered_at is not None
    assert len(captured) == 0  # the trigger, not a check-in, ran


def test_run_due_cycle_noops_when_unconfigured(tmp_path: Path) -> None:
    captured, transport = capturing_transport()
    run_due_cycle(tmp_path, transport=transport)
    assert len(captured) == 0
    assert not (tmp_path / "state.json").exists()


def test_run_due_cycle_sends_checkin_when_configured(tmp_path: Path) -> None:
    from shuukatsu.config import save_settings

    captured, transport = capturing_transport()
    save_settings(tmp_path, make_settings())
    run_due_cycle(tmp_path, transport=transport)
    assert len(captured) == 1
    assert load_state(tmp_path).last_checkin_sent_at is not None
