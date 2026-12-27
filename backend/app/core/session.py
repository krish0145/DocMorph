"""Session cookie helper for isolating user documents and jobs."""

from __future__ import annotations

from fastapi import Request, Response

from app.core.security import generate_secure_id


def get_session_id(request: Request) -> str | None:
    """Read the current session token from cookie or header without creating one."""
    settings = request.app.state.settings
    cookie_val = request.cookies.get(settings.session_cookie_name)
    if cookie_val:
        return cookie_val
    return None


def get_or_create_session_id(request: Request, response: Response) -> str:
    """Return existing session cookie or issue a new HttpOnly session cookie."""
    settings = request.app.state.settings
    existing = request.cookies.get(settings.session_cookie_name)
    if existing:
        return existing

    token = generate_secure_id("ses_")
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return token
