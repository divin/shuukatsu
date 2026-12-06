"""End-to-end test: real SMTP delivery through a local aiosmtpd server.

Everything else in the suite uses a capturing transport; this one opens a
genuine socket connection so a broken smtplib path (headers, TLS
negotiation, login) is caught before it matters.
"""

from __future__ import annotations

import asyncio
import base64
import socket
from datetime import timedelta

import pytest
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import Envelope

from shuukatsu.checkin import send_checkin
from shuukatsu.config import Settings
from shuukatsu.mailing import Attachment, real_transport
from shuukatsu.package import send_package
from shuukatsu.state import State, utcnow


class Collector:
    """An aiosmtpd handler that records every delivered envelope."""

    def __init__(self) -> None:
        self.envelopes: list[Envelope] = []

    async def handle_DATA(
        self, server: object, session: object, envelope: Envelope
    ) -> str:
        self.envelopes.append(envelope)
        return "250 Message accepted for delivery"


def free_port() -> int:
    """Ask the OS for a free localhost port (the Controller cannot use 0)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture()
def smtp_server():
    """A real SMTP server on an ephemeral port, stopped after the test."""
    collector = Collector()
    port = free_port()
    controller = Controller(collector, hostname="127.0.0.1", port=port)
    controller.start()
    server = controller.server
    assert isinstance(server, asyncio.Server)
    assert server.sockets
    yield collector, server.sockets[0].getsockname()[1]
    controller.stop()


def content_bytes(envelope: Envelope) -> bytes:
    """The raw bytes of a delivered envelope, however aiosmtpd stored them."""
    content = envelope.content
    assert content is not None
    if isinstance(content, str):
        return content.encode("utf-8", errors="replace")
    return content


def make_settings(port: int) -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={
            "host": "127.0.0.1",
            "port": port,
            "from_address": "f@example.com",
        },
        check_in={"recipient": "me@example.com"},
        package={
            "recipients": ["a@example.com"],
            "subject": "important stuff",
            "body": "body",
        },
    )


def test_checkin_delivered_over_real_smtp(smtp_server: tuple[Collector, int]) -> None:
    collector, port = smtp_server
    settings = make_settings(port)
    updated = send_checkin(settings, State(), transport=real_transport)
    assert updated.last_checkin_sent_at is not None
    assert len(collector.envelopes) == 1
    envelope = collector.envelopes[0]
    assert envelope.mail_from == "f@example.com"
    assert envelope.rcpt_tos == ["me@example.com"]
    content = content_bytes(envelope)
    assert b"check-in" in content
    assert b"http://shuukatsu.example/api/tokens/confirm/" in content
    assert b"http://shuukatsu.example/api/tokens/pause/" in content


def test_package_delivered_over_real_smtp_with_attachment(
    smtp_server: tuple[Collector, int],
) -> None:
    collector, port = smtp_server
    settings = make_settings(port)
    overdue = State(last_checkin_sent_at=utcnow() - timedelta(days=90))
    updated = send_package(
        settings,
        overdue,
        utcnow(),
        transport=real_transport,
        attachments=[Attachment("note.txt", b"hello from the vault", "text/plain")],
    )
    assert updated.triggered_at is not None
    assert len(collector.envelopes) == 1
    envelope = collector.envelopes[0]
    assert envelope.rcpt_tos == ["a@example.com"]
    content = content_bytes(envelope)
    assert b"important stuff" in content
    # Attachments ride in the MIME payload base64-encoded.
    assert base64.b64encode(b"hello from the vault") in content
    assert b"note.txt" in content
