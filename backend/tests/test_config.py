"""Tests for the settings model (config.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from shuukatsu.config import Settings, load_settings, save_settings


def complete_settings() -> Settings:
    return Settings(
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
            "packages": [
                {
                    "id": "sina",
                    "name": "Sina",
                    "email": "sina@example.com",
                    "subject": "shuukatsu package",
                    "body": "the contents",
                }
            ]
        },
    )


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
    settings = complete_settings()
    save_settings(tmp_path, settings)
    loaded = load_settings(tmp_path)
    assert loaded == settings
    assert loaded.is_configured is True


def test_save_leaves_no_temp_file(tmp_path: Path) -> None:
    save_settings(tmp_path, Settings(base_url="http://example.com"))
    files = [path.name for path in tmp_path.iterdir()]
    assert files == ["config.json"]  # no leftover .tmp file


def test_is_configured_requires_all_email_fields() -> None:
    complete = complete_settings()
    assert complete.is_configured is True
    assert complete.missing_fields == []


def test_missing_fields_lists_what_is_absent() -> None:
    assert Settings().missing_fields == [
        "base_url",
        "smtp.host",
        "smtp.from_address",
        "check_in.recipient",
        "package.packages",
    ]
    partial = Settings(
        base_url="http://shuukatsu.example", smtp={"host": "mail.example"}
    )
    assert partial.missing_fields == [
        "smtp.from_address",
        "check_in.recipient",
        "package.packages",
    ]


def test_missing_fields_reports_per_package_fields() -> None:
    settings = Settings(
        base_url="http://shuukatsu.example",
        smtp={"host": "mail.example", "from_address": "f@example.com"},
        check_in={"recipient": "me@example.com"},
        package={"packages": [{"id": "a", "email": "", "subject": ""}]},
    )
    assert settings.missing_fields == [
        "package.packages[0].email",
        "package.packages[0].subject",
    ]
    # body is optional, as in v1
    settings.package.packages[0].email = "a@example.com"
    settings.package.packages[0].subject = "s"
    assert settings.missing_fields == []


def test_duplicate_emails_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            package={
                "packages": [
                    {"id": "a", "email": "a@example.com", "subject": "s"},
                    {"id": "b", "email": "A@EXAMPLE.COM", "subject": "s"},
                ]
            }
        )


def test_duplicate_ids_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            package={
                "packages": [
                    {"id": "a", "email": "a@example.com", "subject": "s"},
                    {"id": "a", "email": "b@example.com", "subject": "s"},
                ]
            }
        )


def test_invalid_package_id_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            package={
                "packages": [
                    {"id": "../../evil", "email": "a@example.com", "subject": "s"}
                ]
            }
        )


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
    (tmp_path / "config.json").write_text(
        json.dumps({"base_url": "localhost:8000"}), encoding="utf-8"
    )
    assert load_settings(tmp_path).base_url == "http://localhost:8000"


def test_load_migrates_legacy_package(tmp_path: Path) -> None:
    """All legacy recipients become individual packages."""
    (tmp_path / "config.json").write_text(
        json.dumps(
            {
                "base_url": "http://shuukatsu.example",
                "smtp": {"host": "mail.example", "from_address": "f@example.com"},
                "check_in": {"recipient": "me@example.com"},
                "package": {
                    "recipients": ["a@example.com", "b@example.com", "A@EXAMPLE.COM"],
                    "subject": "shared subject",
                    "body": "shared body",
                },
            }
        ),
        encoding="utf-8",
    )
    loaded = load_settings(tmp_path)
    assert [pkg.email for pkg in loaded.package.packages] == [
        "a@example.com",
        "b@example.com",
    ]
    assert all(pkg.subject == "shared subject" for pkg in loaded.package.packages)
    assert all(pkg.body == "shared body" for pkg in loaded.package.packages)
    assert loaded.package.packages[0].id == "legacy-a"
    assert loaded.package.packages[1].id == "legacy-b"
    assert loaded.is_configured is True


def test_load_migrates_legacy_attachments_to_first_recipient(
    tmp_path: Path,
) -> None:
    (tmp_path / "config.json").write_text(
        json.dumps(
            {
                "package": {
                    "recipients": ["a@example.com", "b@example.com"],
                    "subject": "s",
                }
            }
        ),
        encoding="utf-8",
    )
    legacy_dir = tmp_path / "attachments"
    legacy_dir.mkdir()
    (legacy_dir / "old.pdf").write_bytes(b"pdf")
    load_settings(tmp_path)
    assert (tmp_path / "attachments" / "legacy-a" / "old.pdf").read_bytes() == b"pdf"
    assert not (legacy_dir / "old.pdf").exists()
    # second load is a no-op (files already moved)
    load_settings(tmp_path)
    assert (tmp_path / "attachments" / "legacy-a" / "old.pdf").exists()


def test_save_prunes_attachments_of_removed_recipients(tmp_path: Path) -> None:
    settings = complete_settings()
    save_settings(tmp_path, settings)
    keep = tmp_path / "attachments" / "sina"
    gone = tmp_path / "attachments" / "removed"
    keep.mkdir(parents=True)
    gone.mkdir(parents=True)
    (keep / "a.txt").write_bytes(b"a")
    (gone / "b.txt").write_bytes(b"b")
    save_settings(tmp_path, settings)
    assert keep.exists()
    assert not gone.exists()
