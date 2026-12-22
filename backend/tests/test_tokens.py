"""Tests for the public token endpoints (confirm / pause)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shuukatsu.app import create_app
from shuukatsu.checkin import send_checkin
from shuukatsu.config import Settings, load_settings, save_settings
from shuukatsu.state import State, load_state, save_state


class AppEnv:
    """A test client plus access to the data dir and captured mail."""

    def __init__(
        self, client: TestClient, data_dir: Path, captured: list[object]
    ) -> None:
        self.client = client
        self.data_dir = data_dir
        self.captured = captured

    def send_a_checkin(self) -> State:
        """Send a check-in through the real code path with the fake transport."""
        settings = load_settings(self.data_dir)
        state = load_state(self.data_dir)

        def transport(
            host: str, port: int, username: str, password: str, message: object
        ) -> None:
            self.captured.append(message)

        updated = send_checkin(settings, state, transport=transport)
        save_state(self.data_dir, updated)
        return updated


@pytest.fixture()
def app_env(tmp_path: Path) -> Iterator[AppEnv]:
    """A client with a configured app, a stub page, and a capturing transport."""
    captured: list[object] = []

    def transport(
        host: str, port: int, username: str, password: str, message: object
    ) -> None:
        captured.append(message)

    static_dir = tmp_path / "static"
    (static_dir / "status").mkdir(parents=True)
    (static_dir / "status" / "index.html").write_text("<html>status</html>")
    settings = Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com"},
        package={
            "packages": [
                {"id": "a", "email": "a@example.com", "subject": "s", "body": "b"}
            ]
        },
    )
    save_settings(tmp_path, settings)
    app = create_app(
        data_dir=tmp_path,
        static_dir=static_dir,
        transport=transport,
        start_scheduler=False,
    )
    with TestClient(app) as client:
        yield AppEnv(client, tmp_path, captured)


def test_confirm_endpoint_acknowledges_and_invalidates(app_env: AppEnv) -> None:
    state = app_env.send_a_checkin()
    response = app_env.client.get(f"/api/tokens/confirm/{state.confirm_token}")
    assert response.status_code == 200
    assert "confirmed" in response.text.lower()
    # the token is single-use
    assert (
        app_env.client.get(f"/api/tokens/confirm/{state.confirm_token}").status_code
        == 404
    )
    # state on disk reflects the confirmation
    assert load_state(app_env.data_dir).confirm_token is None
    assert load_state(app_env.data_dir).last_event == "check-in confirmed"


def test_confirm_sends_a_receipt_email(app_env: AppEnv) -> None:
    app_env.send_a_checkin()
    app_env.client.get(
        f"/api/tokens/confirm/{load_state(app_env.data_dir).confirm_token}"
    )
    # one check-in mail + one receipt mail
    assert len(app_env.captured) == 2


def test_pause_endpoint_pauses_and_invalidates(app_env: AppEnv) -> None:
    state = app_env.send_a_checkin()
    response = app_env.client.get(f"/api/tokens/pause/{state.pause_token}")
    assert response.status_code == 200
    assert "paused" in response.text.lower()
    assert (
        app_env.client.get(f"/api/tokens/pause/{state.pause_token}").status_code == 404
    )
    on_disk = load_state(app_env.data_dir)
    assert on_disk.paused_until is not None
    assert on_disk.pause_token is None


def test_unknown_token_is_404(app_env: AppEnv) -> None:
    assert app_env.client.get("/api/tokens/confirm/" + "x" * 64).status_code == 404
    assert app_env.client.get("/api/tokens/pause/" + "x" * 64).status_code == 404


def test_token_endpoints_are_public(app_env: AppEnv) -> None:
    """No session cookie is needed for token links (no redirect to /login)."""
    response = app_env.client.get("/api/tokens/confirm/" + "x" * 64)
    assert response.status_code == 404


def test_rearm_link_clears_triggered_state(app_env: AppEnv) -> None:
    from datetime import UTC, datetime

    state = State(
        triggered_at=datetime(2026, 12, 1, tzinfo=UTC), confirm_token="r" * 64
    )
    save_state(app_env.data_dir, state)
    response = app_env.client.get("/api/tokens/confirm/" + "r" * 64)
    assert response.status_code == 200
    on_disk = load_state(app_env.data_dir)
    assert on_disk.triggered_at is None
    assert on_disk.last_event == "re-armed"
