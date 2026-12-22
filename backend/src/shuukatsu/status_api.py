"""Authenticated status and settings API routes for the UI."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .config import Settings, load_settings, save_settings
from .state import State, load_state, utcnow


def next_checkin(settings: Settings, state: State, now: datetime) -> datetime | None:
    """When the next check-in email goes out, or None when it cannot be known.

    While paused the answer is the pause end; afterwards it is the
    interval past the last sent check-in. A triggered schedule has no
    next check-in until it is re-armed.
    """
    if state.is_triggered:
        return None
    if state.paused_until is not None and state.paused_until > now:
        return state.paused_until
    if state.last_checkin_sent_at is None:
        return None
    return state.last_checkin_sent_at + timedelta(days=settings.check_in.interval_days)


def install_status_routes(app: FastAPI, data_dir: Path) -> None:
    """Add the /api/status and /api/settings routes (session required)."""

    @app.get("/api/status")
    def get_status() -> dict[str, object]:
        """Summarize what the switch is doing right now."""
        settings = load_settings(data_dir)
        state = load_state(data_dir)
        now = utcnow()
        if state.is_triggered:
            state_name = "triggered"
        elif state.paused_until is not None and state.paused_until > now:
            state_name = "paused"
        else:
            state_name = "pending"
        return {
            "state": state_name,
            "configured": settings.is_configured,
            "next_checkin": next_checkin(settings, state, now),
            "deadline": None if state.is_triggered else state.deadline(settings),
            "paused_until": state.paused_until,
            "last_checkin_sent_at": state.last_checkin_sent_at,
            "triggered_at": state.triggered_at,
            "last_event": state.last_event,
        }

    @app.get("/api/settings")
    def get_settings() -> dict[str, object]:
        """Return the current settings for the form to prefill."""
        return load_settings(data_dir).model_dump(mode="json")

    @app.post("/api/settings")
    def update_settings(settings: Settings) -> dict[str, str]:
        """Validate and persist the settings from the form."""
        # An empty package list is savable: the app simply stays
        # unconfigured (missing_fields still reports it). Only
        # incomplete packages block saving.
        blocking = [
            field for field in settings.missing_fields if field != "package.packages"
        ]
        if blocking:
            raise HTTPException(status_code=422, detail={"missing": blocking})
        save_settings(data_dir, settings)
        return {"status": "saved"}
