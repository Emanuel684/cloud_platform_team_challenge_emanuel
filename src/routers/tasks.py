"""
Tasks router — full CRUD with role-based access control.

Permission rules:
  - owner role: can see ALL tasks, create/edit/delete any task.
  - member role: can only see tasks they created or are assigned to;
                 can create tasks; can edit/delete only tasks they created.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db import get_db
from src.dependencies import get_current_user
from src.models import Task, TaskMember, TaskStatus, User, UserRole
from src.schemas import AssignedUser, PaginatedTasksOut, TaskCreate, TaskOut, TaskUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _task_to_out(task: Task) -> TaskOut:
    """Convert a Task ORM instance to the API response model `TaskOut`.

    This helper resolves task membership relationships into a list of
    `AssignedUser` items and returns a Pydantic `TaskOut` instance that is
    safe to serialize in API responses.

    Args:
        task: The SQLAlchemy `Task` instance loaded with related members.

    Returns:
        TaskOut: A Pydantic model representing the task and its metadata.

    Example:
        >>> out = _task_to_out(task)
        >>> out.id == task.id
    """
    assigned = [
        AssignedUser(id=m.user.id, username=m.user.username) for m in task.members
    ]
    return TaskOut(
        id=task.id,
        title=task.title,
        description=task.description,
        status=task.status,
        due_date=task.due_date,
        creator_id=task.creator_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
        assigned_users=assigned,
    )


async def _get_task_or_404(task_id: int, db: AsyncSession) -> Task:
    """Fetch a task by id, raising 404 if it does not exist.

    Performs a database query that eagerly loads task membership and user
    relationships so callers receive a fully-populated object for further
    permission checks or serialization.

    Args:
        task_id: Integer primary key of the task to fetch.
        db: AsyncSession used to run the query.

    Returns:
        Task: The requested Task ORM instance.

    Raises:
        fastapi.HTTPException: 404 Not Found when the task cannot be found.
    """
    result = await db.execute(
        select(Task)
        .options(selectinload(Task.members).selectinload(TaskMember.user))
        .where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Task not found"
        )
    return task


def _check_task_access(task: Task, user: User) -> None:
    """Enforce read access rules for a task.

    Owners have unrestricted access. Members may access a task only when
    they are the creator or have been assigned to it.

    Args:
        task: The Task being accessed.
        user: The authenticated User performing the request.

    Raises:
        fastapi.HTTPException: 403 Forbidden when access is denied.
    """
    if user.role == UserRole.owner:
        return
    is_assigned = any(m.user_id == user.id for m in task.members)
    if task.creator_id != user.id and not is_assigned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
        )


def _check_task_edit(task: Task, user: User) -> None:
    """Enforce edit/delete permission rules for a task.

    Owners may modify any task. Members may modify only tasks they created.

    Args:
        task: The Task being modified.
        user: The authenticated User attempting the modification.

    Raises:
        fastapi.HTTPException: 403 Forbidden when the user is not allowed to
            edit or delete the given task.
    """
    if user.role == UserRole.owner:
        return
    if task.creator_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the task creator or an owner can modify this task",
        )


# List


@router.get("", response_model=PaginatedTasksOut)
async def list_tasks(
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedTasksOut:
    """List tasks with optional filtering and pagination.

    Exposes the task listing endpoint. Behavior is role-aware: owners see all
    tasks while members see only tasks they created or are assigned to.

    Args:
        status_filter: Optional TaskStatus to filter by (query param `status`).
        search: Optional case-insensitive substring search applied to titles.
        page: One-based page number to return.
        page_size: Number of items per page (maximum enforced by the query).
        current_user: The authenticated user (provided by dependency).
        db: AsyncSession for DB operations.

    Returns:
        PaginatedTasksOut: A page of TaskOut items and metadata describing
            whether additional pages exist.

    Notes:
        - Uses a limit+1 fetch strategy to determine whether a next page
          exists without running a COUNT(*) query.
    """
    query = select(Task).options(
        selectinload(Task.members).selectinload(TaskMember.user)
    )

    if current_user.role != UserRole.owner:
        assigned_subq = select(TaskMember.task_id).where(
            TaskMember.user_id == current_user.id
        )
        query = query.where(
            or_(Task.creator_id == current_user.id, Task.id.in_(assigned_subq))
        )

    if status_filter:
        query = query.where(Task.status == status_filter)

    if search:
        query = query.where(Task.title.ilike(f"%{search}%"))

    offset = (page - 1) * page_size
    query = query.order_by(Task.created_at.desc()).offset(offset).limit(page_size + 1)

    result = await db.execute(query)
    rows = result.scalars().all()

    has_next = len(rows) > page_size
    items = [_task_to_out(t) for t in rows[:page_size]]

    return PaginatedTasksOut(
        items=items,
        page=page,
        page_size=page_size,
        has_next=has_next,
    )


# Create ────────────────────────────────────────────────────────────────────


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    """Create a new task and optionally assign users to it.

    The endpoint creates the Task record, validates any provided
    `assigned_user_ids` exist, and persists TaskMember rows for assignments.

    Args:
        payload: TaskCreate payload containing title, description, status,
            due_date and assigned_user_ids.
        current_user: The authenticated user that will be set as the creator.
        db: AsyncSession used for DB operations.

    Returns:
        TaskOut: The created task with resolved assigned users.

    Raises:
        fastapi.HTTPException: 422 Unprocessable Entity when any referenced
            assigned user id does not exist.
    """
    task = Task(
        title=payload.title,
        description=payload.description,
        status=payload.status,
        due_date=payload.due_date,
        creator_id=current_user.id,
    )
    db.add(task)
    await db.flush()  # get task.id before adding members

    for user_id in set(payload.assigned_user_ids):
        # validate user exists
        u = await db.get(User, user_id)
        if not u:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"User with id={user_id} not found",
            )
        db.add(TaskMember(task_id=task.id, user_id=user_id))

    await db.commit()

    # Re-fetch with relationships
    task = await _get_task_or_404(task.id, db)
    logger.info("Task id=%d created by user id=%d", task.id, current_user.id)
    return _task_to_out(task)


# Read ─


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    """Retrieve a single task by id, enforcing access control.

    Args:
        task_id: The id of the requested task.
        current_user: The authenticated user used for permission checks.
        db: AsyncSession for DB access.

    Returns:
        TaskOut: The requested task.

    Raises:
        fastapi.HTTPException: 404 Not Found when the task does not exist.
        fastapi.HTTPException: 403 Forbidden when the user is not allowed to
            view the task.
    """
    task = await _get_task_or_404(task_id, db)
    _check_task_access(task, current_user)
    return _task_to_out(task)


# Update ────────────────────────────────────────────────────────────────────


@router.put("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    """Update an existing task's fields and assignments.

    Supports partial updates: only fields present in the payload will be
    applied. When `assigned_user_ids` is provided it replaces the existing
    assignment set.

    Args:
        task_id: The id of the task to update.
        payload: TaskUpdate payload with optional fields.
        current_user: Authenticated user performing the update.
        db: AsyncSession for DB operations.

    Returns:
        TaskOut: The updated task with assignments resolved.

    Raises:
        fastapi.HTTPException: 403 Forbidden when the user is not allowed to
            edit the task.
        fastapi.HTTPException: 422 Unprocessable Entity when any assigned
            user id does not exist.
    """
    task = await _get_task_or_404(task_id, db)
    _check_task_edit(task, current_user)

    if payload.title is not None:
        task.title = payload.title
    if payload.description is not None:
        task.description = payload.description
    if payload.status is not None:
        task.status = payload.status
    if payload.due_date is not None:
        task.due_date = payload.due_date

    # Sync assigned members if provided
    if payload.assigned_user_ids is not None:
        # Remove existing members not in the new list
        existing_user_ids = {m.user_id for m in task.members}
        new_user_ids = set(payload.assigned_user_ids)

        to_remove = existing_user_ids - new_user_ids
        for m in list(task.members):
            if m.user_id in to_remove:
                await db.delete(m)

        to_add = new_user_ids - existing_user_ids
        for user_id in to_add:
            u = await db.get(User, user_id)
            if not u:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"User with id={user_id} not found",
                )
            db.add(TaskMember(task_id=task.id, user_id=user_id))

    await db.commit()
    task = await _get_task_or_404(task_id, db)
    logger.info("Task id=%d updated by user id=%d", task.id, current_user.id)
    return _task_to_out(task)


# Delete ────────────────────────────────────────────────────────────────────


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a task if the user has permission.

    Args:
        task_id: The id of the task to delete.
        current_user: Authenticated user performing the deletion.
        db: AsyncSession used for DB operations.

    Returns:
        None: On success the endpoint returns HTTP 204 No Content.

    Raises:
        fastapi.HTTPException: 404 Not Found when the task does not exist.
        fastapi.HTTPException: 403 Forbidden when the user is not allowed to
            delete the task.
    """
    task = await _get_task_or_404(task_id, db)
    _check_task_edit(task, current_user)
    await db.delete(task)
    await db.commit()
    logger.info("Task id=%d deleted by user id=%d", task_id, current_user.id)
