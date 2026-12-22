"""Tests for the /api/status and /api/settings routes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from fastapi.testclient import TestClient

from shuukatsu.app import create_app
from shuukatsu.config import Settings, save_settings
from shuukatsu.state import State, save_state, utcnow

NOW = datetime(2026, 12, 6, tzinfo=UTC)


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


def capturing_transport() -> Callable[..., None]:
    """A transport that records messages instead of sending them."""

    def transport(
        host: str, port: int, username: str, password: str, message: EmailMessage
    ) -> None:
        pass

    return transport


def make_client(tmp_path: Path) -> TestClient:
    """An authenticated client with a stub static page."""
    static = tmp_path / "static"
    static.mkdir(parents=True, exist_ok=True)
    (static / "index.html").write_text("<html></html>")
    client = TestClient(
        create_app(
            data_dir=tmp_path / "data",
            static_dir=static,
            transport=capturing_transport(),
            start_scheduler=False,
        )
    )
    client.post(
        "/login", data={"password": "longpassword123", "confirm": "longpassword123"}
    )
    return client


def test_status_reports_pending_with_dates(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    save_settings(tmp_path / "data", make_settings())
    save_state(tmp_path / "data", State(last_checkin_sent_at=NOW - timedelta(days=5)))
    data = client.get("/api/status").json()
    assert data["state"] == "pending"
    assert data["configured"] is True
    assert data["last_event"] is None
    # last check-in 2026-12-01: next is +30 days, deadline +60 days
    assert "2026-12-31" in data["next_checkin"]
    assert "2027-01-30" in data["deadline"]


def test_status_reports_triggered(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    save_settings(tmp_path / "data", make_settings())
    save_state(tmp_path / "data", State(triggered_at=NOW))
    data = client.get("/api/status").json()
    assert data["state"] == "triggered"
    assert data["next_checkin"] is None
    assert data["triggered_at"] is not None


def test_status_reports_paused_until(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    save_settings(tmp_path / "data", make_settings())
    paused_until = utcnow() + timedelta(days=10)
    save_state(
        tmp_path / "data",
        State(
            last_checkin_sent_at=NOW - timedelta(days=5),
            paused_until=paused_until,
        ),
    )
    data = client.get("/api/status").json()
    assert data["state"] == "paused"
    assert paused_until.date().isoformat() in data["paused_until"]


def test_status_fresh_state_has_no_dates(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    save_settings(tmp_path / "data", make_settings())
    data = client.get("/api/status").json()
    assert data["state"] == "pending"
    assert data["next_checkin"] is None
    assert data["deadline"] is None


def test_get_settings_returns_config(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    save_settings(tmp_path / "data", make_settings())
    data = client.get("/api/settings").json()
    assert data["base_url"] == "http://shuukatsu.example"
    assert data["smtp"]["host"] == "mail.example"
    assert data["check_in"]["recipient"] == "me@example.com"


def test_post_settings_saves_config(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.post(
        "/api/settings",
        json={
            "base_url": "http://new.example",
            "smtp": {
                "host": "mail.example",
                "port": 587,
                "from_address": "f@example.com",
            },
            "check_in": {"recipient": "other@example.com"},
            "package": {
                "packages": [
                    {
                        "id": "a",
                        "email": "a@example.com",
                        "subject": "s",
                        "body": "b",
                    }
                ]
            },
        },
    )
    assert response.status_code == 200, response.text
    assert (
        client.get("/api/settings").json()["check_in"]["recipient"]
        == "other@example.com"
    )


def test_post_settings_with_no_packages_saves_but_stays_unconfigured(
    tmp_path: Path,
) -> None:
    client = make_client(tmp_path)
    response = client.post(
        "/api/settings",
        json={
            "base_url": "http://new.example",
            "smtp": {
                "host": "mail.example",
                "port": 587,
                "from_address": "f@example.com",
            },
            "check_in": {"recipient": "me@example.com"},
            "package": {"packages": []},
        },
    )
    assert response.status_code == 200, response.text
    assert client.get("/api/settings").json()["package"]["packages"] == []
    assert client.get("/api/status").json()["configured"] is False


def test_post_settings_missing_fields_is_422(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    response = client.post("/api/settings", json={"base_url": "http://x.example"})
    assert response.status_code == 422
