"""Tests for package attachment storage, limits, and email inclusion."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shuukatsu.app import create_app
from shuukatsu.attachments import (
    MAX_FILES,
    MAX_TOTAL_BYTES,
    AttachmentLimitExceeded,
    clear_attachments,
    load_attachments,
    store_attachments,
)
from shuukatsu.config import Settings
from shuukatsu.mailing import Attachment
from shuukatsu.package import send_package
from shuukatsu.state import State

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def make_settings() -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com"},
        package={
            "recipients": ["a@example.com"],
            "subject": "important stuff",
            "body": "body",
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


def test_store_and_load_attachments_roundtrip(tmp_path: Path) -> None:
    stored = store_attachments(tmp_path, [("notes.txt", b"hello", "text/plain")])
    assert len(stored) == 1
    loaded = load_attachments(tmp_path)
    assert loaded[0].name == "notes.txt"
    assert loaded[0].content == b"hello"
    assert loaded[0].content_type == "text/plain"


def test_store_attachments_saves_under_data_dir(tmp_path: Path) -> None:
    store_attachments(tmp_path, [("a.txt", b"x", "text/plain")])
    assert (tmp_path / "attachments" / "a.txt").read_bytes() == b"x"


def test_store_attachments_rejects_too_many_files(tmp_path: Path) -> None:
    files = [(f"f{i}.txt", b"x", "text/plain") for i in range(MAX_FILES + 1)]
    with pytest.raises(AttachmentLimitExceeded):
        store_attachments(tmp_path, files)


def test_store_attachments_rejects_total_over_limit(tmp_path: Path) -> None:
    big = b"x" * (MAX_TOTAL_BYTES + 1)
    with pytest.raises(AttachmentLimitExceeded):
        store_attachments(tmp_path, [("big.bin", big, "application/octet-stream")])


def test_store_attachments_sanitizes_path_traversal_names(tmp_path: Path) -> None:
    stored = store_attachments(tmp_path, [("../../evil.txt", b"x", "text/plain")])
    assert stored[0].name == "evil.txt"
    assert not (tmp_path / "evil.txt").exists()


def test_clear_attachments(tmp_path: Path) -> None:
    store_attachments(tmp_path, [("a.txt", b"x", "text/plain")])
    clear_attachments(tmp_path)
    assert load_attachments(tmp_path) == []


def test_load_attachments_on_empty_dir(tmp_path: Path) -> None:
    assert load_attachments(tmp_path) == []


def make_app(tmp_path: Path) -> TestClient:
    """An authenticated client for an app with the attachment routes."""
    static = tmp_path / "static"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<html></html>")
    client = TestClient(
        create_app(data_dir=tmp_path / "data", static_dir=static, start_scheduler=False)
    )
    # First-run setup: sets the password and issues the session cookie.
    client.post(
        "/login", data={"password": "longpassword123", "confirm": "longpassword123"}
    )
    return client


def test_upload_then_list_endpoint(tmp_path: Path) -> None:
    client = make_app(tmp_path)
    response = client.post(
        "/api/attachments",
        files=[("files", ("note.txt", b"hello", "text/plain"))],
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"attachments": ["note.txt"]}
    listed = client.get("/api/attachments")
    assert listed.status_code == 200
    assert listed.json()[0]["name"] == "note.txt"
    assert listed.json()[0]["size"] == 5


def test_delete_endpoint(tmp_path: Path) -> None:
    client = make_app(tmp_path)
    client.post(
        "/api/attachments",
        files=[("files", ("note.txt", b"hello", "text/plain"))],
    )
    deleted = client.delete("/api/attachments/note.txt")
    assert deleted.status_code == 200
    assert client.get("/api/attachments").json() == []


def test_delete_unknown_attachment_is_404(tmp_path: Path) -> None:
    client = make_app(tmp_path)
    assert client.delete("/api/attachments/missing.txt").status_code == 404


def test_upload_over_limit_is_413(tmp_path: Path) -> None:
    client = make_app(tmp_path)
    big = b"x" * (MAX_TOTAL_BYTES + 1)
    response = client.post(
        "/api/attachments",
        files=[("files", ("big.bin", big, "application/octet-stream"))],
    )
    assert response.status_code == 413


def test_send_package_includes_attachments() -> None:
    captured, transport = capturing_transport()
    send_package(
        make_settings(),
        State(),
        NOW,
        transport=transport,
        attachments=[
            Attachment(
                name="letter.pdf", content=b"fake-pdf", content_type="application/pdf"
            )
        ],
    )
    assert len(captured) == 1
    filenames = [
        part.get_filename() for part in captured[0].iter_parts() if part.get_filename()
    ]
    assert "letter.pdf" in filenames
