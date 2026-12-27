from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from system_monitor import api, storage
from system_monitor.alerts import AlertStatus


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_current_metrics_returns_cached_metrics(
    client, make_metrics, monkeypatch
):
    metrics = make_metrics()

    monkeypatch.setattr(api, "latest_metrics", metrics)

    response = client.get("/metrics/current")

    assert response.status_code == 200

    assert response.json() == {
        "timestamp": metrics.timestamp.isoformat(),
        "cpu_percent": metrics.cpu,
        "cpu_temperature": metrics.cpu_temperature,
        "memory_percent": metrics.memory,
        "disk_percent": metrics.disk,
        "download_rate": metrics.download_rate,
        "upload_rate": metrics.upload_rate,
        "gpu_usage": metrics.gpu_usage,
        "gpu_temperature": metrics.gpu_temperature,
        "gpu_memory_used": metrics.gpu_memory_used,
        "gpu_memory_total": metrics.gpu_memory_total,
    }


def test_current_metrics_fallback(
    client, make_metrics, monkeypatch
):
    metrics = make_metrics(cpu=75.0)

    mock_sampler = Mock(return_value=metrics)

    monkeypatch.setattr(
        api,
        "get_system_metrics",
        mock_sampler,
    )

    response = client.get("/metrics/current")

    assert response.status_code == 200
    assert response.json()["cpu_percent"] == 75.0

    mock_sampler.assert_called_once_with()


def test_current_metrics_missing_hardware_data(
    client, make_metrics, monkeypatch
):
    metrics = make_metrics(
        cpu_temperature=None,
        gpu_usage=None,
        gpu_temperature=None,
        gpu_memory_used=None,
        gpu_memory_total=None,
    )

    monkeypatch.setattr(api, "latest_metrics", metrics)

    response = client.get("/metrics/current")

    assert response.status_code == 200

    data = response.json()

    assert data["cpu_temperature"] is None
    assert data["gpu_usage"] is None
    assert data["gpu_temperature"] is None
    assert data["gpu_memory_used"] is None
    assert data["gpu_memory_total"] is None


def test_recent_metrics_endpoint(client, make_metrics):
    now = datetime.now()

    for i in range(5):
        storage.save_metrics(
            make_metrics(
                timestamp=now - timedelta(minutes=5 - i),
                cpu=float(i * 10),
            )
        )

    response = client.get(
        "/metrics/recent",
        params={"limit": 2},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["cpu_percent"] == 30.0
    assert data[1]["cpu_percent"] == 40.0


def test_recent_metrics_empty_database(client):
    response = client.get("/metrics/recent")

    assert response.status_code == 200
    assert response.json() == []


def test_history_endpoint(client, make_metrics):
    now = datetime.now()

    storage.save_metrics(
        make_metrics(
            timestamp=now - timedelta(minutes=20),
            cpu=10.0,
        )
    )

    storage.save_metrics(
        make_metrics(
            timestamp=now - timedelta(minutes=2),
            cpu=50.0,
        )
    )

    storage.save_metrics(
        make_metrics(
            timestamp=now,
            cpu=70.0,
        )
    )

    response = client.get(
        "/metrics/history",
        params={"minutes": 5},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["cpu_percent"] == 50.0
    assert data[1]["cpu_percent"] == 70.0


def test_history_empty_database(client):
    response = client.get("/metrics/history")

    assert response.status_code == 200
    assert response.json() == []


def test_summary_endpoint(client, make_metrics):
    storage.save_metrics(
        make_metrics(
            cpu=20.0,
            cpu_temperature=40.0,
            memory=50.0,
            disk=60.0,
        )
    )

    storage.save_metrics(
        make_metrics(
            cpu=60.0,
            cpu_temperature=60.0,
            memory=70.0,
            disk=80.0,
        )
    )

    response = client.get("/metrics/summary")

    assert response.status_code == 200

    assert response.json() == pytest.approx({
        "avg_cpu": 40.0,
        "avg_cpu_temperature": 50.0,
        "avg_memory": 60.0,
        "avg_disk": 70.0,
    })


def test_summary_empty_database(client):
    response = client.get("/metrics/summary")

    assert response.status_code == 200

    assert response.json() == {
        "avg_cpu": 0.0,
        "avg_cpu_temperature": 0.0,
        "avg_memory": 0.0,
        "avg_disk": 0.0,
    }


def test_alerts_default_state(client):
    response = client.get("/alerts")

    assert response.status_code == 200

    assert response.json() == {
        "cpu": False,
        "temperature": False,
        "ram": False,
        "disk": False,
    }


def test_alerts_active_state(client, monkeypatch):
    monkeypatch.setattr(
        api,
        "latest_alerts",
        AlertStatus(
            cpu=True,
            temperature=False,
            ram=True,
            disk=False,
        ),
    )

    response = client.get("/alerts")

    assert response.status_code == 200

    assert response.json() == {
        "cpu": True,
        "temperature": False,
        "ram": True,
        "disk": False,
    }


@pytest.mark.parametrize(
    "endpoint, parameter",
    [
        ("/metrics/recent", "limit"),
        ("/metrics/history", "minutes"),
    ],
)
def test_invalid_query_parameter(
    client, endpoint, parameter
):
    response = client.get(
        endpoint,
        params={parameter: "invalid"},
    )

    assert response.status_code == 422


def test_shutdown_without_callback(client):
    response = client.post("/shutdown")

    assert response.status_code == 200
    assert response.json() == {
        "status": "shutting down"
    }


def test_shutdown_calls_callback(client):
    callback = Mock()

    api.app.state.shutdown_callback = callback

    response = client.post("/shutdown")

    assert response.status_code == 200
    assert response.json() == {
        "status": "shutting down"
    }

    callback.assert_called_once_with()


def test_frontend_build_missing(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        api,
        "FRONTEND_DIST",
        tmp_path / "missing",
    )

    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "error": "Frontend build not found"
    }


def test_frontend_serves_index(
    client, tmp_path, monkeypatch
):
    index_file = tmp_path / "index.html"

    html = "<html><body>System Monitor</body></html>"

    index_file.write_text(html, encoding="utf-8")

    monkeypatch.setattr(
        api,
        "FRONTEND_DIST",
        tmp_path,
    )

    response = client.get("/")

    assert response.status_code == 200
    assert response.text == html
    assert response.headers["content-type"].startswith(
        "text/html"
    )