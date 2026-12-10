"""Tests for the mail transport (stdlib smtplib wrapper)."""

from __future__ import annotations

from email.message import EmailMessage
from typing import ClassVar, Self

import pytest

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


class _FakeSMTP:
    """Records how the transport drives an smtplib connection."""

    instances: ClassVar[list[_FakeSMTP]] = []

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.calls: list[str] = []
        _FakeSMTP.instances.append(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def starttls(self) -> None:
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.calls.append(f"login:{username}")

    def send_message(self, message: EmailMessage) -> None:
        self.calls.append("send")


class _FakeSMTPSSL(_FakeSMTP):
    pass


def _drive(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> _FakeSMTP:
    """Run one send through real_transport with faked smtplib classes."""
    from shuukatsu import mailing

    _FakeSMTP.instances.clear()
    monkeypatch.setattr(mailing.smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(mailing.smtplib, "SMTP_SSL", _FakeSMTPSSL)
    message = EmailMessage()
    message["From"] = "f@example.com"
    message["To"] = "me@example.com"
    message["Subject"] = "s"
    message.set_content("b")
    mailing.real_transport(
        settings.smtp.host,
        settings.smtp.port,
        settings.smtp.username,
        settings.smtp.password,
        message,
    )
    return _FakeSMTP.instances[-1]


def test_transport_uses_starttls_on_587(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        smtp={"host": "mail.example", "port": 587, "username": "u", "password": "p"}
    )
    smtp = _drive(settings, monkeypatch)
    assert isinstance(smtp, _FakeSMTP)
    assert smtp.calls == ["starttls", "login:u", "send"]


def test_transport_uses_implicit_tls_on_465(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        smtp={"host": "mail.example", "port": 465, "username": "u", "password": "p"}
    )
    smtp = _drive(settings, monkeypatch)
    assert isinstance(smtp, _FakeSMTPSSL)
    # 465 negotiates TLS in the connection itself; STARTTLS would fail.
    assert smtp.calls == ["login:u", "send"]
