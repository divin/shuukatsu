"""Outbound mail via stdlib smtplib, with an injectable transport for tests."""

from __future__ import annotations

import smtplib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from email.message import EmailMessage

from .config import Settings

#: A transport connects to the SMTP server and delivers the message.
Transport = Callable[[str, int, str, str, EmailMessage], None]


@dataclass(frozen=True)
class Attachment:
    """A file to attach to an outgoing email."""

    name: str
    content: bytes
    content_type: str


def real_transport(
    host: str, port: int, username: str, password: str, message: EmailMessage
) -> None:
    """Deliver a message over SMTP with the TLS style the port implies.

    Port 465 is implicit TLS (the connection is encrypted before any
    SMTP conversation); port 587 is plaintext upgraded with STARTTLS.
    """
    connector = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with connector(host, port, timeout=30) as smtp:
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
    attachments: Sequence[Attachment] | None = None,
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
    attachments:
        Optional files to attach.
    """
    message = EmailMessage()
    message["From"] = settings.smtp.from_address
    message["To"] = to if isinstance(to, str) else ", ".join(to)
    message["Subject"] = subject
    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")
    for attachment in attachments or []:
        maintype, _, subtype = attachment.content_type.partition("/")
        message.add_attachment(
            attachment.content,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=attachment.name,
        )
    transport(
        settings.smtp.host,
        settings.smtp.port,
        settings.smtp.username,
        settings.smtp.password,
        message,
    )
