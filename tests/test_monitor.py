from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from system_monitor import monitor


@pytest.fixture(autouse=True)
def reset_monitor_state(monkeypatch):
    monkeypatch.setattr(
        monitor,
        "_latest_hardware",
        monitor.HardwareMetrics(),
    )

    monkeypatch.setattr(
        monitor,
        "_last_net",
        SimpleNamespace(
            bytes_recv=1000,
            bytes_sent=500,
        ),
    )

    monkeypatch.setattr(
        monitor,
        "_last_net_time",
        100.0,
    )


# basic metrics

def test_cpu_usage(monkeypatch):
    monkeypatch.setattr(
        monitor.psutil,
        "cpu_percent",
        lambda: 45.5,
    )

    assert monitor.get_cpu_usage() == 45.5


def test_memory_usage(monkeypatch):
    monkeypatch.setattr(
        monitor.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(percent=62.5),
    )

    assert monitor.get_memory_usage() == 62.5


@pytest.mark.parametrize(
    "os_name, environment, expected_root",
    [
        ("nt", {"SystemDrive": "C:"}, "C:\\"),
        ("nt", {"SystemDrive": "D:"}, "D:\\"),
        ("nt", {}, "C:\\"),
        ("posix", {}, "/"),
    ],
)
def test_disk_usage(
    monkeypatch,
    os_name,
    environment,
    expected_root,
):
    monkeypatch.setattr(
        monitor,
        "os",
        SimpleNamespace(
            name=os_name,
            environ=environment,
        ),
    )

    disk_usage = Mock(
        return_value=SimpleNamespace(percent=75.0)
    )

    monkeypatch.setattr(
        monitor.psutil,
        "disk_usage",
        disk_usage,
    )

    assert monitor.get_disk_usage() == 75.0

    disk_usage.assert_called_once_with(expected_root)


# network

def mock_network_sample(
    monkeypatch,
    received,
    sent,
    timestamp,
):
    counters = SimpleNamespace(
        bytes_recv=received,
        bytes_sent=sent,
    )

    monkeypatch.setattr(
        monitor.psutil,
        "net_io_counters",
        lambda: counters,
    )

    monkeypatch.setattr(
        monitor,
        "time",
        SimpleNamespace(time=lambda: timestamp),
    )

    return counters


def test_network_usage(monkeypatch):
    mock_network_sample(
        monkeypatch,
        received=3000,
        sent=1500,
        timestamp=102.0,
    )

    assert monitor.get_network_usage() == (
        1000.0, 500.0
    )


def test_idle_network(monkeypatch):
    mock_network_sample(
        monkeypatch,
        received=1000,
        sent=500,
        timestamp=101.0,
    )

    assert monitor.get_network_usage() == (
        0.0, 0.0
    )


@pytest.mark.parametrize(
    "timestamp",
    [100.0, 99.0],
)
def test_nonpositive_elapsed_time(
    monkeypatch,
    timestamp,
):
    previous_counters = monitor._last_net

    mock_network_sample(
        monkeypatch,
        received=3000,
        sent=1500,
        timestamp=timestamp,
    )

    assert monitor.get_network_usage() == (
        0.0, 0.0
    )

    assert monitor._last_net is previous_counters
    assert monitor._last_net_time == 100.0


def test_network_updates_baseline(monkeypatch):
    counters = mock_network_sample(
        monkeypatch,
        received=3000,
        sent=1500,
        timestamp=102.0,
    )

    monitor.get_network_usage()

    assert monitor._last_net is counters
    assert monitor._last_net_time == 102.0


def test_consecutive_network_samples(monkeypatch):
    mock_network_sample(
        monkeypatch,
        received=3000,
        sent=1500,
        timestamp=102.0,
    )

    assert monitor.get_network_usage() == (
        1000.0, 500.0
    )

    mock_network_sample(
        monkeypatch,
        received=3500,
        sent=1750,
        timestamp=102.5,
    )

    assert monitor.get_network_usage() == (
        1000.0, 500.0
    )


# metrics caching

def test_initial_hardware_metrics():
    assert monitor._latest_hardware == (
        monitor.HardwareMetrics()
    )


