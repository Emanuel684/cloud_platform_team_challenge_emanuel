"""
Tests for /api/tasks — CRUD and permission rules.
"""

import pytest
from httpx import AsyncClient


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ── Create ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_task_owner(client: AsyncClient, owner_token: str):
    resp = await client.post(
        "/api/tasks",
        json={"title": "Owner task", "description": "desc"},
        headers=auth(owner_token),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "Owner task"
    assert body["status"] == "todo"


@pytest.mark.asyncio
async def test_create_task_member(client: AsyncClient, member_token: str):
    resp = await client.post(
        "/api/tasks",
        json={"title": "Member task"},
        headers=auth(member_token),
    )
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_create_task_empty_title(client: AsyncClient, owner_token: str):
    resp = await client.post(
        "/api/tasks",
        json={"title": "   "},
        headers=auth(owner_token),
    )
    assert resp.status_code == 422


# ── List ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_owner_sees_all_tasks(
    client: AsyncClient, owner_token: str, member_token: str
):
    # member creates a task
    await client.post(
        "/api/tasks", json={"title": "Member task"}, headers=auth(member_token)
    )
    # owner creates a task
    await client.post(
        "/api/tasks", json={"title": "Owner task"}, headers=auth(owner_token)
    )

    resp = await client.get("/api/tasks", headers=auth(owner_token))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 2


