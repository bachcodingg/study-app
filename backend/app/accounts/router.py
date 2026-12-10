"""Sign-in and profile endpoints."""

from __future__ import annotations

import uuid
from typing import Literal
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session as DbSession

from app.accounts import service
from app.accounts.deps import COOKIE, clear_session_cookie, current_user, set_session_cookie
from app.accounts.models import User
from app.core.db import get_db, now

router = APIRouter(prefix="/api/v1", tags=["accounts"])

_TIMEZONES = available_timezones()


def _raise(e: service.SignInError):
    raise HTTPException(e.status, str(e)) from e


class LinkIn(BaseModel):
    email: str = Field(max_length=254)


class LinkOut(BaseModel):
    request_id: uuid.UUID


@router.post("/auth/link", status_code=status.HTTP_202_ACCEPTED)
def request_link(body: LinkIn, request: Request, db: DbSession = Depends(get_db)) -> LinkOut:
    """Email a sign-in link and code. Same answer whether or not the address has an account."""
    ip = request.client.host if request.client else None
    try:
        return LinkOut(request_id=service.start_sign_in(db, body.email, ip))
    except service.SignInError as e:
        _raise(e)


class VerifyIn(BaseModel):
    """Either the token from the link, or the request id with the code from the email."""

    token: str | None = Field(default=None, min_length=20, max_length=100)
    request_id: uuid.UUID | None = None
    code: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def _one_way(self) -> VerifyIn:
        if (self.token is None) == (self.request_id is None or self.code is None):
            raise ValueError("Send either token, or request_id and code")
        return self


class Me(BaseModel):
    id: uuid.UUID
    email: str
    first_name: str | None
    timezone: str
    adult_confirmed: bool
    # True until the welcome step (first name, 18 or older) is done.
    needs_welcome: bool

    @classmethod
    def of(cls, user: User) -> Me:
        adult = user.adult_confirmed_at is not None
        return cls(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            timezone=user.timezone,
            adult_confirmed=adult,
            needs_welcome=not (adult and user.first_name),
        )


class VerifyOut(BaseModel):
    user: Me
    new_account: bool


@router.post("/auth/verify")
def verify(body: VerifyIn, response: Response, db: DbSession = Depends(get_db)) -> VerifyOut:
    try:
        if body.token is not None:
            login = service.request_for_link(db, body.token)
        else:
            login = service.request_for_code(db, body.request_id, body.code)
    except service.SignInError as e:
        _raise(e)
    signed_in = service.finish_sign_in(db, login)
    set_session_cookie(response, signed_in.token)
    return VerifyOut(user=Me.of(signed_in.user), new_account=signed_in.new_account)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbSession = Depends(get_db)) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        service.end_session(db, token)
    clear_session_cookie(response)


@router.get("/me")
def me(user: User = Depends(current_user)) -> Me:
    return Me.of(user)


class MeUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=40)
    timezone: str | None = None
    adult: Literal[True] | None = Field(default=None, description="I am 18 or older")

    @field_validator("first_name")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("Enter a first name")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        if v is not None and v not in _TIMEZONES:
            raise ValueError("Unknown time zone")
        return v


@router.patch("/me")
def update_me(
    body: MeUpdate, user: User = Depends(current_user), db: DbSession = Depends(get_db)
) -> Me:
    if body.first_name is not None:
        user.first_name = body.first_name
    if body.timezone is not None:
        user.timezone = body.timezone
    if body.adult and user.adult_confirmed_at is None:
        user.adult_confirmed_at = now()
    db.commit()
    return Me.of(user)
