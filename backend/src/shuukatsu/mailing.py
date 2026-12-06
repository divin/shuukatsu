"""Outbound mail via stdlib smtplib, with an injectable transport for tests."""

from __future__ import annotations

import smtplib
from collections.abc import Callable
from email.message import EmailMessage

from .config import Settings

#: A transport connects to the SMTP server and delivers the message.
Transport = Callable[[str, int, str, str, EmailMessage], None]


def real_transport(
    host: str, port: int, username: str, password: str, message: EmailMessage
) -> None:
    """Deliver a message over SMTP, using STARTTLS and login when configured."""
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        if port == 587:
            smtp.starttls()
        if username:
            smtp.login(username, password)
        smtp.send_message(message)


def send_mail(
    settings: Settings,
    to: str | list[str],
    subject: str,
    text_body: str,
    html_body: str,
    transport: Transport = real_transport,
) -> None:
    """Build and deliver a multipart/alternative email.

    Parameters
    ----------
    settings:
        Provides the SMTP server and the From address.
    to:
        One recipient address, or a list of them.
    subject:
        Email subject line.
    text_body:
        Plain-text version of the message.
    html_body:
        HTML version of the message.
    transport:
        Delivery hook; defaults to a real SMTP connection.
    """
    message = EmailMessage()
    message["From"] = settings.smtp.from_address
    message["To"] = to if isinstance(to, str) else ", ".join(to)
    message["Subject"] = subject
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    transport(
        settings.smtp.host,
        settings.smtp.port,
        settings.smtp.username,
        settings.smtp.password,
        message,
    )
