"""Per-recipient package attachment storage, with limits."""

from __future__ import annotations

import mimetypes
import re
from pathlib import Path

from .mailing import Attachment

MAX_FILES = 10
MAX_TOTAL_BYTES = 25 * 1024 * 1024

_RECIPIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class AttachmentLimitExceeded(Exception):
    """Raised when a recipient's attachments exceed the file/size limits."""


def attachments_dir(data_dir: Path, recipient_id: str) -> Path:
    """The storage folder for one recipient, rejecting unsafe ids."""
    if not _RECIPIENT_ID_PATTERN.match(recipient_id):
        raise ValueError(f"invalid recipient id: {recipient_id!r}")
    return data_dir / "attachments" / recipient_id


def _safe_filename(filename: str) -> str:
    """Reduce an uploaded filename to something safe to store."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    return cleaned[:200] or "attachment"


def _existing_attachments(directory: Path) -> list[Attachment]:
    """Load every attachment currently stored in a recipient folder."""
    if not directory.is_dir():
        return []
    attachments: list[Attachment] = []
    for path in sorted(directory.iterdir()):
        if path.is_file():
            guessed = mimetypes.guess_type(path.name)[0]
            attachments.append(
                Attachment(
                    name=path.name,
                    content=path.read_bytes(),
                    content_type=guessed or "application/octet-stream",
                )
            )
    return attachments


def store_attachments(
    data_dir: Path,
    recipient_id: str,
    uploads: list[tuple[str, bytes, str]],
) -> list[Attachment]:
    """Store uploads for one recipient, enforcing the per-recipient limits.

    The limits count the recipient's existing attachments plus the new
    uploads together. Returns the attachments that were stored.
    """
    directory = attachments_dir(data_dir, recipient_id)
    directory.mkdir(parents=True, exist_ok=True)
    existing = _existing_attachments(directory)
    existing_count = len(existing)
    existing_bytes = sum(len(att.content) for att in existing)
    if existing_count + len(uploads) > MAX_FILES:
        raise AttachmentLimitExceeded(f"at most {MAX_FILES} files per recipient")
    if existing_bytes + sum(len(content) for _, content, _ in uploads) > (
        MAX_TOTAL_BYTES
    ):
        raise AttachmentLimitExceeded(f"at most {MAX_TOTAL_BYTES} bytes per recipient")
    for filename, content, _content_type in uploads:
        (directory / _safe_filename(filename)).write_bytes(content)
    return load_attachments(data_dir, recipient_id)


def load_attachments(data_dir: Path, recipient_id: str) -> list[Attachment]:
    """Load all of one recipient's stored attachments, sorted by name."""
    return _existing_attachments(attachments_dir(data_dir, recipient_id))


def clear_attachments(data_dir: Path, recipient_id: str) -> None:
    """Remove all of one recipient's stored attachments."""
    directory = attachments_dir(data_dir, recipient_id)
    for path in directory.iterdir() if directory.is_dir() else []:
        if path.is_file():
            path.unlink()
