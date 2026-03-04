"""
Authentication router.

POST /api/auth/login     — accepts form data (username + password) and returns JWT.
POST /api/auth/register  — create a new member-role user account.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth import create_access_token, hash_password, verify_password
from src.db import get_db
from src.models import User, UserRole
from src.schemas import RegisterRequest, TokenResponse, UserOut

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user and return a JWT access token.

    This endpoint implements the OAuth2 "password" flow: it accepts form
    data with `username` and `password`, validates the credentials against
    the database, and returns a signed JWT access token that clients should
    include in the `Authorization: Bearer <token>` header for subsequent
    requests.

    Args:
        form_data: OAuth2 form data provider (fields: `username`, `password`).
        db: AsyncSession provided by the application's `get_db` dependency.

    Returns:
        TokenResponse: A model containing `access_token` (JWT string) and
            `token_type` (usually "bearer").

    Raises:
        fastapi.HTTPException: 401 Unauthorized when credentials are
            invalid. The response includes a `WWW-Authenticate: Bearer`
            header as required by OAuth2 password flows.
        fastapi.HTTPException: 403 Forbidden when the user account exists
            but is disabled.

    Example (curl):
        curl -X POST "http://localhost:8000/api/auth/login" \
          -d "username=admin" -d "password=admin123"

    Notes:
        - The function logs failed attempts and successful logins. Avoid
          relying on the logs for authentication logic; logs are for
          monitoring/alerting only.
    """
    result = await db.execute(select(User).where(User.username == form_data.username))
    user: User | None = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.hashed_password):
        logger.warning("Failed login attempt for username=%r", form_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    token = create_access_token(subject=user.id, role=user.role.value)
    logger.info("User id=%d logged in successfully", user.id)
    return TokenResponse(access_token=token)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Register a new user account (member role by default).

    Creates a new user record if the provided username and email are unique.
    Passwords are hashed before storage. This endpoint is intended for
    self-service registration and therefore always assigns the `member`
    role to new accounts.

    Args:
        payload: RegisterRequest Pydantic model with fields: username, email,
            password. Validation is applied by the schema.
        db: AsyncSession provided by the `get_db` dependency.

    Returns:
        UserOut: The newly created user's public representation (excludes
            sensitive fields such as the hashed password).

    Raises:
        fastapi.HTTPException: 409 Conflict when the username or email is
            already taken.
        fastapi.HTTPException: 422 Unprocessable Entity when the payload
            fails Pydantic validation (e.g. invalid email, short password).

    Example (httpx):
        async with AsyncClient(base_url="http://localhost:8000") as ac:
            resp = await ac.post(
                "/api/auth/register",
                json={"username": "newuser", "email": "n@example.com", "password": "s3cret"},
            )

    Notes:
        - Registration assigns the `member` role by design; an owner must be
          created manually or by separate administrative tooling.
        - The endpoint does not automatically issue a token; clients should
          call the login endpoint after a successful registration if they
          require an access token.
    """
    # Check for duplicate username or email
    result = await db.execute(
        select(User).where(
            or_(User.username == payload.username, User.email == payload.email)
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        if existing.username == payload.username:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already taken",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    user = User(
        username=payload.username,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=UserRole.member,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    logger.info("New user registered: id=%d username=%r", user.id, user.username)
    return user
