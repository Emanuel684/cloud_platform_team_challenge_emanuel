"""
Pydantic schemas for request/response validation.

This module defines the request and response models used by the API. Each
schema includes lightweight validation and helpful field-level checks so that
route handlers receive normalized and well-typed data.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator

from src.models import TaskStatus, UserRole


# Auth


class LoginRequest(BaseModel):
    """Payload for user login.

    Fields:
        username: User's username.
        password: Plaintext password.

    This schema is a convenience representation for documentation and testing.
    The real login endpoint uses OAuth2 form data (OAuth2PasswordRequestForm).
    """

    username: str
    password: str


class RegisterRequest(BaseModel):
    """Payload for user self-registration.

    Fields:
        username: Desired unique username (min length 3).
        email: Valid email address.
        password: Plaintext password (min length 6).

    Validation:
        - `username` is stripped and must be non-empty and at least 3
          characters long.
        - `password` must be at least 6 characters long.

    Example:
        {
            "username": "jdoe",
            "email": "jdoe@example.com",
            "password": "s3cr3tpass",
        }
    """

    username: str
    email: EmailStr
    password: str

    @field_validator("username")
    @classmethod
    def username_not_empty(cls, v: str) -> str:
        """Ensure username is not empty and has a minimal length.

        Args:
            v: Raw username string from the request.

        Returns:
            The normalized (stripped) username.

        Raises:
            ValueError: When the username is empty after stripping or too
                short (less than 3 characters).
        """
        v = v.strip()
        if not v:
            raise ValueError("username must not be empty")
        if len(v) < 3:
            raise ValueError("username must be at least 3 characters")
        return v

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        """Basic password strength validation.

        Args:
            v: Raw plaintext password.

        Returns:
            The original password (no normalization performed).

        Raises:
            ValueError: When the password is shorter than 6 characters.
        """
        if len(v) < 6:
            raise ValueError("password must be at least 6 characters")
        return v


class TokenResponse(BaseModel):
    """Response model for authentication tokens.

    Fields:
        access_token: JWT string to be used in Authorization header.
        token_type: Token type, typically "bearer".
    """

    access_token: str
    token_type: str = "bearer"


# User


class UserOut(BaseModel):
    """Public representation of a user returned by the API.

    This model is used for read-only user responses (for example
    `/api/users/me` or user listings). It intentionally excludes the hashed
    password field.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


# Task


class TaskMemberOut(BaseModel):
    """Representation of a task membership (assignment).

    Fields:
        user_id: The numeric id of the assigned user.
        username: The assigned user's username (resolved by the router).
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    username: str  # resolved in router


class TaskCreate(BaseModel):
    """Payload for creating a new task.

    Fields:
        title: Task title (required, non-empty).
        description: Optional longer description.
        status: Initial task status (defaults to Todo).
        due_date: Optional timezone-aware due date.
        assigned_user_ids: List of user ids to assign the task to.

    Validation:
        - `title` must not be empty (validator enforces this and strips the
          value).
    """

    title: str
    description: str | None = None
    status: TaskStatus = TaskStatus.todo
    due_date: datetime | None = None
    assigned_user_ids: list[int] = []

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        """Validate and normalize the task title.

        Args:
            v: Raw title string.

        Returns:
            Normalized title with surrounding whitespace removed.

        Raises:
            ValueError: If the title is empty after stripping.
        """
        if not v.strip():
            raise ValueError("title must not be empty")
        return v.strip()


class TaskUpdate(BaseModel):
    """Payload for updating a task (partial update allowed).

    All fields are optional; only the provided fields will be applied by the
    update handler. Use `assigned_user_ids` with an explicit list to replace
    assignments.
    """

    title: str | None = None
    description: str | None = None
    status: TaskStatus | None = None
    due_date: datetime | None = None
    assigned_user_ids: list[int] | None = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str | None) -> str | None:
        """Validator for the optional `title` field on updates.

        Ensures that when a new title is provided it is not empty after
        trimming whitespace.
        """
        if v is not None and not v.strip():
            raise ValueError("title must not be empty")
        return v.strip() if v else v


class AssignedUser(BaseModel):
    """A compact representation of a user used inside task responses.

    Fields:
        id: User id.
        username: The user's username.
    """

    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


class TaskOut(BaseModel):
    """Complete task representation returned by the API.

    Fields include metadata (creator_id, timestamps), current status,
    optional due date, and a list of assigned users.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: TaskStatus
    due_date: datetime | None
    creator_id: int
    created_at: datetime
    updated_at: datetime
    assigned_users: list[AssignedUser] = []


class PaginatedTasksOut(BaseModel):
    """Paginated response for task listing.

    Provides a small metadata wrapper around a page of TaskOut items. The API
    uses a limit+1 fetch strategy to detect whether a next page exists without
    performing an expensive COUNT(*) query.

    Fields:
        items: The list of tasks for the current page.
        page: Current one-based page number.
        page_size: Number of items requested per page.
        has_next: True when more items exist after this page.
    """

    items: list[TaskOut]
    page: int
    page_size: int
    has_next: bool
