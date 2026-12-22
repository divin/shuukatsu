"""Authenticated API routes for managing per-recipient package attachments."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, UploadFile

from .attachments import (
    AttachmentLimitExceeded,
    attachments_dir,
    clear_attachments,
    load_attachments,
    store_attachments,
)

_RECIPIENT_ID_PATTERN = r"^[A-Za-z0-9_-]+$"


def install_attachment_routes(app: FastAPI, data_dir: Path) -> None:
    """Add the /api/attachments routes (behind the session cookie)."""

    @app.get("/api/attachments")
    def list_attachments(
        recipient_id: str = Query(pattern=_RECIPIENT_ID_PATTERN),
    ) -> list[dict[str, object]]:
        """List one recipient's stored attachments."""
        return [
            {
                "name": attachment.name,
                "size": len(attachment.content),
                "content_type": attachment.content_type,
            }
            for attachment in load_attachments(data_dir, recipient_id)
        ]

    @app.post("/api/attachments")
    async def upload_attachments(
        files: list[UploadFile],
        recipient_id: str = Query(pattern=_RECIPIENT_ID_PATTERN),
    ) -> dict[str, object]:
        """Store uploaded files as one recipient's package attachments."""
        payload: list[tuple[str, bytes, str]] = []
        for file in files:
            content = await file.read()
            payload.append(
                (
                    file.filename or "attachment",
                    content,
                    file.content_type or "application/octet-stream",
                )
            )
        try:
            stored = store_attachments(data_dir, recipient_id, payload)
        except AttachmentLimitExceeded as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        return {"attachments": [attachment.name for attachment in stored]}

    @app.delete("/api/attachments/{recipient_id}/{name}")
    def remove_attachment(recipient_id: str, name: str) -> dict[str, str]:
        """Delete one stored attachment of one recipient."""
        target = attachments_dir(data_dir, recipient_id) / Path(name).name
        if not target.is_file():
            raise HTTPException(status_code=404, detail="attachment not found")
        target.unlink()
        return {"status": "deleted"}

    @app.delete("/api/attachments")
    def remove_all_attachments(
        recipient_id: str = Query(pattern=_RECIPIENT_ID_PATTERN),
    ) -> dict[str, str]:
        """Delete all of one recipient's stored attachments."""
        clear_attachments(data_dir, recipient_id)
        return {"status": "cleared"}
