"""Supabase JWT verification + ownership enforcement.

Tokens are verified locally against the project's JWKS (RS256/ES256, the
current Supabase signing keys) or, for legacy projects, HS256 with
SUPABASE_JWT_SECRET. No secret ever leaves the server; clients only send
their own access token as ``Authorization: Bearer <token>`` (WebSocket
clients that cannot set headers may use ``?access_token=``).

Policy:
- Personal-data endpoints require a valid token (fail closed: 401 when
  missing/invalid, 503 when auth is not configured on the server).
- Demo compute endpoints accept an optional token. A guest's claimed
  user_id is ignored, so a guest can never read/write as another user.
  Set ALLOW_ANONYMOUS_DEMO=false to require auth there too.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

logger = logging.getLogger("security")

_bearer = HTTPBearer(auto_error=False)

# Well-known placeholder ids clients send in guest/demo mode. They never
# grant ownership of anything.
GUEST_IDS = {"", "demo_user", "guest", "guest-demo",
             "00000000-0000-0000-0000-000000000001", "USER_ANON", "all", "null", "None"}


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: Optional[str] = None
    claims: dict[str, Any] | None = None


_jwks_cache: dict[str, Any] = {"keys": {}, "fetched_at": 0.0, "url": ""}
_jwks_lock = threading.Lock()
_JWKS_TTL_SECONDS = 3600


def _fetch_jwks(url: str) -> dict[str, Any]:
    now = time.time()
    with _jwks_lock:
        if (_jwks_cache["url"] == url and _jwks_cache["keys"]
                and now - _jwks_cache["fetched_at"] < _JWKS_TTL_SECONDS):
            return _jwks_cache["keys"]
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
        keys = {k.get("kid"): k for k in payload.get("keys", []) if k.get("kid")}
        _jwks_cache.update({"keys": keys, "fetched_at": now, "url": url})
        return keys


def verify_access_token(token: str) -> AuthUser:
    """Verify a Supabase access token. Raises HTTPException on any failure."""
    settings = get_settings()
    if not settings.auth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured on the server.",
        )
    try:
        import jwt  # PyJWT
        from jwt import PyJWK
    except ImportError as exc:  # pragma: no cover
        raise HTTPException(status_code=503, detail="JWT library unavailable.") from exc

    try:
        header = jwt.get_unverified_header(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid access token.") from exc

    alg = header.get("alg", "")
    decode_kwargs: dict[str, Any] = {
        "options": {"require": ["exp", "sub"]},
        "audience": settings.SUPABASE_JWT_AUDIENCE or None,
    }
    if settings.jwt_issuer:
        decode_kwargs["issuer"] = settings.jwt_issuer
    if not decode_kwargs["audience"]:
        decode_kwargs["options"]["verify_aud"] = False
        decode_kwargs.pop("audience")

    try:
        if alg == "HS256":
            if not settings.SUPABASE_JWT_SECRET:
                raise HTTPException(status_code=401, detail="Invalid access token.")
            claims = jwt.decode(token, settings.SUPABASE_JWT_SECRET,
                                algorithms=["HS256"], **decode_kwargs)
        elif alg in ("RS256", "ES256", "RS384", "ES384"):
            if not settings.jwks_url:
                raise HTTPException(status_code=401, detail="Invalid access token.")
            keys = _fetch_jwks(settings.jwks_url)
            jwk_data = keys.get(header.get("kid"))
            if jwk_data is None:
                # Key rotation: force one refresh.
                _jwks_cache["fetched_at"] = 0.0
                keys = _fetch_jwks(settings.jwks_url)
                jwk_data = keys.get(header.get("kid"))
            if jwk_data is None:
                raise HTTPException(status_code=401, detail="Invalid access token.")
            claims = jwt.decode(token, PyJWK(jwk_data).key,
                                algorithms=[alg], **decode_kwargs)
        else:
            raise HTTPException(status_code=401, detail="Invalid access token.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.info("JWT verification failed: %s", type(exc).__name__)
        raise HTTPException(status_code=401, detail="Invalid or expired access token.") from exc

    subject = str(claims.get("sub") or "")
    if not subject:
        raise HTTPException(status_code=401, detail="Invalid access token.")
    return AuthUser(id=subject, email=claims.get("email"), claims=claims)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> AuthUser:
    """Required auth for personal-data endpoints (fail closed)."""
    if credentials is None or not credentials.credentials:
        # Still fail closed with 503 when the server cannot verify anyone,
        # so misconfiguration is distinguishable from a missing login.
        if not get_settings().auth_configured:
            raise HTTPException(status_code=503,
                                detail="Authentication is not configured on the server.")
        raise HTTPException(status_code=401, detail="Authentication required.",
                            headers={"WWW-Authenticate": "Bearer"})
    return verify_access_token(credentials.credentials)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> Optional[AuthUser]:
    """Optional auth for demo compute endpoints.

    No token -> guest (None) unless ALLOW_ANONYMOUS_DEMO=false.
    A present-but-invalid token is always rejected.
    """
    if credentials is None or not credentials.credentials:
        if get_settings().ALLOW_ANONYMOUS_DEMO:
            return None
        return get_current_user(credentials)
    return verify_access_token(credentials.credentials)


def resolve_owner_id(user: Optional[AuthUser], claimed_id: Any) -> Optional[str]:
    """Return the id a request may act as.

    Authenticated: must match the token subject (guest placeholders are
    upgraded to the real id). Guest: claimed ids are ignored -> None.
    """
    if user is None:
        return None
    claimed = "" if claimed_id is None else str(claimed_id).strip()
    if claimed in GUEST_IDS or claimed == user.id:
        return user.id
    raise HTTPException(status_code=403, detail="You can only access your own data.")


def require_owner(user: AuthUser, claimed_id: Any) -> str:
    claimed = "" if claimed_id is None else str(claimed_id).strip()
    if claimed != user.id:
        raise HTTPException(status_code=403, detail="You can only access your own data.")
    return user.id


def websocket_user(websocket) -> Optional[AuthUser]:
    """Authenticate a WebSocket from header or ?access_token= (optional)."""
    token = None
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    if not token:
        token = websocket.query_params.get("access_token")
    if not token:
        if get_settings().ALLOW_ANONYMOUS_DEMO:
            return None
        raise HTTPException(status_code=401, detail="Authentication required.")
    return verify_access_token(token)
