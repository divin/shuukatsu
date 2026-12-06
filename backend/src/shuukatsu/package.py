"""The one-shot package email sent when the deadline passes."""

from __future__ import annotations

import secrets
from collections.abc import Sequence
from datetime import datetime

from .config import Settings
from .mailing import Attachment, Transport, real_transport, send_mail
from .state import State


def build_package_email(settings: Settings, rearm_token: str) -> tuple[str, str, str]:
    """Render the package email from the user's configured content.

    The user's subject and body are sent as-is; a re-arm link is appended
    so a false alarm can be cancelled without logging into the UI.

    Returns
    -------
    tuple[str, str, str]
        ``(subject, text_body, html_body)``.
    """
    rearm_url = f"{settings.base_url}/api/tokens/confirm/{rearm_token}"
    subject = settings.package.subject
    body = settings.package.body

    text_body = (
        f"{body}\n"
        "\n"
        "— sent automatically by shuukatsu, the dead man's switch\n"
        f"If this was a false alarm, re-arm the schedule: {rearm_url}\n"
    )

    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#f4f1ec;font-family:Georgia,'Times New Roman',serif;">
    <div style="max-width:520px;margin:0 auto;background:#fffdf9;border:1px solid #ddd6cc;border-radius:8px;padding:32px;">
      <p style="font-size:15px;line-height:1.6;color:#1f1d1a;white-space:pre-wrap;">{body}</p>
      <p style="font-size:13px;line-height:1.5;color:#7a736a;margin:24px 0 0;">
        &mdash; sent automatically by shuukatsu, the dead man&rsquo;s switch
      </p>
      <p style="margin:16px 0 0;">
        <a href="{rearm_url}"
           style="display:inline-block;padding:10px 18px;border-radius:6px;border:1px solid #b9b0a2;color:#1f1d1a;text-decoration:none;font-size:15px;">
          False alarm &mdash; re-arm the schedule
        </a>
      </p>
    </div>
  </body>
</html>
"""
    return subject, text_body, html_body


def send_package(
    settings: Settings,
    state: State,
    now: datetime,
    transport: Transport = real_transport,
    attachments: Sequence[Attachment] | None = None,
) -> State:
    """Send the package to all recipients and return the triggered state.

    The returned state is triggered, carries a fresh one-time re-arm token
    as its confirm token, and clears the pause. Pure: the input state is
    not modified.
    """
    rearm_token = secrets.token_hex(32)
    subject, text_body, html_body = build_package_email(settings, rearm_token)
    send_mail(
        settings,
        to=settings.package.recipients,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        transport=transport,
        attachments=attachments,
    )
    return State(
        last_checkin_sent_at=state.last_checkin_sent_at,
        confirm_token=rearm_token,
        pause_token=None,
        paused_until=None,
        triggered_at=now,
        last_event="package sent",
    )
