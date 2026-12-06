"""FastAPI application for shuukatsu.

Serves the Zola-built status and settings pages as static files and exposes
the JSON API used by those pages and by the check-in email links. The UI is
behind a single password gate; the token endpoints and /healthz are public.
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .auth import install_auth
from .mailing import Transport, real_transport
from .tokens import install_token_routes


def create_app(
    data_dir: Path | None = None,
    static_dir: Path | None = None,
    transport: Transport = real_transport,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Parameters
    ----------
    data_dir:
        Directory for config.json / state.json / secrets.json. Defaults to
        the SHUUKATSU_DATA_DIR environment variable or ``/data``.
    static_dir:
        Directory with the Zola-built frontend. Defaults to the
        SHUUKATSU_STATIC_DIR environment variable or ``../frontend/public``.
    transport:
        Mail delivery hook; defaults to a real SMTP connection.

    Returns
    -------
    FastAPI
        The configured application, ready for uvicorn.
    """
    resolved_data_dir = data_dir or Path(os.environ.get("SHUUKATSU_DATA_DIR", "/data"))
    resolved_static_dir = static_dir or Path(
        os.environ.get("SHUUKATSU_STATIC_DIR", "../frontend/public")
    )

    resolved_data_dir.mkdir(parents=True, exist_ok=True)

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

    install_auth(app, resolved_data_dir)
    install_token_routes(app, resolved_data_dir, transport)

    # The catch-all static mount goes last so the API routes win.
    if resolved_static_dir.is_dir():
        app.mount(
            "/", StaticFiles(directory=resolved_static_dir, html=True), name="static"
        )

    return app
