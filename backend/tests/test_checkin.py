"""Tests for the check-in email and state transition."""

from __future__ import annotations

from datetime import UTC, datetime
from email.message import EmailMessage

from shuukatsu.checkin import build_checkin_email, create_checkin_tokens, send_checkin
from shuukatsu.config import Settings
from shuukatsu.mailing import Transport
from shuukatsu.state import State


def capturing_transport() -> tuple[list[EmailMessage], Transport]:
    """A transport that records messages instead of sending them."""
    captured: list[EmailMessage] = []

    def transport(
        host: str, port: int, username: str, password: str, message: EmailMessage
    ) -> None:
        captured.append(message)

    return captured, transport


def make_settings() -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={
            "recipient": "me@example.com",
            "pause_days": 30,
            "deadline_window_days": 60,
        },
    )


def test_create_checkin_tokens_are_unique_hex() -> None:
    first_confirm, first_pause = create_checkin_tokens()
    second_confirm, second_pause = create_checkin_tokens()
    for token in (first_confirm, first_pause, second_confirm, second_pause):
        assert len(token) == 64
        int(token, 16)  # raises if not hex
    assert first_confirm != second_confirm
    assert first_pause != second_pause
    assert first_confirm != first_pause


def test_build_checkin_email_contains_token_links() -> None:
    subject, text, html = build_checkin_email(make_settings(), "c" * 64, "p" * 64)
    assert "check-in" in subject.lower()
    confirm_url = "http://shuukatsu.example/api/tokens/confirm/" + "c" * 64
    pause_url = "http://shuukatsu.example/api/tokens/pause/" + "p" * 64
    for payload in (text, html):
        assert confirm_url in payload
        assert pause_url in payload
        assert "60" in payload  # deadline window
        assert "30" in payload  # pause days


def test_send_checkin_updates_state_and_sends_mail() -> None:
    captured, transport = capturing_transport()
    settings = make_settings()
    state = State()
    updated = send_checkin(settings, state, transport=transport)

    assert updated.last_checkin_sent_at is not None
    assert updated.confirm_token is not None and len(updated.confirm_token) == 64
    assert updated.pause_token is not None and len(updated.pause_token) == 64
    assert updated.last_event == "check-in sent"
    (message,) = captured
    assert message["To"] == "me@example.com"
    text_body = next(
        part.get_content()
        for part in message.iter_parts()
        if part.get_content_type() == "text/plain"
    )
    assert updated.confirm_token in text_body


def test_send_checkin_clears_any_pause() -> None:
    _, transport = capturing_transport()
    state = State(paused_until=datetime(2027, 5, 1, tzinfo=UTC))
    updated = send_checkin(make_settings(), state, transport=transport)
    assert updated.paused_until is None
