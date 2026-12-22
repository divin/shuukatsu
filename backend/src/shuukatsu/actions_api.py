"""Authenticated action endpoints: test the SMTP connection, trigger now."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException

from .config import load_settings
from .mailing import Transport, real_transport, send_mail
from .package import package_attachments_by_recipient, send_package
from .state import load_state, save_state, utcnow

#: Subject of the SMTP test email.
TEST_SMTP_SUBJECT = "shuukatsu: SMTP test"


def install_action_routes(
    app: FastAPI, data_dir: Path, transport: Transport = real_transport
) -> None:
    """Add the /api/test-smtp and /api/trigger routes (session required)."""

    @app.post("/api/test-smtp")
    def test_smtp() -> dict[str, str]:
        """Send a test email to the configured check-in recipient."""
        settings = load_settings(data_dir)
        if not settings.is_configured:
            raise HTTPException(
                status_code=400, detail="shuukatsu is not configured yet"
            )
        try:
            send_mail(
                settings,
                to=settings.check_in.recipient,
                subject=TEST_SMTP_SUBJECT,
                text_body=(
                    "This is a test email from your shuukatsu instance. "
                    "If you can read this, the SMTP settings work."
                ),
                html_body=(
                    "<p>This is a test email from your shuukatsu instance. "
                    "If you can read this, the SMTP settings work.</p>"
                ),
                transport=transport,
            )
        except Exception as error:
            raise HTTPException(
                status_code=502, detail=f"SMTP delivery failed: {error}"
            ) from error
        return {"status": "sent"}

    @app.post("/api/trigger")
    def trigger_now() -> dict[str, str]:
        """Send the package immediately and mark the schedule as triggered."""
        settings = load_settings(data_dir)
        if not settings.is_configured:
            raise HTTPException(
                status_code=400, detail="shuukatsu is not configured yet"
            )
        state = load_state(data_dir)
        if state.is_triggered:
            raise HTTPException(
                status_code=409,
                detail="already triggered; use the re-arm link in the package email",
            )
        try:
            updated = send_package(
                settings,
                state,
                utcnow(),
                transport=transport,
                attachments_by_recipient=package_attachments_by_recipient(
                    data_dir, settings
                ),
            )
        except Exception as error:
            raise HTTPException(
                status_code=502, detail=f"package delivery failed: {error}"
            ) from error
        save_state(data_dir, updated)
        return {"status": "triggered"}
