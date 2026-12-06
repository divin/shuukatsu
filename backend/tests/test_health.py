"""Tests for the application skeleton."""

from pathlib import Path

from fastapi.testclient import TestClient

from shuukatsu.app import create_app


def test_healthz_returns_ok(tmp_path: Path) -> None:
    """The health endpoint reports the app as up."""
    app = create_app(data_dir=tmp_path, static_dir=tmp_path / "no-such-static")
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
