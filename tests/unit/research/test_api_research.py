from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from research_fakes import NOW, FakeResearch, FakeText, factory
from sqlalchemy import Engine

from creatorstudio_api.main import create_app
from creatorstudio_core.config import Settings
from creatorstudio_providers.store import UsageLedger
from creatorstudio_worker.handlers.research import (
    ResearchInsightsHandler,
    ResearchYouTubeHandler,
)
from creatorstudio_worker.main import Worker


@pytest.fixture
def ready(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"youtube_api_key": SecretStr("AIza-test"), "allow_external_providers": True}
    )


def client_for(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


@pytest.fixture
def client(ready: Settings, migrated_engine: Engine) -> Iterator[TestClient]:
    with client_for(ready) as c:
        yield c


@pytest.fixture
def project(client: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = client.post(
        "/projects", json={"title": "Compost", "language": "ta"}
    ).json()
    return body


def run_worker(settings: Settings, engine: Engine, text: FakeText | None = None) -> None:
    text = text or FakeText()
    handlers = {
        "research.youtube": ResearchYouTubeHandler(
            factory(FakeResearch()), factory(text), clock=lambda: NOW
        ),
        "research.insights": ResearchInsightsHandler(factory(text)),
    }
    Worker(settings, engine=engine, handlers=handlers).run(max_iterations=1)


def test_status_reports_configuration_and_quota(
    settings: Settings, ready: Settings, migrated_engine: Engine
) -> None:
    with client_for(settings) as c:
        body = c.get("/research/status").json()
    assert body["youtube"] == "not_configured"
    assert "CS_YOUTUBE_API_KEY" in body["youtube_message"]
    assert body["text"] == "local"
    UsageLedger(migrated_engine).reserve("youtube", 101, limit=10_000)
    with client_for(ready) as c:
        body = c.get("/research/status").json()
    assert (body["youtube"], body["quota_used_today"], body["quota_limit"]) == (
        "ready",
        101,
        10_000,
    )
    assert body["search_cost"] == 101
    assert "AIza" not in str(body)


def test_start_refused_when_youtube_disabled(settings: Settings, migrated_engine: Engine) -> None:
    keyed = settings.model_copy(update={"youtube_api_key": SecretStr("k")})
    with client_for(keyed) as c:
        pid = c.post("/projects", json={"title": "T"}).json()["id"]
        response = c.post(f"/projects/{pid}/research", json={"query": "cats"})
    assert response.status_code == 409
    assert "CS_ALLOW_EXTERNAL_PROVIDERS" in response.json()["detail"]


def test_start_validates_and_404s(client: TestClient, project: dict[str, Any]) -> None:
    assert (
        client.post(f"/projects/{project['id']}/research", json={"query": "x"}).status_code == 422
    )
    missing = "00000000-0000-4000-8000-000000000000"
    assert client.post(f"/projects/{missing}/research", json={"query": "cats"}).status_code == 404
    assert client.get(f"/projects/{missing}/research").status_code == 404


def test_research_end_to_end_with_worker(
    client: TestClient, project: dict[str, Any], ready: Settings, migrated_engine: Engine
) -> None:
    started = client.post(f"/projects/{project['id']}/research", json={"query": " compost "})
    assert started.status_code == 202
    job = started.json()
    assert job["payload"]["insights_language"] == "ta"  # from the project
    assert job["payload"]["relevance_language"] == "ta"
    again = client.post(f"/projects/{project['id']}/research", json={"query": "compost"})
    assert again.json()["id"] == job["id"]  # same active request -> same job

    listed = client.get(f"/projects/{project['id']}/research").json()["items"]
    assert [(r["id"], r["state"], r["result"]) for r in listed] == [(job["id"], "queued", None)]

    run_worker(ready, migrated_engine)
    [report] = client.get(f"/projects/{project['id']}/research").json()["items"]
    assert report["state"] == "succeeded"
    assert len(report["result"]["videos"]) == 3
    assert report["result"]["quota_units"] == 101
    assert len(report["insights"]["ideas"]) == 3
    assert report["insights_model"] == "fake-1.5b"
    assert report["insights_job"] is None


def test_regenerate_insights_replaces_latest(
    client: TestClient, project: dict[str, Any], ready: Settings, migrated_engine: Engine
) -> None:
    job = client.post(f"/projects/{project['id']}/research", json={"query": "compost"}).json()
    early = client.post(f"/research/{job['id']}/insights")
    assert early.status_code == 409  # not finished yet
    run_worker(ready, migrated_engine)

    regen = client.post(f"/research/{job['id']}/insights")
    assert regen.status_code == 202
    assert regen.json()["type"] == "research.insights"
    [report] = client.get(f"/projects/{project['id']}/research").json()["items"]
    assert report["insights_job"]["state"] == "queued"

    newer = FakeText(
        '{"summary": "A completely new summary of the topic.", "common_angles": ["a", "b"], '
        '"gaps": ["c"], "ideas": ['
        + ",".join(
            '{"title": "New idea", "hook": "New hook here", "angle": "new angle"}' for _ in range(3)
        )
        + "]}"
    )
    run_worker(ready, migrated_engine, newer)
    [report] = client.get(f"/projects/{project['id']}/research").json()["items"]
    assert report["insights_job"]["state"] == "succeeded"
    assert report["insights"]["summary"].startswith("A completely new")


def test_regenerate_unknown_run(client: TestClient) -> None:
    missing = "00000000-0000-4000-8000-000000000000"
    assert client.post(f"/research/{missing}/insights").status_code == 404
