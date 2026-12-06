"""Tests for the mail transport (stdlib smtplib wrapper)."""

from __future__ import annotations

from email.message import EmailMessage

from shuukatsu.config import Settings
from shuukatsu.mailing import Transport, send_mail


def capturing_transport() -> tuple[list[EmailMessage], Transport]:
    """A transport that records messages instead of sending them."""
    captured: list[EmailMessage] = []

    def transport(
        host: str, port: int, username: str, password: str, message: EmailMessage
    ) -> None:
        captured.append(message)

    return captured, transport


def test_send_mail_sets_headers_and_bodies() -> None:
    captured, transport = capturing_transport()
    settings = Settings(
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com"},
    )
    send_mail(
        settings,
        to="me@example.com",
        subject="hello",
        text_body="plain text body",
        html_body="<p>html body</p>",
        transport=transport,
    )
    (message,) = captured
    assert message["From"] == "f@example.com"
    assert message["To"] == "me@example.com"
    assert message["Subject"] == "hello"
    bodies = {
        part.get_content_type(): part.get_content().strip()
        for part in message.iter_parts()
    }
    assert bodies["text/plain"] == "plain text body"
    assert bodies["text/html"] == "<p>html body</p>"


def test_send_mail_joins_multiple_recipients() -> None:
    captured, transport = capturing_transport()
    settings = Settings(
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"}
    )
    send_mail(
        settings,
        to=["a@example.com", "b@example.com"],
        subject="hello",
        text_body="x",
        html_body="<p>x</p>",
        transport=transport,
    )
    assert captured[0]["To"] == "a@example.com, b@example.com"
