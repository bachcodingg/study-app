"""`current_user`: the one part of accounts every other module may import."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session as DbSession

from app.accounts import service
from app.accounts.models import User
from app.core.db import get_db
from app.core.settings import settings

# __Host- makes the browser refuse the cookie unless it is Secure, for this host only.
COOKIE = "__Host-rehearse" if settings.production else "rehearse_session"


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.production,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/", secure=settings.production, httponly=True)


def current_user(request: Request, response: Response, db: DbSession = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    session = service.session_for(db, token) if token else None
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    set_session_cookie(response, token)  # keeps the cookie as long as the session
    return user
