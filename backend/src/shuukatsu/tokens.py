"""Public token endpoints: the confirm and pause links in the emails."""

from __future__ import annotations

from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from .config import Settings, load_settings
from .lifecycle import InvalidToken, confirm, pause, rearm
from .mailing import Transport
from .state import load_state, save_state, utcnow


def _page(title: str, message: str) -> str:
    """A small standalone result page, styled with the site CSS."""
    return f"""<!doctype html>
<html lang="en" data-theme="dusk">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>shuukatsu — {title}</title>
    <script>
      try {{
        const stored = localStorage.getItem("kohaku-theme");
        if (stored) document.documentElement.dataset.theme = stored;
      }} catch (error) {{}}
    </script>
    <link rel="stylesheet" href="/kohaku/kohaku.css">
    <link rel="stylesheet" href="/main.css">
  </head>
  <body>
    <main class="login-main">
      <div class="login-form">
        <h1>{title}</h1>
        <p class="login-hint">{message}</p>
      </div>
    </main>
  </body>
</html>
"""


def _not_found() -> HTMLResponse:
    return HTMLResponse(
        _page("Unknown link", "This link is no longer valid."), status_code=404
    )


def _send_receipt(
    settings: Settings,
    transport: Transport,
    to: str,
    subject: str,
    body: str,
) -> None:
    """Send the plain-text receipt confirming what the link did."""
    message = EmailMessage()
    message["From"] = settings.smtp.from_address
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    transport(
        settings.smtp.host,
        settings.smtp.port,
        settings.smtp.username,
        settings.smtp.password,
        message,
    )


def install_token_routes(app: FastAPI, data_dir: Path, transport: Transport) -> None:
    """Add the public /api/tokens routes (no session cookie required)."""

    @app.get("/api/tokens/confirm/{token}", response_class=HTMLResponse)
    def confirm_token(token: str) -> HTMLResponse:
        """Handle a confirm click: acknowledge a check-in or re-arm."""
        settings = load_settings(data_dir)
        state = load_state(data_dir)
        now = utcnow()
        try:
            if state.is_triggered:
                updated = rearm(state, now, token=token)
                next_checkin = now + timedelta(days=settings.check_in.interval_days)
                title = "Re-armed"
                message = (
                    "The schedule is re-armed. The next check-in goes out "
                    f"on {next_checkin.date().isoformat()}."
                )
                receipt = (
                    "The shuukatsu schedule has been re-armed after a "
                    f"triggered package. Next check-in: {next_checkin.date().isoformat()}."
                )
            else:
                updated = confirm(state, now, token=token)
                next_checkin = now + timedelta(days=settings.check_in.interval_days)
                title = "Confirmed"
                message = (
                    "You are confirmed alive. The next check-in goes out "
                    f"on {next_checkin.date().isoformat()}."
                )
                receipt = (
                    "The shuukatsu check-in has been confirmed. "
                    f"Next check-in: {next_checkin.date().isoformat()}."
                )
        except InvalidToken:
            return _not_found()
        save_state(data_dir, updated)
        _send_receipt(
            settings,
            transport,
            settings.check_in.recipient,
            f"shuukatsu: {title.lower()}",
            receipt,
        )
        return HTMLResponse(_page(title, message))

    @app.get("/api/tokens/pause/{token}", response_class=HTMLResponse)
    def pause_token(token: str) -> HTMLResponse:
        """Handle a pause click: silence check-ins for the pause window."""
        settings = load_settings(data_dir)
        state = load_state(data_dir)
        if state.is_triggered:
            return _not_found()
        try:
            updated = pause(settings, state, utcnow(), token=token)
        except InvalidToken:
            return _not_found()
        save_state(data_dir, updated)
        paused_until = updated.paused_until
        _send_receipt(
            settings,
            transport,
            settings.check_in.recipient,
            "shuukatsu: paused",
            f"Check-ins are paused until {paused_until.date().isoformat() if paused_until else 'unknown'}.",
        )
        message = f"Check-ins are paused until {paused_until.date().isoformat() if paused_until else 'unknown'}."
        return HTMLResponse(_page("Paused", message))
