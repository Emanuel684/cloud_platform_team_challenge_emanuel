"""
Users router — allows listing users (for task assignment UI).
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.dependencies import get_current_user
from src.models import User
from src.schemas import UserOut

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user's profile.

    A simple endpoint that exposes the authenticated user's public profile.
    This is commonly used by frontends to bootstrap the current session and to
    display user info (username, role, created_at, etc.). The function
    depends on ``get_current_user`` which performs token validation and loads
    the user from the database.

    Args:
        current_user: The authenticated User provided by the
            ``get_current_user`` dependency.

    Returns:
        UserOut: A Pydantic model containing the user's public fields. The
            hashed password and other sensitive data are intentionally
            excluded.

    Example:
        GET /api/users/me
        Response: {"id": 1, "username": "admin", "email": "admin@...", ...}
    """
    return UserOut.model_validate(current_user)


@router.get("", response_model=list[UserOut])
async def list_users(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserOut]:
    """List all active users for task assignment UI.

    Returns a list of active users intended for client-side task assignment
    controls. Only active users are returned and the list is ordered by
    username. The endpoint requires authentication; callers must provide a
    valid bearer token.

    Args:
        current_user: The authenticated user (provided by dependency). The
            value is unused in the function body but ensures the route is
            protected.
        db: AsyncSession provided by the ``get_db`` dependency.

    Returns:
        list[UserOut]: A list of `UserOut` models representing active users.

    Notes:
        - This endpoint is intentionally lightweight and does not perform
          pagination. If the user base grows large, consider adding pagination
          or a search filter.

    Example:
        GET /api/users
        Response: [{"id":2, "username":"alice", "email":"alice@..."}, ...]
    """
    result = await db.execute(
        select(User).where(User.is_active == True).order_by(User.username)
    )
    users = result.scalars().all()
    return [UserOut.model_validate(u) for u in users]
