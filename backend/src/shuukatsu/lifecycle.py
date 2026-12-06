"""Pure state transitions behind the token endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta

from .config import Settings
from .state import State


class InvalidToken(Exception):
    """The presented token is not valid for the current state."""


def confirm(state: State, now: datetime, token: str) -> State:
    """Acknowledge the live check-in and restart the cycle.

    The cycle restarts at ``now``: the next check-in goes out after the
    configured interval, the deadline window runs from here.
    """
    if state.confirm_token is None or state.confirm_token != token:
        raise InvalidToken
    return State(
        last_checkin_sent_at=now,
        confirm_token=None,
        pause_token=None,
        paused_until=state.paused_until,
        triggered_at=state.triggered_at,
        last_event="check-in confirmed",
    )


def pause(settings: Settings, state: State, now: datetime, token: str) -> State:
    """Pause check-ins for the configured number of days."""
    if state.pause_token is None or state.pause_token != token:
        raise InvalidToken
    return State(
        last_checkin_sent_at=state.last_checkin_sent_at,
        confirm_token=None,
        pause_token=None,
        paused_until=now + timedelta(days=settings.check_in.pause_days),
        triggered_at=state.triggered_at,
        last_event="check-in paused",
    )


def rearm(state: State, now: datetime, token: str) -> State:
    """Re-arm the schedule after a triggered package (false positive)."""
    if state.confirm_token is None or state.confirm_token != token:
        raise InvalidToken
    return State(
        last_checkin_sent_at=now,
        confirm_token=None,
        pause_token=None,
        paused_until=state.paused_until,
        triggered_at=None,
        last_event="re-armed",
    )
