import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from creatorstudio_api.main import create_app
from creatorstudio_core.config import Settings
from creatorstudio_core.jobs import JobQueue

MISSING = str(uuid.uuid4())


@pytest.fixture
def client(settings: Settings, migrated_engine: Engine) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def project(client: TestClient) -> dict[str, Any]:
    response = client.post("/projects", json={"title": "  My first video  "})
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def test_create_project_defaults(client: TestClient, project: dict[str, Any]) -> None:
    assert project["title"] == "My first video"  # trimmed
    assert (project["language"], project["target_duration_seconds"]) == ("en", 180)
    assert project["status"] == "draft"
    uuid.UUID(project["id"])
    assert project["created_at"].endswith("Z") or "+00:00" in project["created_at"]


def test_create_project_sets_location(client: TestClient) -> None:
    response = client.post("/projects", json={"title": "T", "language": "ta"})
    assert response.headers["Location"] == f"/projects/{response.json()['id']}"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "T", "language": "english"},
        {"title": "T", "target_duration_seconds": 5},
        {"title": "T", "target_duration_seconds": 3601},
        {"title": "T", "unexpected": 1},
    ],
)
def test_create_project_validation(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/projects", json=body).status_code == 422


def test_list_and_get_projects(client: TestClient, project: dict[str, Any]) -> None:
    client.post("/projects", json={"title": "Second"})
    listing = client.get("/projects").json()
    assert [p["title"] for p in listing["items"]] == ["Second", "My first video"]
    assert (
        client.get("/projects", params={"limit": 1, "offset": 1}).json()["items"][0]["id"]
        == project["id"]
    )
    assert client.get(f"/projects/{project['id']}").json() == project
    assert client.get(f"/projects/{MISSING}").status_code == 404
    assert client.get("/projects/not-a-uuid").status_code == 422
    assert client.get("/projects", params={"limit": 500}).status_code == 422


def test_start_render_returns_202_and_job(client: TestClient, project: dict[str, Any]) -> None:
    response = client.post(f"/projects/{project['id']}/render", json={"duration_seconds": 2})
    assert response.status_code == 202
    job = response.json()
    assert response.headers["Location"] == f"/jobs/{job['id']}"
    assert (job["type"], job["state"], job["project_id"]) == (
        "render.sample",
        "queued",
        project["id"],
    )
    assert job["payload"] == {"preset": "sample-720p", "duration_seconds": 2.0}
    assert client.get(f"/jobs/{job['id']}").json() == job


def test_repeated_render_request_returns_same_job(
    client: TestClient, project: dict[str, Any]
) -> None:
    url = f"/projects/{project['id']}/render"
    first = client.post(url, json={}).json()
    second = client.post(url, json={}).json()
    assert first["id"] == second["id"]


@pytest.mark.parametrize(
    "body",
    [
        {"preset": "4k"},
        {"duration_seconds": 0.5},
        {"duration_seconds": 31},
        {"command": "rm -rf /"},
    ],
)
def test_start_render_validation(
    client: TestClient, project: dict[str, Any], body: dict[str, Any]
) -> None:
    assert client.post(f"/projects/{project['id']}/render", json=body).status_code == 422


def test_start_render_unknown_project(client: TestClient) -> None:
    assert client.post(f"/projects/{MISSING}/render", json={}).status_code == 404


def test_get_job_errors(client: TestClient) -> None:
    assert client.get(f"/jobs/{MISSING}").status_code == 404
    assert client.get("/jobs/../etc/passwd").status_code == 404
    assert client.get("/jobs/abc").status_code == 422


def test_cancel_queued_job(client: TestClient, project: dict[str, Any]) -> None:
    job = client.post(f"/projects/{project['id']}/render", json={}).json()
    response = client.post(f"/jobs/{job['id']}/cancel")
    assert response.status_code == 202
    assert response.json()["state"] == "cancelled"
    again = client.post(f"/jobs/{job['id']}/cancel")
    assert again.status_code == 409
    assert client.post(f"/jobs/{MISSING}/cancel").status_code == 404


def test_cancel_running_job_sets_flag(
    client: TestClient, project: dict[str, Any], migrated_engine: Engine
) -> None:
    job = client.post(f"/projects/{project['id']}/render", json={}).json()
    JobQueue(migrated_engine).claim("worker-test")
    body = client.post(f"/jobs/{job['id']}/cancel").json()
    assert (body["state"], body["cancel_requested"]) == ("running", True)


def test_openapi_lists_new_endpoints(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert {
        "/projects",
        "/projects/{project_id}",
        "/projects/{project_id}/render",
        "/jobs/{job_id}",
        "/jobs/{job_id}/cancel",
    } <= set(paths)
