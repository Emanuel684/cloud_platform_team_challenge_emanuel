from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""

    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency that yields an async SQLAlchemy session.

    This dependency provides a scoped AsyncSession for request handlers. It
    creates an async session from the module-level session factory
    ``AsyncSessionLocal``, yields it to the caller, and ensures the session is
    closed when the request completes (the context manager calls ``close()``).

    Usage:
        from fastapi import Depends
        from src.db import get_db
        from sqlalchemy.ext.asyncio import AsyncSession

        async def handler(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(...))
            ...

    Returns:
        AsyncSession: an active asynchronous SQLAlchemy session instance. Use
        it for all database operations within the request scope.

    Notes:
        - The session is produced by ``AsyncSessionLocal`` configured with
          ``expire_on_commit=False`` so ORM objects remain usable after
          commits during the request lifecycle.
        - Any exceptions raised while using the session will propagate to the
          caller; the context manager still guarantees the session is closed.
        - Do NOT use this dependency for long-running background tasks —
          instead create and manage a dedicated session for those tasks.
    """
    async with AsyncSessionLocal() as session:
        yield session
