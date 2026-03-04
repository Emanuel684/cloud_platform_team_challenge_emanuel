"""
Authentication utilities: password hashing and JWT token handling.

Uses bcrypt directly instead of passlib — passlib is unmaintained and
incompatible with bcrypt >= 4.1.
"""

from datetime import datetime, timedelta, timezone

import bcrypt
from jose import jwt

from src.config import settings


def hash_password(plain: str) -> str:
    """Hash a plaintext password using bcrypt.

    Generates a salted bcrypt hash suitable for safe storage in the database.
    The salt and work factor are chosen by ``bcrypt.gensalt()`` (defaults are
    secure for typical applications).

    Args:
        plain: The plaintext password to hash.

    Returns:
        The bcrypt hashed password string (UTF-8 decoded) that should be
        stored in the user's record (e.g. in `users.hashed_password`).

    Raises:
        TypeError: If the provided ``plain`` is not a string.
        ValueError: If the provided ``plain`` is an empty string.

    Example:
        >>> hashed = hash_password('myS3cret!')
        >>> hashed.startswith('$2b$')
    """
    if not isinstance(plain, str):
        raise TypeError("password must be a string")
    if plain == "":
        raise ValueError("password must not be empty")
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash.

    Compares a plaintext password with a previously generated bcrypt hash and
    returns True when they match. Uses ``bcrypt.checkpw`` which safely
    performs the comparison in constant time to avoid timing attacks.

    Args:
        plain: The plaintext password to verify.
        hashed: The stored bcrypt hash string to verify against.

    Returns:
        True if the plaintext password matches the hash, otherwise False.

    Raises:
        TypeError: If the provided arguments are not strings.
        ValueError: If either argument is an empty string.

    Example:
        >>> verify_password('myS3cret!', hashed)
        True
    """
    if not isinstance(plain, str) or not isinstance(hashed, str):
        raise TypeError("plain and hashed must be strings")
    if plain == "" or hashed == "":
        raise ValueError("plain and hashed must not be empty")
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_access_token(subject: str | int, role: str) -> str:
    """Create a signed JWT access token for a user.

    Generates a JSON Web Token (JWT) containing the subject (user id), the
    user's role, and an expiration time. The token is signed using the
    application's SECRET_KEY and the configured algorithm in
    `src.config.settings`.

    Args:
        subject: The identifier for the token subject (typically the user's
            primary key). It will be cast to `str` and stored in the `sub`
            claim.
        role: A short string representing the user's role (for example
            "owner" or "member"). Stored in the `role` claim.

    Returns:
        A URL-safe JWT string suitable for use in an `Authorization: Bearer`
        header.

    Raises:
        jose.JWTError: If encoding fails due to an invalid key/algorithm or
            other JWT-related error raised by the underlying library.

    Example:
        >>> token = create_access_token(subject=123, role="member")
        >>> headers = {"Authorization": f"Bearer {token}"}
    """
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {
        "sub": str(subject),
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token.

    This function wraps `jose.jwt.decode` and returns the token payload if the
    token is valid. It intentionally does not catch the underlying
    :class:`jose.JWTError` so callers (e.g. dependency functions) can handle
    authentication failures consistently.

    Args:
        token: A JWT access token as a string (the value sent in the
            Authorization: Bearer <token> header).

    Returns:
        A dict with the decoded JWT payload (for example, containing the
        "sub" (user id), "role", and "exp" claims).

    Raises:
        jose.JWTError: If the token is invalid, expired, malformed, or the
            signature verification fails.

    Example:
        >>> payload = decode_access_token(token)
        >>> user_id = payload.get("sub")
    """
    return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
