"""Tests for the settings model (config.json)."""

from __future__ import annotations

from pathlib import Path

from shuukatsu.config import Settings, load_settings, save_settings


def test_default_settings_are_unconfigured() -> None:
    settings = Settings()
    assert settings.is_configured is False
    assert settings.check_in.interval_days == 30
    assert settings.check_in.deadline_window_days == 60
    assert settings.check_in.pause_days == 30


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    settings = load_settings(tmp_path)
    assert settings == Settings()


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    settings = Settings(
        base_url="http://shuukatsu.example",
        smtp={
            "host": "mail.example",
            "port": 587,
            "username": "user",
            "password": "secret",
            "from_address": "shuukatsu@example.com",
        },
        check_in={
            "recipient": "me@example.com",
            "interval_days": 21,
        },
        package={
            "recipients": ["a@example.com", "b@example.com"],
            "subject": "shuukatsu package",
            "body": "the contents",
        },
    )
    save_settings(tmp_path, settings)
    loaded = load_settings(tmp_path)
    assert loaded == settings
    assert loaded.is_configured is True


def test_save_leaves_no_temp_file(tmp_path: Path) -> None:
    save_settings(tmp_path, Settings(base_url="http://example.com"))
    files = [path.name for path in tmp_path.iterdir()]
    assert files == ["config.json"]  # no leftover .tmp file


def test_is_configured_requires_all_email_fields() -> None:
    complete = Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "port": 587, "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com"},
        package={
            "recipients": ["a@example.com"],
            "subject": "s",
            "body": "b",
        },
    )
    assert complete.is_configured is True
    assert complete.missing_fields == []


def test_missing_fields_lists_what_is_absent() -> None:
    assert Settings().missing_fields == [
        "base_url",
        "smtp.host",
        "smtp.from_address",
        "check_in.recipient",
        "package.recipients",
        "package.subject",
    ]
    partial = Settings(
        base_url="http://shuukatsu.example", smtp={"host": "mail.example"}
    )
    assert partial.missing_fields == [
        "smtp.from_address",
        "check_in.recipient",
        "package.recipients",
        "package.subject",
    ]


def test_base_url_gets_a_scheme() -> None:
    """A schemeless base URL is coerced, not rejected, so old files load."""
    assert Settings(base_url="localhost:8000").base_url == "http://localhost:8000"
    assert (
        Settings(base_url="https://shuukatsu.example").base_url
        == "https://shuukatsu.example"
    )
    assert Settings(base_url="").base_url == ""  # empty is allowed (unconfigured)


def test_load_coerces_a_schemeless_stored_base_url(tmp_path: Path) -> None:
    """Settings saved before the scheme rule must still load."""
    import json

    (tmp_path / "config.json").write_text(
        json.dumps({"base_url": "localhost:8000"}), encoding="utf-8"
    )
    assert load_settings(tmp_path).base_url == "http://localhost:8000"
