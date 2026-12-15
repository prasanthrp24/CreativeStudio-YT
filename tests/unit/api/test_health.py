import shutil
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from creatorstudio_api.main import create_app
from creatorstudio_core import __version__
from creatorstudio_core.config import Settings
from creatorstudio_core.db import migrate


@pytest.fixture
def client(settings: Settings, migrated_engine: Engine) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "api",
        "version": __version__,
        "environment": "test",
        "workspace_writable": True,
        "database": "ok",
    }


def test_startup_creates_workspace(client: TestClient, settings: Settings) -> None:
    assert (settings.workspace_dir / "projects").is_dir()
    assert (settings.workspace_dir / ".runtime").is_dir()


def test_health_degraded_when_workspace_missing(client: TestClient, settings: Settings) -> None:
    shutil.rmtree(settings.workspace_dir)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["workspace_writable"] is False


def test_request_id_is_generated(client: TestClient) -> None:
    response = client.get("/health")
    assert len(response.headers["X-Request-ID"]) == 32


def test_valid_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_unsafe_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "bad id; with spaces"})
    assert response.headers["X-Request-ID"] != "bad id; with spaces"


def test_openapi_docs_available(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "CreatorStudio AI API"
    assert "/health" in schema["paths"]


def test_health_degraded_when_database_outdated(
    client: TestClient, migrated_engine: Engine
) -> None:
    migrate.downgrade(migrated_engine, "base")
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["database"] == "outdated"


def test_api_refuses_to_start_without_migrations(settings: Settings) -> None:
    with pytest.raises(migrate.DatabaseNotReadyError), TestClient(create_app(settings)):
        pass
