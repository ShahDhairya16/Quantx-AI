from __future__ import annotations

import hashlib
import hmac
import os
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
bearer = HTTPBearer(auto_error=False)
TOKEN_MAX_AGE_SECONDS = 12 * 60 * 60
PASSWORD_HASH_SCHEME = "pbkdf2_sha256"


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


def _auth_secret() -> str:
    secret = os.getenv("QUANTX_AUTH_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication is not configured. Set a 32+ character QUANTX_AUTH_SECRET in backend/.env.")
    return secret


def _supabase_config() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not url or not key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication database is not configured. Set SUPABASE_URL and SUPABASE_SECRET_KEY in backend/.env.")
    return url, key


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="quantx-session-v1")


async def lookup_user(email: str) -> dict[str, object] | None:
    """Read a login row through Supabase's server-only Data API key."""
    url, key = _supabase_config()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{url}/rest/v1/auth_users", params={"select": "email,password_hash,is_active", "email": f"eq.{email}", "limit": "1"}, headers={"apikey": key})
            response.raise_for_status()
            rows = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication database is unavailable. Check Supabase settings and the auth_users migration.") from exc
    if not isinstance(rows, list):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Unexpected authentication database response.")
    return rows[0] if rows else None


def _verify_password(password: str, encoded: object) -> bool:
    if not isinstance(encoded, str):
        return False
    parts = encoded.split("$")
    if len(parts) != 4 or parts[0] != PASSWORD_HASH_SCHEME:
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except (ValueError, TypeError):
        return False
    if not 100_000 <= iterations <= 1_500_000 or not salt or len(expected) != 32:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    return hmac.compare_digest(actual, expected)


def get_current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> dict[str, str]:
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
async def login(request: LoginRequest) -> dict[str, object]:
    email = request.email.strip().casefold()
    user = await lookup_user(email)
    if user is None or not isinstance(user.get("email"), str) or user["email"].casefold() != email or user.get("is_active") is not True or not _verify_password(request.password, user.get("password_hash")):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    token = _serializer(_auth_secret()).dumps({"sub": email})
    return {"access_token": token, "token_type": "bearer", "expires_in": TOKEN_MAX_AGE_SECONDS, "user": {"email": email}}


@router.get("/me")
def current_user(user: Annotated[dict[str, str], Depends(get_current_user)]) -> dict[str, str]:
    return user
