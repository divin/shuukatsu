"""Tests for the test-SMTP and trigger-now action endpoints."""

from __future__ import annotations

from collections.abc import Callable
from email.message import EmailMessage
from pathlib import Path

from fastapi.testclient import TestClient

from shuukatsu.app import create_app
from shuukatsu.config import Settings, save_settings
from shuukatsu.state import load_state


def make_settings() -> Settings:
    return Settings(
        base_url="http://shuukatsu.example",
        smtp={
            "host": "mail.example",
            "port": 587,
            "from_address": "f@example.com",
        },
        check_in={"recipient": "me@example.com"},
        package={
            "packages": [
                {
                    "id": "a",
                    "email": "a@example.com",
                    "subject": "important stuff",
                    "body": "body",
                }
            ]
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


def failing_transport(
    host: str, port: int, username: str, password: str, message: EmailMessage
) -> None:
    """A transport that always fails, like a dead SMTP server."""
    raise ConnectionRefusedError("smtp refused")


def make_client(tmp_path: Path, transport: Callable[..., None]) -> TestClient:
    """An authenticated client with the given mail transport."""
    static = tmp_path / "static"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<html></html>")
    client = TestClient(
        create_app(
            data_dir=tmp_path / "data",
            static_dir=static,
            transport=transport,
            start_scheduler=False,
        )
    )
    client.post(
        "/login", data={"password": "longpassword123", "confirm": "longpassword123"}
    )
    return client


def test_test_smtp_sends_mail_to_own_address(tmp_path: Path) -> None:
    captured, transport = capturing_transport()
    client = make_client(tmp_path, transport)
    save_settings(tmp_path / "data", make_settings())
    response = client.post("/api/test-smtp")
    assert response.status_code == 200, response.text
    assert len(captured) == 1
    assert captured[0]["To"] == "me@example.com"
    assert "SMTP test" in (captured[0]["Subject"] or "")


def test_test_smtp_unconfigured_is_400(tmp_path: Path) -> None:
    _captured, transport = capturing_transport()
    client = make_client(tmp_path, transport)
    assert client.post("/api/test-smtp").status_code == 400


def test_test_smtp_failure_is_502(tmp_path: Path) -> None:
    client = make_client(tmp_path, failing_transport)
    save_settings(tmp_path / "data", make_settings())
    response = client.post("/api/test-smtp")
    assert response.status_code == 502


def test_trigger_now_sends_package_and_marks_state(tmp_path: Path) -> None:
    captured, transport = capturing_transport()
    client = make_client(tmp_path, transport)
    save_settings(tmp_path / "data", make_settings())
    response = client.post("/api/trigger")
    assert response.status_code == 200, response.text
    assert len(captured) == 1
    assert captured[0]["To"] == "a@example.com"
    state = load_state(tmp_path / "data")
    assert state.triggered_at is not None
    assert state.last_event == "package sent"


def test_trigger_now_smtp_failure_is_502(tmp_path: Path) -> None:
    client = make_client(tmp_path, failing_transport)
    save_settings(tmp_path / "data", make_settings())
    response = client.post("/api/trigger")
    assert response.status_code == 502
    assert load_state(tmp_path / "data").triggered_at is None


def test_trigger_now_when_already_triggered_is_409(tmp_path: Path) -> None:
    _captured, transport = capturing_transport()
    client = make_client(tmp_path, transport)
    save_settings(tmp_path / "data", make_settings())
    client.post("/api/trigger")
    assert client.post("/api/trigger").status_code == 409


def test_trigger_now_unconfigured_is_400(tmp_path: Path) -> None:
    _captured, transport = capturing_transport()
    client = make_client(tmp_path, transport)
    assert client.post("/api/trigger").status_code == 400
