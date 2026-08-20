"""JWT authentication shared with the Next.js web app."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from typing import Optional

from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

_bearer = HTTPBearer(auto_error=False)
SESSION_COOKIE_NAME = "kaithi_session"


@dataclass(frozen=True)
class AuthUser:
    id: str
    name: str
    email: str
    role: str


def _decode_token(token: str) -> AuthUser:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.auth_secret, algorithms=["HS256"])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token.",
        ) from exc

    user_id = payload.get("sub")
    name = payload.get("name")
    email = payload.get("email")
    role = payload.get("role")

    if not all(isinstance(v, str) for v in (user_id, name, email, role)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session payload.",
        )

    return AuthUser(id=user_id, name=name, email=email, role=role)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    kaithi_session: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthUser:
    token = credentials.credentials if credentials else kaithi_session
    if not token:
        logger.info(
            "Auth rejected: missing session (cookie_present=%s, bearer_present=%s)",
            bool(kaithi_session),
            bool(credentials),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    logger.debug("Auth token received (source=%s)", "bearer" if credentials else "cookie")
    return _decode_token(token)


def require_admin(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return user
