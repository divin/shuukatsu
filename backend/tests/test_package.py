"""Tests for the one-shot package email sent when the deadline passes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from shuukatsu.config import Settings
from shuukatsu.package import build_package_email, send_package
from shuukatsu.scheduler import run_cycle
from shuukatsu.state import State

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def make_settings() -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com", "interval_days": 30},
        package={
            "recipients": ["a@example.com", "b@example.com"],
            "subject": "important stuff",
            "body": "Here is what I asked to be sent.",
        },
    )


def capturing_transport() -> tuple[list[EmailMessage], Callable[..., None]]:
    """A transport that records messages instead of sending them."""
    captured: list[EmailMessage] = []

    def transport(
        host: str, port: int, username: str, password: str, message: EmailMessage
    ) -> None:
        captured.append(message)

    return captured, transport


def text_of(message: EmailMessage) -> str:
    """The plain-text part of a captured message."""
    for part in message.iter_parts():
        if part.get_content_type() == "text/plain":
            return part.get_content()
    return message.get_content()


def test_build_package_email_uses_configured_subject_and_body() -> None:
    settings = make_settings()
    subject, text_body, html_body = build_package_email(settings, "r" * 64)
    assert subject == "important stuff"
    assert "Here is what I asked to be sent." in text_body
    assert "Here is what I asked to be sent." in html_body


def test_build_package_email_contains_rearm_link() -> None:
    settings = make_settings()
    _, text_body, html_body = build_package_email(settings, "r" * 64)
    link = "http://shuukatsu.example/api/tokens/confirm/" + "r" * 64
    assert link in text_body
    assert link in html_body


def test_send_package_sends_to_all_recipients() -> None:
    captured, transport = capturing_transport()
    send_package(make_settings(), State(), NOW, transport=transport)
    assert len(captured) == 1
    assert captured[0]["To"] == "a@example.com, b@example.com"


def test_send_package_returns_triggered_state() -> None:
    _captured, transport = capturing_transport()
    updated = send_package(make_settings(), State(), NOW, transport=transport)
    assert updated.triggered_at == NOW
    assert updated.confirm_token is not None
    assert updated.pause_token is None
    assert updated.last_event == "package sent"


def test_send_package_does_not_mutate_input_state() -> None:
    state = State(last_checkin_sent_at=NOW - timedelta(days=61))
    _, transport = capturing_transport()
    send_package(make_settings(), state, NOW, transport=transport)
    assert state.triggered_at is None
    assert state.last_event is None


def test_run_cycle_sends_package_when_deadline_passed() -> None:
    captured, transport = capturing_transport()
    state = State(last_checkin_sent_at=NOW - timedelta(days=61))
    updated = run_cycle(
        make_settings(), state, NOW, transport=transport, trigger=send_package
    )
    assert len(captured) == 1
    assert updated.triggered_at == NOW
    assert "important stuff" in (captured[0]["Subject"] or "")