def test_update_hardware_metrics(monkeypatch):
    sensors = [
        {"name": "Test Sensor", "value": 65},
    ]

    read_sensors = Mock(return_value=sensors)
    cpu_temperature = Mock(return_value=65.0)

    gpu_metrics = Mock(
        return_value=(45.0, 70.0, 2048.0, 8192.0)
    )

    monkeypatch.setattr(
        monitor,
        "get_hardware_sensors",
        read_sensors,
    )

    monkeypatch.setattr(
        monitor,
        "get_cpu_temperature",
        cpu_temperature,
    )

    monkeypatch.setattr(
        monitor,
        "get_gpu_metrics",
        gpu_metrics,
    )

    monitor.update_hardware_metrics()

    assert monitor._latest_hardware == (
        monitor.HardwareMetrics(
            cpu_temperature=65.0,
            gpu_usage=45.0,
            gpu_temperature=70.0,
            gpu_memory_used=2048.0,
            gpu_memory_total=8192.0,
        )
    )

    read_sensors.assert_called_once()
    cpu_temperature.assert_called_once_with(sensors)
    gpu_metrics.assert_called_once_with(sensors)


def test_unavailable_hardware_metrics(monkeypatch):
    monkeypatch.setattr(
        monitor,
        "get_hardware_sensors",
        lambda: [],
    )

    monkeypatch.setattr(
        monitor,
        "get_cpu_temperature",
        lambda _: None,
    )

    monkeypatch.setattr(
        monitor,
        "get_gpu_metrics",
        lambda _: (None, None, None, None),
    )

    monitor.update_hardware_metrics()

    assert monitor._latest_hardware == (
        monitor.HardwareMetrics()
    )


def test_hardware_cache_replaces_old_values(monkeypatch):
    monkeypatch.setattr(
        monitor,
        "_latest_hardware",
        monitor.HardwareMetrics(
            cpu_temperature=70.0,
            gpu_usage=80.0,
            gpu_temperature=75.0,
            gpu_memory_used=4096.0,
            gpu_memory_total=8192.0,
        ),
    )

    monkeypatch.setattr(
        monitor,
        "get_hardware_sensors",
        lambda: [],
    )

    monkeypatch.setattr(
        monitor,
        "get_cpu_temperature",
        lambda _: None,
    )

    monkeypatch.setattr(
        monitor,
        "get_gpu_metrics",
        lambda _: (None, None, None, None),
    )

    monitor.update_hardware_metrics()

    assert monitor._latest_hardware == (
        monitor.HardwareMetrics()
    )


# sys metrics integration

@pytest.fixture
def basic_metrics(monkeypatch):
    monkeypatch.setattr(
        monitor,
        "get_cpu_usage",
        lambda: 25.0,
    )

    monkeypatch.setattr(
        monitor,
        "get_memory_usage",
        lambda: 50.0,
    )

    monkeypatch.setattr(
        monitor,
        "get_disk_usage",
        lambda: 75.0,
    )

    monkeypatch.setattr(
        monitor,
        "get_network_usage",
        lambda: (1000.0, 500.0),
    )


def test_complete_system_metrics(
    monkeypatch,
    basic_metrics,
):
    monkeypatch.setattr(
        monitor,
        "_latest_hardware",
        monitor.HardwareMetrics(
            cpu_temperature=65.0,
            gpu_usage=45.0,
            gpu_temperature=70.0,
            gpu_memory_used=2048.0,
            gpu_memory_total=8192.0,
        ),
    )

    before = datetime.now()
    metrics = monitor.get_system_metrics()
    after = datetime.now()

    assert isinstance(metrics, monitor.SystemMetrics)

    assert before <= metrics.timestamp <= after

    assert metrics.cpu == 25.0
    assert metrics.memory == 50.0
    assert metrics.disk == 75.0

    assert metrics.cpu_temperature == 65.0
    assert metrics.gpu_usage == 45.0
    assert metrics.gpu_temperature == 70.0
    assert metrics.gpu_memory_used == 2048.0
    assert metrics.gpu_memory_total == 8192.0

    assert metrics.download_rate == 1000.0
    assert metrics.upload_rate == 500.0


def test_system_metrics_without_hardware(
    basic_metrics,
):
    metrics = monitor.get_system_metrics()

    assert metrics.cpu == 25.0
    assert metrics.memory == 50.0
    assert metrics.disk == 75.0

    assert metrics.cpu_temperature is None
    assert metrics.gpu_usage is None
    assert metrics.gpu_temperature is None
    assert metrics.gpu_memory_used is None
    assert metrics.gpu_memory_total is None


def test_system_metrics_uses_cached_hardware(
    monkeypatch,
    basic_metrics,
):
    read_sensors = Mock()
    update_hardware = Mock()

    monkeypatch.setattr(
        monitor,
        "get_hardware_sensors",
        read_sensors,
    )

    monkeypatch.setattr(
        monitor,
        "update_hardware_metrics",
        update_hardware,
    )

    monitor.get_system_metrics()

    read_sensors.assert_not_called()
    update_hardware.assert_not_called()