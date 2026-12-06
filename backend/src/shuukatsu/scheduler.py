"""The daily scheduler: decides when a check-in is due and when to trigger."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .checkin import send_checkin
from .config import Settings, load_settings
from .mailing import Transport
from .state import State, load_state, save_state, utcnow

#: The trigger sends the package email and marks the state as triggered.
Trigger = Callable[[Settings, State, datetime, Transport], State]


def should_send_checkin(settings: Settings, state: State, now: datetime) -> bool:
    """True when a check-in email is due.

    A check-in is due when nothing is triggered, the pause (if any) is
    over, and either no check-in has ever been sent or the configured
    interval has elapsed since the last one.
    """
    if state.is_triggered:
        return False
    if state.paused_until is not None and state.paused_until > now:
        return False
    if state.last_checkin_sent_at is None:
        return True
    elapsed = now - state.last_checkin_sent_at
    return elapsed >= timedelta(days=settings.check_in.interval_days)


def should_trigger(settings: Settings, state: State, now: datetime) -> bool:
    """True when the deadline has passed and the package must go out."""
    if state.is_triggered:
        return False
    deadline = state.deadline(settings)
    return deadline is not None and deadline <= now


def run_cycle(
    settings: Settings,
    state: State,
    now: datetime,
    transport: Transport,
    trigger: Trigger | None = None,
) -> State:
    """Run one scheduling decision: trigger, check-in, or nothing.

    Triggers take priority over check-ins. Returns the (possibly updated)
    state.
    """
    if should_trigger(settings, state, now):
        if trigger is not None:
            return trigger(settings, state, now, transport)
        return state
    if should_send_checkin(settings, state, now):
        return send_checkin(settings, state, transport=transport)
    return state


def run_due_cycle(
    data_dir: Path, transport: Transport, trigger: Trigger | None = None
) -> None:
    """Load config and state, run one cycle, and persist any change."""
    settings = load_settings(data_dir)
    if not settings.is_configured:
        return
    state = load_state(data_dir)
    updated = run_cycle(settings, state, utcnow(), transport, trigger=trigger)
    if updated != state:
        save_state(data_dir, updated)


def start_cycle_scheduler(
    data_dir: Path,
    transport: Transport,
    interval_hours: float = 24.0,
    trigger: Trigger | None = None,
) -> AsyncIOScheduler:
    """Start the background scheduler that runs one cycle per interval."""

    async def cycle_job() -> None:
        # SMTP is blocking; keep the event loop responsive.
        await asyncio.to_thread(run_due_cycle, data_dir, transport, trigger)

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        cycle_job,
        trigger="interval",
        hours=interval_hours,
        id="shuukatsu-cycle",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.start()
    return scheduler
