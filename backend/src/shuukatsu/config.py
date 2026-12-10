"""Settings model, persisted as config.json in the data directory."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator


class SmtpSettings(BaseModel):
    """Outbound mail server."""

    host: str = ""
    port: int = Field(default=587, ge=1, le=65535)
    username: str = ""
    password: str = ""
    from_address: str = ""


class CheckInSettings(BaseModel):
    """Check-in email cadence and the deadline window."""

    recipient: str = ""
    interval_days: int = Field(default=30, ge=1)
    deadline_window_days: int = Field(default=60, ge=1)
    pause_days: int = Field(default=30, ge=1)


class PackageSettings(BaseModel):
    """The one-shot package email sent when the deadline passes."""

    recipients: list[str] = Field(default_factory=list)
    subject: str = ""
    body: str = ""


class Settings(BaseModel):
    """All user-managed settings, edited through the /settings page."""

    base_url: str = ""
    smtp: SmtpSettings = Field(default_factory=SmtpSettings)
    check_in: CheckInSettings = Field(default_factory=CheckInSettings)
    package: PackageSettings = Field(default_factory=PackageSettings)

    @field_validator("base_url")
    @classmethod
    def base_url_gets_a_scheme(cls, value: str) -> str:
        """Add http:// when the scheme is missing.

        Coercing instead of rejecting keeps stored settings loadable:
        a validator that breaks load would take every page down.
        """
        if value and "://" not in value:
            return f"http://{value}"
        return value

    @property
    def missing_fields(self) -> list[str]:
        """Dotted names of the required fields that are still empty."""
        missing: list[str] = []
        if not self.base_url:
            missing.append("base_url")
        if not self.smtp.host:
            missing.append("smtp.host")
        if not self.smtp.from_address:
            missing.append("smtp.from_address")
        if not self.check_in.recipient:
            missing.append("check_in.recipient")
        if not self.package.recipients:
            missing.append("package.recipients")
        if not self.package.subject:
            missing.append("package.subject")
        return missing

    @property
    def is_configured(self) -> bool:
        """True when the system can send check-ins and the package."""
        return not self.missing_fields


def settings_path(data_dir: Path) -> Path:
    """Path of config.json inside the data directory."""
    return data_dir / "config.json"


def load_settings(data_dir: Path) -> Settings:
    """Load settings from disk, returning defaults when the file is absent."""
    path = settings_path(data_dir)
    if not path.exists():
        return Settings()
    return Settings.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save_settings(data_dir: Path, settings: Settings) -> None:
    """Persist settings atomically (temp file + rename)."""
    atomic_write_json(settings_path(data_dir), settings.model_dump_json(indent=2))


def atomic_write_json(path: Path, payload: str) -> None:
    """Write payload to path atomically so a crash never leaves half a file."""
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, path)
