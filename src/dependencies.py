"""
FastAPI dependencies shared across routers.
"""

import logging

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth import decode_access_token
from src.db import get_db
from src.models import User, UserRole

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Validate a JWT and return the authenticated User.

    This FastAPI dependency decodes and validates the provided JWT access
    token, loads the corresponding User from the database, and ensures the
    account is active. It raises an HTTP 401 with a ``WWW-Authenticate: Bearer``
    header for any authentication failure so clients can handle the OAuth2
    flow correctly.

    Args:
        token: The bearer token extracted via the OAuth2PasswordBearer
            dependency (value of the Authorization: Bearer <token> header).
        db: An AsyncSession provided by the ``get_db`` dependency.

    Returns:
        User: The SQLAlchemy User instance matching the token's ``sub`` claim.

    Raises:
        fastapi.HTTPException: 401 Unauthorized when the token is missing,
            invalid, expired, or when the user does not exist or is inactive.
        jose.JWTError: If the underlying JWT library raises a decoding error
            (this is intentionally propagated as part of the authentication
            failure handling).

    Example:
        async def me(current_user: User = Depends(get_current_user)):
            return {"username": current_user.username}

    Notes:
        - The function expects the JWT payload to include a ``sub`` claim
          (user id). The claim is cast to an integer before querying the DB.
        - The returned User is suitable for use in route handlers and other
          dependencies that require the authenticated principal.
    """
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exc
    except JWTError:
        raise credentials_exc

    result = await db.execute(select(User).where(User.id == int(user_id)))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise credentials_exc
    return user


async def require_owner(current_user: User = Depends(get_current_user)) -> User:
    """Dependency that restricts access to users with the 'owner' role.

    Use this dependency in routes that must only be accessible to global
    owners. It depends on ``get_current_user``, so it will perform full
    authentication and then enforce the role check.

    Args:
        current_user: The authenticated User object provided by
            ``get_current_user``.

    Returns:
        User: The same ``current_user`` argument when the role check passes.

    Raises:
        fastapi.HTTPException: 403 Forbidden when the authenticated user does
            not have the ``owner`` role.

    Example:
        @router.post("/admin")
        async def admin_endpoint(_=Depends(require_owner)):
            return {"status": "ok"}
    """
    if current_user.role != UserRole.owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner role required",
        )
    return current_user
