from fastapi.testclient import TestClient

from starlette.datastructures import State

from datetime import datetime

import pytest

from system_monitor import storage, api
from system_monitor.monitor import SystemMetrics
from system_monitor.alerts import AlertState, AlertStatus


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    db_file = data_dir / "metrics.db"

    monkeypatch.setattr(storage, "DATA_DIR", data_dir)
    monkeypatch.setattr(storage, "DB_FILE", db_file)

    storage.init_storage()

    return db_file


@pytest.fixture
def make_metrics():
    def _make_metrics(**overrides):
        values = {
            "timestamp": datetime.now(),
            "cpu": 45.0,
            "cpu_temperature": 55.0,
            "memory": 60.0,
            "disk": 70.0,
            "gpu_usage": 30.0,
            "gpu_temperature": 50.0,
            "gpu_memory_used": 2048.0,
            "gpu_memory_total": 6144.0,
            "download_rate": 1024.0,
            "upload_rate": 512.0,
        }

        values.update(overrides)

        return SystemMetrics(**values)

    return _make_metrics


@pytest.fixture
def client(temp_db, monkeypatch):
    monkeypatch.setattr(api, "latest_metrics", None)

    monkeypatch.setattr(
        api,
        "latest_alerts",
        AlertStatus(
            cpu=False,
            temperature=False,
            ram=False,
            disk=False,
        ),
    )

    monkeypatch.setattr(api, "cpu_alert", AlertState())
    monkeypatch.setattr(api, "temperature_alert", AlertState())
    monkeypatch.setattr(api, "ram_alert", AlertState())
    monkeypatch.setattr(api, "disk_alert", AlertState())

    monkeypatch.setattr(api.app, "state", State())

    def unexpected_sampling():
        pytest.fail("Unexpected live hardware sampling")

    monkeypatch.setattr(
        api,
        "get_system_metrics",
        unexpected_sampling,
    )

    test_client = TestClient(api.app)

    try:
        yield test_client
    finally:
        test_client.close()