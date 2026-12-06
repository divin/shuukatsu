"""shuukatsu — a dead man's switch that confirms you are alive.

Every 30 days it emails the owner a check-in with confirm and pause buttons.
If no confirmation arrives within the deadline window, it sends the
pre-configured package email to the owner's chosen recipients.
"""

import os

import uvicorn


def main() -> None:
    """Run the shuukatsu server.

    Reads the bind address and port from the ``SHUUKATSU_HOST`` and
    ``SHUUKATSU_PORT`` environment variables, defaulting to 0.0.0.0:8000.
    """
    host = os.environ.get("SHUUKATSU_HOST", "0.0.0.0")
    port = int(os.environ.get("SHUUKATSU_PORT", "8000"))
    uvicorn.run("shuukatsu.app:create_app", factory=True, host=host, port=port)
