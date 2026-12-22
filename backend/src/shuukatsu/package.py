"""The per-recipient package emails sent when the check-in deadline passes."""

from __future__ import annotations

import secrets
from datetime import datetime
from pathlib import Path

from .attachments import load_attachments
from .config import PackageRecipient, Settings
from .mailing import (
    Attachment,
    Transport,
    real_transport,
    send_mail,
)
from .state import State


def build_package_email(
    settings: Settings, recipient: PackageRecipient, rearm_token: str
) -> tuple[str, str, str]:
    """Build one recipient's email: their subject/body plus a re-arm link."""
    rearm_link = f"{settings.base_url}/api/tokens/confirm/{rearm_token}"
    text_body = (
        f"{recipient.body}\n\n"
        f"If this was a mistake, re-arm shuukatsu (check in again):\n{rearm_link}\n"
    )
    html_body = (
        f"<p>{_escape_html(recipient.body)}</p>\n"
        f'<p>If this was a mistake, <a href="{rearm_link}">re-arm shuukatsu</a> '
        f"(check in again).</p>"
    )
    return recipient.subject, text_body, html_body


def _escape_html(text: str) -> str:
    """Escape the characters that matter in an HTML body."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def package_attachments_by_recipient(
    data_dir: Path, settings: Settings
) -> dict[str, list[Attachment]]:
    """Load every recipient's attachments, keyed by recipient id."""
    return {
        pkg.id: load_attachments(data_dir, pkg.id) for pkg in settings.package.packages
    }


def send_package(
    settings: Settings,
    state: State,
    now: datetime,
    transport: Transport = real_transport,
    *,
    attachments_by_recipient: dict[str, list[Attachment]] | None = None,
) -> State:
    """Send one personal package email per recipient; return triggered state.

    Recipients are emailed in config order, each only with their own
    attachments. One shared re-arm token is embedded in every email.
    If a send fails, the exception propagates and no state is returned
    (callers must not mark the app triggered); recipients already
    emailed keep their copy.
    """
    if not settings.package.packages:
        raise ValueError("no package recipients configured")
    rearm_token = _new_token()
    for recipient in settings.package.packages:
        subject, text_body, html_body = build_package_email(
            settings, recipient, rearm_token
        )
        send_mail(
            settings,
            to=[recipient.email],
            subject=subject,
            text_body=text_body,
            html_body=html_body,
            attachments=(attachments_by_recipient or {}).get(recipient.id, []),
            transport=transport,
        )
    return State(
        last_checkin_sent_at=state.last_checkin_sent_at,
        paused_until=None,
        triggered_at=now,
        confirm_token=rearm_token,
        pause_token=None,
        last_event="package sent",
    )


def _new_token() -> str:
    """Generate a fresh re-arm token."""
    return secrets.token_hex(32)
