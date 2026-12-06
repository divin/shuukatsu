"""FastAPI application for shuukatsu.

Serves the Zola-built status and settings pages as static files and exposes
the JSON API used by those pages and by the check-in email links.
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

#: Directory for user-managed configuration and runtime state.
DATA_DIR = Path(os.environ.get("SHUUKATSU_DATA_DIR", "/data"))

#: Directory with the Zola-built static frontend.
STATIC_DIR = Path(os.environ.get("SHUUKATSU_STATIC_DIR", "../frontend/public"))


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns
    -------
    FastAPI
        The configured application, ready for uvicorn.
    """
    app = FastAPI(title="shuukatsu")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        """Report that the app is up.

        Returns
        -------
        dict[str, str]
            A mapping with a single ``status`` key.
        """
        return {"status": "ok"}

    if STATIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

    return app
