"""The password gate: login/logout routes and the session-check middleware."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .security import PasswordStore, SessionManager

#: Cookie carrying the session token.
COOKIE_NAME = "shuukatsu_session"

#: Paths that never need a session.
PUBLIC_EXACT = {
    "/healthz",
    "/login",
    "/logout",
    "/favicon.ico",
    "/404.html",
    "/robots.txt",
}
#: Path prefixes that never need a session (email token links, static assets).
PUBLIC_PREFIXES = ("/api/tokens/", "/main.css", "/scripts/", "/kohaku/")


def is_public(path: str) -> bool:
    """True when the path is reachable without a session."""
    return path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIXES)


def _login_page(mode: str, error: str | None = None) -> str:
    """Render the login (or first-run setup) page."""
    if mode == "setup":
        heading = "Set a password"
        hint = "This protects the shuukatsu interface."
        confirm_field = (
            "      <label>Confirm password"
            '<input type="password" name="confirm" required autocomplete="new-password"></label>\n'
        )
        submit = "Save password"
    else:
        heading = "Sign in"
        hint = "Shuukatsu is protected by a password."
        confirm_field = ""
        submit = "Sign in"
    error_html = f'      <p class="login-error">{error}</p>\n' if error else ""
    return f"""<!doctype html>
<html lang="en" data-theme="dusk">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Shuukatsu — {heading}</title>
    <script>
      try {{
        const stored = localStorage.getItem("kohaku-theme");
        if (stored) document.documentElement.dataset.theme = stored;
      }} catch (error) {{}}
    </script>
    <link rel="stylesheet" href="/kohaku/kohaku.css">
    <link rel="stylesheet" href="/main.css">
  </head>
  <body>
    <main class="login-main">
      <form class="login-form" method="post" action="/login">
        <h1>Shuukatsu</h1>
        <p class="login-hint">{hint}</p>
{error_html}        <label>Password
          <input type="password" name="password" required autocomplete="current-password">
        </label>
{confirm_field}        <button type="submit" class="button button--primary">{submit}</button>
      </form>
    </main>
  </body>
</html>
"""


def install_auth(app: FastAPI, data_dir: Path) -> None:
    """Add the password gate to the app.

    Adds the session middleware (redirecting unauthenticated requests to
    /login) plus the /login and /logout routes.
    """
    store = PasswordStore(data_dir)
    sessions = SessionManager()

    @app.middleware("http")
    async def auth_gate(request: Request, call_next) -> object:
        token = request.cookies.get(COOKIE_NAME)
        if is_public(request.url.path) or sessions.is_valid(token):
            return await call_next(request)
        return RedirectResponse(url="/login", status_code=307)

    @app.get("/login", response_class=HTMLResponse)
    def login_page() -> str:
        """Show the login form, or the setup form when no password exists."""
        mode = "setup" if not store.has_password else "login"
        return _login_page(mode)

    @app.post("/login")
    async def login(request: Request) -> object:
        """Handle setup (first run) and login; issue a session on success."""
        form = await request.form()
        password = str(form.get("password") or "")
        if not store.has_password:
            confirm = str(form.get("confirm") or "")
            if len(password) < 8:
                page = _login_page("setup", "Password must be at least 8 characters.")
                return HTMLResponse(page, status_code=400)
            if password != confirm:
                page = _login_page("setup", "Passwords do not match.")
                return HTMLResponse(page, status_code=400)
            store.set_password(password)
        elif not store.verify(password):
            return HTMLResponse(
                _login_page("login", "Wrong password."), status_code=401
            )
        response = RedirectResponse(url="/", status_code=303)
        response.set_cookie(
            COOKIE_NAME, sessions.create(), httponly=True, samesite="lax"
        )
        return response

    @app.post("/logout")
    def logout(request: Request) -> object:
        """End the session and return to the login page."""
        sessions.revoke(request.cookies.get(COOKIE_NAME) or "")
        response = RedirectResponse(url="/login", status_code=303)
        response.delete_cookie(COOKIE_NAME)
        return response