@pytest.mark.asyncio
async def test_member_sees_only_own_tasks(
    client: AsyncClient, owner_token: str, member_token: str
):
    await client.post(
        "/api/tasks", json={"title": "Owner task"}, headers=auth(owner_token)
    )
    await client.post(
        "/api/tasks", json={"title": "Member task"}, headers=auth(member_token)
    )

    resp = await client.get("/api/tasks", headers=auth(member_token))
    assert resp.status_code == 200
    tasks = resp.json()["items"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Member task"


@pytest.mark.asyncio
async def test_filter_by_status(client: AsyncClient, owner_token: str):
    await client.post(
        "/api/tasks",
        json={"title": "Todo task", "status": "todo"},
        headers=auth(owner_token),
    )
    await client.post(
        "/api/tasks",
        json={"title": "Done task", "status": "done"},
        headers=auth(owner_token),
    )

    resp = await client.get("/api/tasks?status=done", headers=auth(owner_token))
    assert resp.status_code == 200
    tasks = resp.json()["items"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Done task"


# ── Read ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_get_task_by_id(client: AsyncClient, owner_token: str):
    create_resp = await client.post(
        "/api/tasks", json={"title": "Specific task"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.get(f"/api/tasks/{task_id}", headers=auth(owner_token))
    assert resp.status_code == 200
    assert resp.json()["id"] == task_id


@pytest.mark.asyncio
async def test_get_task_not_found(client: AsyncClient, owner_token: str):
    resp = await client.get("/api/tasks/99999", headers=auth(owner_token))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_member_cannot_access_others_task(
    client: AsyncClient, owner_token: str, member_token: str, member_user
):
    create_resp = await client.post(
        "/api/tasks", json={"title": "Owner-only task"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.get(f"/api/tasks/{task_id}", headers=auth(member_token))
    assert resp.status_code == 403


# ── Update ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_update_task_status(client: AsyncClient, owner_token: str):
    create_resp = await client.post(
        "/api/tasks", json={"title": "Task to update"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.put(
        f"/api/tasks/{task_id}",
        json={"status": "in_progress"},
        headers=auth(owner_token),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "in_progress"


@pytest.mark.asyncio
async def test_member_cannot_update_others_task(
    client: AsyncClient, owner_token: str, member_token: str
):
    create_resp = await client.post(
        "/api/tasks", json={"title": "Owner task"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.put(
        f"/api/tasks/{task_id}",
        json={"status": "done"},
        headers=auth(member_token),
    )
    assert resp.status_code == 403


# ── Delete ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_task(client: AsyncClient, owner_token: str):
    create_resp = await client.post(
        "/api/tasks", json={"title": "To delete"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.delete(f"/api/tasks/{task_id}", headers=auth(owner_token))
    assert resp.status_code == 204

    resp = await client.get(f"/api/tasks/{task_id}", headers=auth(owner_token))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_member_cannot_delete_others_task(
    client: AsyncClient, owner_token: str, member_token: str
):
    create_resp = await client.post(
        "/api/tasks", json={"title": "Owner task"}, headers=auth(owner_token)
    )
    task_id = create_resp.json()["id"]

    resp = await client.delete(f"/api/tasks/{task_id}", headers=auth(member_token))
    assert resp.status_code == 403


# ── Assignment ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_assign_user_to_task(client: AsyncClient, owner_token: str, member_user):
    create_resp = await client.post(
        "/api/tasks",
        json={"title": "Assigned task", "assigned_user_ids": [member_user.id]},
        headers=auth(owner_token),
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert any(u["id"] == member_user.id for u in body["assigned_users"])


@pytest.mark.asyncio
async def test_assigned_member_can_see_task(
    client: AsyncClient, owner_token: str, member_token: str, member_user
):
    create_resp = await client.post(
        "/api/tasks",
        json={"title": "Assigned to member", "assigned_user_ids": [member_user.id]},
        headers=auth(owner_token),
    )
    task_id = create_resp.json()["id"]

    resp = await client.get(f"/api/tasks/{task_id}", headers=auth(member_token))
    assert resp.status_code == 200


# ── Text Search ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_search_tasks_by_title(client: AsyncClient, owner_token: str):
    await client.post(
        "/api/tasks",
        json={"title": "Deploy to production"},
        headers=auth(owner_token),
    )
    await client.post(
        "/api/tasks",
        json={"title": "Write unit tests"},
        headers=auth(owner_token),
    )
    await client.post(
        "/api/tasks",
        json={"title": "Deploy to staging"},
        headers=auth(owner_token),
    )

    resp = await client.get("/api/tasks?search=deploy", headers=auth(owner_token))
    assert resp.status_code == 200
    tasks = resp.json()["items"]
    assert len(tasks) == 2
    assert all("Deploy" in t["title"] for t in tasks)


@pytest.mark.asyncio
async def test_search_tasks_case_insensitive(client: AsyncClient, owner_token: str):
    await client.post(
        "/api/tasks",
        json={"title": "Fix Critical Bug"},
        headers=auth(owner_token),
    )
    await client.post(
        "/api/tasks",
        json={"title": "Add new feature"},
        headers=auth(owner_token),
    )

    resp = await client.get("/api/tasks?search=CRITICAL", headers=auth(owner_token))
    assert resp.status_code == 200
    tasks = resp.json()["items"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Fix Critical Bug"


@pytest.mark.asyncio
async def test_search_no_results(client: AsyncClient, owner_token: str):
    await client.post(
        "/api/tasks",
        json={"title": "Some task"},
        headers=auth(owner_token),
    )

    resp = await client.get("/api/tasks?search=nonexistent", headers=auth(owner_token))
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 0


@pytest.mark.asyncio
async def test_search_combined_with_status_filter(
    client: AsyncClient, owner_token: str
):
    await client.post(
        "/api/tasks",
        json={"title": "Deploy v1", "status": "done"},
        headers=auth(owner_token),
    )
    await client.post(
        "/api/tasks",
        json={"title": "Deploy v2", "status": "todo"},
        headers=auth(owner_token),    )

    resp = await client.get(
        "/api/tasks?search=deploy&status=done", headers=auth(owner_token)
    )
    assert resp.status_code == 200
    tasks = resp.json()["items"]
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Deploy v1"


# ── Pagination ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_pagination_defaults(client: AsyncClient, owner_token: str):
    """Default page=1, page_size=10. Response includes pagination metadata."""
    await client.post(
        "/api/tasks", json={"title": "Task 1"}, headers=auth(owner_token)
    )

    resp = await client.get("/api/tasks", headers=auth(owner_token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["page_size"] == 10
    assert body["has_next"] is False
    assert len(body["items"]) == 1


@pytest.mark.asyncio
async def test_pagination_has_next_true(client: AsyncClient, owner_token: str):
    """When more items exist than page_size, has_next should be True."""
    for i in range(4):
        await client.post(
            "/api/tasks",
            json={"title": f"Task {i}"},
            headers=auth(owner_token),
        )

    resp = await client.get(
        "/api/tasks?page=1&page_size=3", headers=auth(owner_token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 3
    assert body["has_next"] is True
    assert body["page"] == 1


@pytest.mark.asyncio
async def test_pagination_last_page_has_next_false(
    client: AsyncClient, owner_token: str
):
    """The last page should have has_next=False."""
    for i in range(4):
        await client.post(
            "/api/tasks",
            json={"title": f"Task {i}"},
            headers=auth(owner_token),
        )

    resp = await client.get(
        "/api/tasks?page=2&page_size=3", headers=auth(owner_token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["has_next"] is False
    assert body["page"] == 2


@pytest.mark.asyncio
async def test_pagination_exact_boundary(client: AsyncClient, owner_token: str):
    """When items == page_size exactly, has_next should be False."""
    for i in range(3):
        await client.post(
            "/api/tasks",
            json={"title": f"Task {i}"},
            headers=auth(owner_token),
        )

    resp = await client.get(
        "/api/tasks?page=1&page_size=3", headers=auth(owner_token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 3
    assert body["has_next"] is False


@pytest.mark.asyncio
async def test_pagination_empty_page_beyond_data(
    client: AsyncClient, owner_token: str
):
    """Requesting a page beyond available data returns empty items."""
    await client.post(
        "/api/tasks", json={"title": "Only task"}, headers=auth(owner_token)
    )

    resp = await client.get(
        "/api/tasks?page=5&page_size=10", headers=auth(owner_token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 0
    assert body["has_next"] is False


@pytest.mark.asyncio
async def test_pagination_with_filters(client: AsyncClient, owner_token: str):
    """Pagination works correctly combined with status and search filters."""
    for i in range(5):
        await client.post(
            "/api/tasks",
            json={"title": f"Deploy task {i}", "status": "todo"},
            headers=auth(owner_token),
        )
    await client.post(
        "/api/tasks",
        json={"title": "Unrelated done task", "status": "done"},
        headers=auth(owner_token),
    )

    resp = await client.get(
        "/api/tasks?search=deploy&status=todo&page=1&page_size=3",
        headers=auth(owner_token),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 3
    assert body["has_next"] is True

    resp2 = await client.get(
        "/api/tasks?search=deploy&status=todo&page=2&page_size=3",
        headers=auth(owner_token),
    )
    body2 = resp2.json()
    assert len(body2["items"]) == 2
    assert body2["has_next"] is False
