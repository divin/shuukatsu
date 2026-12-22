"""Settings model and persistence (config.json in the data directory)."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)

_RECIPIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class SmtpSettings(BaseModel):
    """SMTP connection settings."""

    host: str = ""
    port: int = 587
    username: str = ""
    password: str = ""
    from_address: str = ""


class CheckInSettings(BaseModel):
    """Check-in email settings and deadline policy."""

    recipient: str = ""
    interval_days: int = 30
    deadline_window_days: int = 60
    pause_days: int = 30


class PackageRecipient(BaseModel):
    """One person's personal package: own subject, body, and attachments."""

    id: str
    name: str = ""
    email: str = ""
    subject: str = ""
    body: str = ""

    @field_validator("id")
    @classmethod
    def validate_id(cls, value: str) -> str:
        """Reject ids that are unsafe as filesystem path components."""
        if not _RECIPIENT_ID_PATTERN.match(value):
            raise ValueError("package recipient id must match [A-Za-z0-9_-]+")
        return value


class PackageSettings(BaseModel):
    """The package configuration: one personal package per recipient."""

    packages: list[PackageRecipient] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_recipients(self) -> PackageSettings:
        """Reject duplicate package ids and case-insensitive duplicate emails."""
        ids = [pkg.id for pkg in self.packages]
        if len(set(ids)) != len(ids):
            raise ValueError("package recipient ids must be unique")
        emails = [pkg.email.lower() for pkg in self.packages if pkg.email]
        if len(set(emails)) != len(emails):
            raise ValueError("package recipient emails must be unique")
        return self


class Settings(BaseModel):
    """All application settings."""

    base_url: str = ""
    smtp: SmtpSettings = Field(default_factory=SmtpSettings)
    check_in: CheckInSettings = Field(default_factory=CheckInSettings)
    package: PackageSettings = Field(default_factory=PackageSettings)

    @field_validator("base_url")
    @classmethod
    def coerce_base_url_scheme(cls, value: str) -> str:
        """Add http:// when the user typed a bare host:port (old files load)."""
        if value and "://" not in value:
            return f"http://{value}"
        return value

    @property
    def missing_fields(self) -> list[str]:
        """Dotted names of settings still needed before the app can run."""
        missing: list[str] = []
        if not self.base_url:
            missing.append("base_url")
        if not self.smtp.host:
            missing.append("smtp.host")
        if not self.smtp.from_address:
            missing.append("smtp.from_address")
        if not self.check_in.recipient:
            missing.append("check_in.recipient")
        if not self.package.packages:
            missing.append("package.packages")
        for index, pkg in enumerate(self.package.packages):
            if not pkg.email:
                missing.append(f"package.packages[{index}].email")
            if not pkg.subject:
                missing.append(f"package.packages[{index}].subject")
        return missing

    @property
    def is_configured(self) -> bool:
        """True when every required setting is present."""
        return not self.missing_fields


def _legacy_package_id(email: str, used_ids: set[str]) -> str:
    """Derive a stable, filesystem-safe id from a legacy recipient email."""
    local_part = email.split("@", 1)[0]
    sanitized = re.sub(r"[^A-Za-z0-9_-]", "-", local_part) or "recipient"
    base = f"legacy-{sanitized}"
    candidate = base
    suffix = 2
    while candidate in used_ids:
        candidate = f"{base}-{suffix}"
        suffix += 1
    used_ids.add(candidate)
    return candidate


def _migrate_legacy_package(
    package_data: dict[str, object],
) -> list[dict[str, object]]:
    """Convert v1 recipients/subject/body into one package per email.

    Emails are deduplicated case-insensitively (first occurrence wins)
    so the migration can never produce a config the uniqueness
    validator rejects.
    """
    packages: list[dict[str, object]] = []
    used_ids: set[str] = set()
    seen_emails: set[str] = set()
    legacy_recipients: object = package_data.get("recipients") or []
    if not isinstance(legacy_recipients, list):
        return []
    for email in legacy_recipients:
        if not isinstance(email, str) or not email.strip():
            continue
        if email.lower() in seen_emails:
            continue
        seen_emails.add(email.lower())
        packages.append(
            {
                "id": _legacy_package_id(email, used_ids),
                "email": email,
                "subject": package_data.get("subject", ""),
                "body": package_data.get("body", ""),
            }
        )
    return packages


def _migrate_legacy_attachments(data_dir: Path, first_recipient_id: str) -> None:
    """Move v1 flat attachment files into the first recipient's folder."""
    legacy_dir = data_dir / "attachments"
    if not legacy_dir.is_dir():
        return
    flat_files = [path for path in legacy_dir.iterdir() if path.is_file()]
    if not flat_files:
        return
    target_dir = legacy_dir / first_recipient_id
    target_dir.mkdir(parents=True, exist_ok=True)
    for path in flat_files:
        shutil.move(str(path), target_dir / path.name)
        logger.info(
            "Moved legacy attachment %s into recipient %s",
            path.name,
            first_recipient_id,
        )


def _preprocess_legacy(data_dir: Path, raw: dict[str, object]) -> dict[str, object]:
    """Migrate a v1 package shape in place before model validation."""
    package_data = raw.get("package")
    if not isinstance(package_data, dict) or "packages" in package_data:
        return raw
    if "recipients" not in package_data and "subject" not in package_data:
        return raw
    packages = _migrate_legacy_package(package_data)
    if packages:
        _migrate_legacy_attachments(data_dir, str(packages[0]["id"]))
    raw["package"] = {"packages": packages}
    return raw


def load_settings(data_dir: Path) -> Settings:
    """Load settings from config.json, returning defaults when absent."""
    path = data_dir / "config.json"
    if not path.exists():
        return Settings()
    raw = _preprocess_legacy(data_dir, json.loads(path.read_text(encoding="utf-8")))
    return Settings.model_validate(raw)


def atomic_write_json(path: Path, text: str) -> None:
    """Write JSON atomically: temp file in the same directory, then rename."""
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(tmp_path, path)


def _prune_removed_recipient_attachments(data_dir: Path, kept_ids: set[str]) -> None:
    """Delete attachment folders for recipients no longer in the config."""
    attachments_dir = data_dir / "attachments"
    if not attachments_dir.is_dir():
        return
    for entry in attachments_dir.iterdir():
        if entry.is_dir() and entry.name not in kept_ids:
            shutil.rmtree(entry, ignore_errors=True)


def save_settings(data_dir: Path, settings: Settings) -> None:
    """Write settings atomically, then prune orphaned attachment folders."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / "config.json"
    atomic_write_json(
        path, json.dumps(settings.model_dump(), indent=2, ensure_ascii=False)
    )
    kept_ids = {pkg.id for pkg in settings.package.packages}
    _prune_removed_recipient_attachments(data_dir, kept_ids)


def find_config(data_dir: Path) -> Literal["missing", "invalid", "ok"]:
    """Report whether config.json is absent, unreadable, or valid."""
    path = data_dir / "config.json"
    if not path.exists():
        return "missing"
    try:
        Settings.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, OSError):
        return "invalid"
    return "ok"
