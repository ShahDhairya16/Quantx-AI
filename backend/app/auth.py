from __future__ import annotations

import logging
import os
import time
from typing import Annotated

import pymysql
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

from app.db import connect
from app.security import LoginThrottle, hash_password, is_production, needs_upgrade, verify_password

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
TOKEN_MAX_AGE_SECONDS = 12 * 60 * 60
# The demo password is published in the README, so this account never works in production.
DEMO_EMAIL = "demo@quantx.local"
# How long a disabled account can keep using a token it already has.
ACTIVE_CHECK_SECONDS = 30
throttle = LoginThrottle()
_active_until: dict[str, float] = {}


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


def _auth_secret() -> str:
    secret = os.getenv("QUANTX_AUTH_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication token signing is not configured. Set QUANTX_AUTH_SECRET in backend/.env.")
    return secret


def lookup_user(email: str) -> dict[str, object] | None:
    """Load a user from the XAMPP MySQL app_users table."""
    try:
        connection = connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT email, password_hash, is_active FROM app_users WHERE email = %s LIMIT 1",
                    (email,),
                )
                return cursor.fetchone()
        finally:
            connection.close()
    except (pymysql.MySQLError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MySQL authentication database is unavailable. Check XAMPP, database setup, and MYSQL_* settings in backend/.env.",
        ) from exc


def _upgrade_password(email: str, password: str, old: str) -> None:
    """Replace an old MD5 hash after a correct login. A failure never blocks the login."""
    try:
        connection = connect(autocommit=True)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE app_users SET password_hash = %s WHERE email = %s AND password_hash = %s",
                    (hash_password(password), email, old),
                )
        finally:
            connection.close()
    except pymysql.MySQLError as exc:
        logger.warning("Could not upgrade a password hash: %s", exc)


def _require_active(email: str) -> None:
    """Reject tokens of accounts that were disabled or removed after login."""
    if is_production() and email == DEMO_EMAIL:
        raise HTTPException(status_code=401, detail="Access token is invalid or expired.")
    if _active_until.get(email, 0.0) > time.monotonic():
        return
    user = lookup_user(email)
    if user is None or not bool(user.get("is_active")):
        raise HTTPException(status_code=401, detail="Access token is invalid or expired.")
    _active_until[email] = time.monotonic() + ACTIVE_CHECK_SECONDS


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="quantx-session-v1")


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict[str, str]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer access token required.")
    try:
        payload = _serializer(_auth_secret()).loads(credentials.credentials, max_age=TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired) as exc:
        raise HTTPException(status_code=401, detail="Access token is invalid or expired.") from exc
    subject = payload.get("sub") if isinstance(payload, dict) else None
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail="Access token is invalid or expired.")
    _require_active(subject)
    return {"email": subject}


@router.post("/login")
def login(request: LoginRequest, http: Request) -> dict[str, object]:
    email = request.email.strip().casefold()
    client = http.client.host if http.client else "unknown"
    wait = throttle.seconds_to_wait(email, client)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed sign-ins. Try again in {max(1, round(wait / 60))} minutes.",
            headers={"Retry-After": str(wait)},
        )
    user = lookup_user(email)
    encoded = user.get("password_hash") if user else None
    # Checked even for unknown users, so response time does not reveal which emails exist.
    password_ok = verify_password(request.password, encoded)
    if (
        user is None
        or not isinstance(user.get("email"), str)
        or user["email"].casefold() != email
        or not bool(user.get("is_active"))
        or not password_ok
        or (is_production() and email == DEMO_EMAIL)
    ):
        throttle.failed(email, client)
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    throttle.succeeded(email, client)
    if needs_upgrade(encoded):
        _upgrade_password(email, request.password, str(encoded))
    token = _serializer(_auth_secret()).dumps({"sub": email})
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_MAX_AGE_SECONDS,
        "user": {"email": email},
    }


@router.get("/me")
def current_user(user: Annotated[dict[str, str], Depends(get_current_user)]) -> dict[str, str]:
    return user
