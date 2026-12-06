"""Storage for the package attachments, with count and size limits.

Files live in ``<data_dir>/attachments/`` and are attached to the package
email when it is sent.
"""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Sequence
from pathlib import Path

from .mailing import Attachment

#: Maximum number of files in the package.
MAX_FILES = 10
#: Maximum total size of all files, in bytes (25 MB).
MAX_TOTAL_BYTES = 25 * 1024 * 1024


class AttachmentLimitExceeded(Exception):
    """The upload would exceed the file count or total size limit."""


def attachments_dir(data_dir: Path) -> Path:
    """The directory where package attachments are stored."""
    return data_dir / "attachments"


def safe_name(name: str) -> str:
    """Reduce an uploaded filename to something safe to store.

    Directory components are stripped and everything outside
    ``[A-Za-z0-9._-]`` is replaced with ``_``.
    """
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:200] or "attachment"


def store_attachments(
    data_dir: Path, files: Sequence[tuple[str, bytes, str]]
) -> list[Attachment]:
    """Store files under the data dir, enforcing the limits.

    Parameters
    ----------
    data_dir:
        The shuukatsu data directory.
    files:
        ``(name, content, content_type)`` tuples to store.

    Returns
    -------
    list[Attachment]
        All stored attachments after the upload.

    Raises
    ------
    AttachmentLimitExceeded
        If adding the files would exceed MAX_FILES or MAX_TOTAL_BYTES.
    """
    directory = attachments_dir(data_dir)
    existing = (
        [f for f in directory.iterdir() if f.is_file()] if directory.is_dir() else []
    )
    total_bytes = sum(f.stat().st_size for f in existing)
    count = len(existing)

    for name, content, _content_type in files:
        if count + 1 > MAX_FILES:
            raise AttachmentLimitExceeded(f"at most {MAX_FILES} files are allowed")
        if total_bytes + len(content) > MAX_TOTAL_BYTES:
            raise AttachmentLimitExceeded("total attachment size exceeds 25 MB")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / safe_name(name)).write_bytes(content)
        total_bytes += len(content)
        count += 1

    return load_attachments(data_dir)


def load_attachments(data_dir: Path) -> list[Attachment]:
    """Load all stored attachments, sorted by name."""
    directory = attachments_dir(data_dir)
    if not directory.is_dir():
        return []
    result: list[Attachment] = []
    for file in sorted(directory.iterdir()):
        if not file.is_file():
            continue
        guessed = mimetypes.guess_type(file.name)[0]
        result.append(
            Attachment(
                name=file.name,
                content=file.read_bytes(),
                content_type=guessed or "application/octet-stream",
            )
        )
    return result


def clear_attachments(data_dir: Path) -> None:
    """Remove all stored attachments."""
    directory = attachments_dir(data_dir)
    if directory.is_dir():
        for file in directory.iterdir():
            if file.is_file():
                file.unlink()
