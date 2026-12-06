"""Tests for the password gate on the web UI."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from shuukatsu.app import create_app


@pytest.fixture()
def app_env(tmp_path: Path) -> Iterator[TestClient]:
    """A client against a fresh app with an empty data dir and a stub page."""
    static_dir = tmp_path / "static"
    (static_dir / "status").mkdir(parents=True)
    (static_dir / "status" / "index.html").write_text("<html>status</html>")
    app = create_app(
        data_dir=tmp_path / "data", static_dir=static_dir, start_scheduler=False
    )
    with TestClient(app) as client:
        yield client


def test_healthz_is_public(app_env: TestClient) -> None:
    response = app_env.get("/healthz")
    assert response.status_code == 200


def test_root_redirects_to_login_when_no_session(app_env: TestClient) -> None:
    response = app_env.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/login"


def test_login_page_offers_setup_when_no_password_set(app_env: TestClient) -> None:
    response = app_env.get("/login")
    assert response.status_code == 200
    assert "Set a password" in response.text
    # The submit button uses the Kohaku primary style, not the UA default.
    assert 'class="button button--primary"' in response.text


def test_setup_sets_password_and_issues_session(app_env: TestClient) -> None:
    response = app_env.post(
        "/login",
        data={
            "password": "a long enough password",
            "confirm": "a long enough password",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.cookies.get("shuukatsu_session")
    assert cookie is not None
    assert app_env.get("/status/").status_code == 200


def test_setup_rejects_mismatched_confirm(app_env: TestClient) -> None:
    response = app_env.post(
        "/login",
        data={"password": "a long enough password", "confirm": "different"},
    )
    assert response.status_code == 400
    assert "do not match" in response.text


def test_login_with_wrong_password_fails(app_env: TestClient) -> None:
    app_env.post(
        "/login",
        data={
            "password": "a long enough password",
            "confirm": "a long enough password",
        },
    )
    response = app_env.post(
        "/login", data={"password": "wrong password"}, follow_redirects=False
    )
    assert response.status_code == 401
    assert response.cookies.get("shuukatsu_session") is None


def test_login_with_correct_password_issues_session(app_env: TestClient) -> None:
    app_env.post(
        "/login",
        data={
            "password": "a long enough password",
            "confirm": "a long enough password",
        },
    )
    response = app_env.post(
        "/login", data={"password": "a long enough password"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.cookies.get("shuukatsu_session") is not None


def test_logout_invalidates_session(app_env: TestClient) -> None:
    app_env.post(
        "/login",
        data={
            "password": "a long enough password",
            "confirm": "a long enough password",
        },
    )
    response = app_env.post("/logout", follow_redirects=False)
    assert response.status_code == 303
    assert app_env.get("/", follow_redirects=False).status_code == 307
