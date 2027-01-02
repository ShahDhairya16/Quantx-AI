from __future__ import annotations

import hashlib
import hmac
import os
from typing import Annotated

import pymysql
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
TOKEN_MAX_AGE_SECONDS = 12 * 60 * 60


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
        port = int(os.getenv("MYSQL_PORT", "3306"))
        connection = pymysql.connect(
            host=os.getenv("MYSQL_HOST", "127.0.0.1"),
            port=port,
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE", "quantx_ai"),
            connect_timeout=5,
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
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


def _verify_password(password: str, encoded: object) -> bool:
    """Verify the requested demo-only MD5 credential format."""
    if not isinstance(encoded, str) or len(encoded) != 32:
        return False
    try:
        expected = bytes.fromhex(encoded)
    except ValueError:
        return False
    actual = hashlib.md5(password.encode("utf-8")).digest()
    return hmac.compare_digest(actual, expected)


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
    return {"email": subject}


@router.post("/login")
def login(request: LoginRequest) -> dict[str, object]:
    email = request.email.strip().casefold()
    user = lookup_user(email)
    if (
        user is None
        or not isinstance(user.get("email"), str)
        or user["email"].casefold() != email
        or not bool(user.get("is_active"))
        or not _verify_password(request.password, user.get("password_hash"))
    ):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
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
