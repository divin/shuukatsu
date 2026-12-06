"""Authenticated API routes for managing the package attachments."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile

from .attachments import (
    AttachmentLimitExceeded,
    clear_attachments,
    load_attachments,
    safe_name,
    store_attachments,
)


def install_attachment_routes(app: FastAPI, data_dir: Path) -> None:
    """Add the /api/attachments routes (behind the session cookie)."""

    @app.get("/api/attachments")
    def list_attachments() -> list[dict[str, object]]:
        """List the stored attachments with name, size, and type."""
        return [
            {
                "name": attachment.name,
                "size": len(attachment.content),
                "content_type": attachment.content_type,
            }
            for attachment in load_attachments(data_dir)
        ]

    @app.post("/api/attachments")
    async def upload_attachments(files: list[UploadFile]) -> dict[str, object]:
        """Store uploaded files as package attachments."""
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
            stored = store_attachments(data_dir, payload)
        except AttachmentLimitExceeded as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        return {"attachments": [attachment.name for attachment in stored]}

    @app.delete("/api/attachments/{name}")
    def remove_attachment(name: str) -> dict[str, str]:
        """Delete one stored attachment by name."""
        target = data_dir / "attachments" / safe_name(name)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="attachment not found")
        target.unlink()
        return {"status": "deleted"}

    @app.delete("/api/attachments")
    def remove_all_attachments() -> dict[str, str]:
        """Delete all stored attachments."""
        clear_attachments(data_dir)
        return {"status": "cleared"}
