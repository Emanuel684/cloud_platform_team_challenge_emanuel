"""
FastAPI application entry point.

On startup:
  1. Creates all DB tables (SQLAlchemy DDL).
  2. Seeds two default users if they don't exist:
     - admin / admin123  (role: owner)
     - alice  / alice123 (role: member)
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from src.auth import hash_password
from src.config import settings
from src.db import engine, Base
from src.models import User, UserRole
from src.routers import auth, tasks, users

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Task Manager API",
    description="Production-ready Task Manager with JWT auth and role-based access.",
    version="1.0.0",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(users.router)


# Startup
@app.on_event("startup")
async def on_startup() -> None:
    """Application startup handler.

    This function runs when the FastAPI application starts. It performs
    two responsibilities:

    1. Ensure the database schema exists by creating any missing tables via
       SQLAlchemy metadata DDL.
    2. Seed a small set of default user accounts (for development/testing)
       if they do not already exist in the database. The seeded accounts are
       created with plaintext passwords hashed using the application's
       password hashing utility.

    Returns:
        None

    Raises:
        Any exception raised by the underlying database driver or SQLAlchemy
        (for example connection errors, permission errors, or DDL failures)
        will propagate and cause the application startup to fail.

    Notes:
        - Seeding default users with well-known passwords is convenient for
          local development and automated tests but is insecure for
          production. Override or remove the seeding in production by
          configuring a different startup workflow or using environment
          variables to disable it.
        - This handler uses ``AsyncSessionLocal`` to perform seeding in an
          async context and commits all changes at the end.
    """
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created / verified.")

    # Seed default users
    from src.db import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        seed_users = [
            {
                "username": "admin",
                "email": "admin@taskmanager.local",
                "password": "admin123",
                "role": UserRole.owner,
            },
            {
                "username": "alice",
                "email": "alice@taskmanager.local",
                "password": "alice123",
                "role": UserRole.member,
            },
            {
                "username": "bob",
                "email": "bob@taskmanager.local",
                "password": "bob123",
                "role": UserRole.member,
            },
        ]
        for data in seed_users:
            result = await db.execute(
                select(User).where(User.username == data["username"])
            )
            if not result.scalar_one_or_none():
                db.add(
                    User(
                        username=data["username"],
                        email=data["email"],
                        hashed_password=hash_password(data["password"]),
                        role=data["role"],
                    )
                )
                logger.info(
                    "Seeded user: %s (%s)", data["username"], data["role"].value
                )
        await db.commit()


# Health
@app.get("/health", tags=["health"])
async def health() -> dict:
    """Health check endpoint.

    A lightweight endpoint intended for liveness/readiness checks by
    orchestration systems, load balancers, or uptime monitors. It performs no
    database or external calls and returns a simple status payload.

    Returns:
        dict: A JSON-serializable dictionary with a single key "status" whose
            value is "ok" when the application is running.

    Example:
        >>> GET /health
        {"status": "ok"}
    """
    return {"status": "ok"}


@app.get("/", tags=["health"])
async def root() -> dict:
    """Root endpoint providing basic application metadata.

    Returns a small JSON object describing the service and a pointer to the
    interactive API docs. This is useful as a simple confirmation that the
    web server is reachable and to surface where API documentation is hosted.

    Returns:
        dict: A JSON-serializable dictionary containing a human-friendly
            "message" and a "docs" path for the OpenAPI UI.

    Example:
        >>> GET /
        {"message": "Task Manager API", "docs": "/docs"}
    """
    return {"message": "Task Manager API", "docs": "/docs"}
