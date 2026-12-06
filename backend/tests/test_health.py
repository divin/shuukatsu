"""Tests for the application skeleton."""

from fastapi.testclient import TestClient

from shuukatsu.app import create_app


def test_healthz_returns_ok() -> None:
    """The health endpoint reports the app as up."""
    client = TestClient(create_app())
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
