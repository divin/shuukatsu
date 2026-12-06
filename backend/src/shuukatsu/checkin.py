"""The periodic check-in email and the state transition it performs."""

from __future__ import annotations

import secrets

from .config import Settings
from .mailing import Transport, real_transport, send_mail
from .state import State, utcnow

#: Subject line of the check-in email.
CHECKIN_SUBJECT = "shuukatsu check-in: are you there?"


def create_checkin_tokens() -> tuple[str, str]:
    """Create the one-time confirm and pause tokens for a check-in.

    Returns
    -------
    tuple[str, str]
        ``(confirm_token, pause_token)``, each 256 bits of hex.
    """
    return secrets.token_hex(32), secrets.token_hex(32)


def build_checkin_email(
    settings: Settings, confirm_token: str, pause_token: str
) -> tuple[str, str, str]:
    """Render the check-in email.

    Returns
    -------
    tuple[str, str, str]
        ``(subject, text_body, html_body)`` with working token links.
    """
    confirm_url = f"{settings.base_url}/api/tokens/confirm/{confirm_token}"
    pause_url = f"{settings.base_url}/api/tokens/pause/{pause_token}"
    window = settings.check_in.deadline_window_days
    pause_days = settings.check_in.pause_days

    text_body = (
        "This is the periodic check-in from your shuukatsu dead man's switch.\n"
        "\n"
        f"Confirm you are alive (resets the deadline): {confirm_url}\n"
        f"Pause check-ins for {pause_days} days: {pause_url}\n"
        "\n"
        f"If neither link is clicked within {window} days, the package email "
        "is sent to the configured recipients."
    )

    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#f4f1ec;font-family:Georgia,'Times New Roman',serif;">
    <div style="max-width:520px;margin:0 auto;background:#fffdf9;border:1px solid #ddd6cc;border-radius:8px;padding:32px;">
      <h1 style="font-size:20px;margin:0 0 16px;color:#1f1d1a;">shuukatsu check-in</h1>
      <p style="font-size:15px;line-height:1.6;color:#1f1d1a;margin:0 0 24px;">
        This is the periodic check-in from your dead man&rsquo;s switch.
        Click one of the buttons below:
      </p>
      <p style="margin:0 0 24px;">
        <a href="{confirm_url}"
           style="display:inline-block;padding:10px 18px;border-radius:6px;background:#2f6f5e;color:#fff;text-decoration:none;font-size:15px;">
          I&rsquo;m alive &mdash; confirm
        </a>
        <a href="{pause_url}"
           style="display:inline-block;padding:10px 18px;border-radius:6px;border:1px solid #b9b0a2;color:#1f1d1a;text-decoration:none;font-size:15px;">
          Pause for {pause_days} days
        </a>
      </p>
      <p style="font-size:13px;line-height:1.5;color:#7a736a;margin:0;">
        If neither link is clicked within {window} days, the package email is
        sent to the configured recipients.
      </p>
    </div>
  </body>
</html>
"""
    return CHECKIN_SUBJECT, text_body, html_body


def send_checkin(
    settings: Settings, state: State, transport: Transport = real_transport
) -> State:
    """Send the check-in email and return the updated state.

    The new state carries the fresh one-time tokens and the send timestamp;
    any active pause is cleared.
    """
    confirm_token, pause_token = create_checkin_tokens()
    subject, text_body, html_body = build_checkin_email(
        settings, confirm_token, pause_token
    )
    send_mail(
        settings,
        to=settings.check_in.recipient,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        transport=transport,
    )
    return State(
        last_checkin_sent_at=utcnow(),
        confirm_token=confirm_token,
        pause_token=pause_token,
        paused_until=None,
        triggered_at=state.triggered_at,
        last_event="check-in sent",
    )
