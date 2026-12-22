"""FastAPI application for shuukatsu.

Serves the Zola-built status and settings pages as static files and exposes
the JSON API used by those pages and by the check-in email links. The UI is
behind a single password gate; the token endpoints and /healthz are public.
"""

import asyncio
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .actions_api import install_action_routes
from .attachments_api import install_attachment_routes
from .auth import install_auth
from .config import Settings
from .mailing import Transport, real_transport
from .package import package_attachments_by_recipient, send_package

logger = logging.getLogger(__name__)
from .scheduler import run_due_cycle, start_cycle_scheduler
from .state import State
from .status_api import install_status_routes
from .tokens import install_token_routes


def create_app(
    data_dir: Path | None = None,
    static_dir: Path | None = None,
    transport: Transport = real_transport,
    start_scheduler: bool = True,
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
    start_scheduler:
        Start the daily cycle scheduler on startup. Disable in tests.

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

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        scheduler = None
        startup_task = None

        def package_trigger(
            settings: Settings,
            state: State,
            now: datetime,
            transport: Transport,
        ) -> State:
            """Send the package with each recipient's stored attachments."""
            return send_package(
                settings,
                state,
                now,
                transport,
                attachments_by_recipient=package_attachments_by_recipient(
                    resolved_data_dir, settings
                ),
            )

        if start_scheduler:
            scheduler = start_cycle_scheduler(
                resolved_data_dir, transport, trigger=package_trigger
            )

            # A dead man's switch must react on startup, not up to a day later.
            def run_startup_cycle() -> None:
                # A startup SMTP failure must not crash the app; the
                # scheduler retries on its next cycle.
                try:
                    run_due_cycle(resolved_data_dir, transport, package_trigger)
                except Exception:
                    logger.exception("startup cycle failed")

            startup_task = asyncio.create_task(
                asyncio.to_thread(run_startup_cycle),
                name="startup-cycle",
            )
        try:
            yield
        finally:
            if scheduler is not None:
                scheduler.shutdown(wait=False)
            if startup_task is not None:
                try:
                    await asyncio.wait_for(asyncio.shield(startup_task), timeout=30)
                except (TimeoutError, asyncio.CancelledError):
                    startup_task.cancel()

    app = FastAPI(title="shuukatsu", lifespan=lifespan)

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
    install_attachment_routes(app, resolved_data_dir)
    install_action_routes(app, resolved_data_dir, transport)
    install_status_routes(app, resolved_data_dir)

    # The catch-all static mount goes last so the API routes win.
    if resolved_static_dir.is_dir():
        app.mount(
            "/", StaticFiles(directory=resolved_static_dir, html=True), name="static"
        )

    return app
