import asyncio
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import State

from system_monitor import api
from system_monitor.lifecycle import (
    DashboardLifecycle,
    STARTUP_GRACE_PERIOD,
)


@pytest.fixture
def lifecycle(monkeypatch):
    state = State()

    lifecycle = DashboardLifecycle(
        started_at=0.0
    )

    state.dashboard_lifecycle = lifecycle

    monkeypatch.setattr(api.app, "state", state)

    return lifecycle


@pytest.fixture
def client(lifecycle):
    return TestClient(api.app)


def test_heartbeat_endpoint(client, lifecycle):
    response = client.post(
        "/dashboard/heartbeat",
        json={"client_id": "tab-1"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "tab-1" in lifecycle.clients
    assert lifecycle.has_connected is True


def test_disconnect_endpoint(client, lifecycle):
    client.post(
        "/dashboard/heartbeat",
        json={"client_id": "tab-1"},
    )

    response = client.post(
        "/dashboard/disconnect",
        json={"client_id": "tab-1"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert lifecycle.clients == {}
    assert lifecycle.empty_since is not None


def test_disconnect_preserves_other_clients(
    client,
    lifecycle,
):
    for client_id in ("tab-1", "tab-2"):
        client.post(
            "/dashboard/heartbeat",
            json={"client_id": client_id},
        )

    client.post(
        "/dashboard/disconnect",
        json={"client_id": "tab-1"},
    )

    assert "tab-1" not in lifecycle.clients
    assert "tab-2" in lifecycle.clients
    assert lifecycle.empty_since is None


@pytest.mark.parametrize(
    "endpoint",
    [
        "/dashboard/heartbeat",
        "/dashboard/disconnect",
    ],
)
def test_missing_client_id(client, endpoint):
    response = client.post(
        endpoint,
        json={},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "endpoint",
    [
        "/dashboard/heartbeat",
        "/dashboard/disconnect",
    ],
)
def test_lifecycle_disabled(monkeypatch, endpoint):
    monkeypatch.setattr(api.app, "state", State())

    client = TestClient(api.app)

    response = client.post(
        endpoint,
        json={"client_id": "tab-1"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_watchdog_triggers_shutdown(monkeypatch):
    callback = Mock()
    state = State()

    async def run_watchdog():
        now = asyncio.get_running_loop().time()

        state.dashboard_lifecycle = DashboardLifecycle(
            started_at=now - STARTUP_GRACE_PERIOD - 1
        )

        state.shutdown_callback = callback

        await api.watch_dashboard(api.app)

    monkeypatch.setattr(api.app, "state", state)

    asyncio.run(run_watchdog())

    callback.assert_called_once_with()


def test_watchdog_without_shutdown_callback(
    monkeypatch,
):
    state = State()

    async def run_watchdog():
        now = asyncio.get_running_loop().time()

        state.dashboard_lifecycle = DashboardLifecycle(
            started_at=now - STARTUP_GRACE_PERIOD - 1
        )

        await api.watch_dashboard(api.app)

    monkeypatch.setattr(api.app, "state", state)

    asyncio.run(run_watchdog())