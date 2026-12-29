from collections import namedtuple
from unittest.mock import Mock

import pytest

from system_monitor.hardware import linux


Temperature = namedtuple(
    "Temperature",
    ["label", "current", "high", "critical"],
)


def make_temperature(label, current):
    return Temperature(label, current, None, None)


def make_sensor(name, value):
    return {
        "hardware": "coretemp",
        "hardwareType": "Cpu",
        "name": name,
        "type": "Temperature",
        "value": value,
    }


# cpu sensor

def test_temperature_interface_unavailable(monkeypatch):
    monkeypatch.delattr(
        linux.psutil,
        "sensors_temperatures",
        raising=False,
    )

    assert linux.get_hardware_sensors() == []


def test_temperature_read_failure(monkeypatch):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        Mock(side_effect=OSError),
        raising=False,
    )

    assert linux.get_hardware_sensors() == []


def test_no_temperature_sensors(monkeypatch):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        lambda: {},
        raising=False,
    )

    assert linux.get_hardware_sensors() == []


@pytest.mark.parametrize(
    "driver",
    [
        "coretemp",
        "k10temp",
        "zenpower",
        "cpu_thermal",
        "cpu-thermal",
    ],
)
def test_supported_cpu_sensor_drivers(monkeypatch, driver):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        lambda: {
            driver: [make_temperature("CPU", 55)]
        },
        raising=False,
    )

    assert linux.get_hardware_sensors() == [
        {
            "hardware": driver,
            "hardwareType": "Cpu",
            "name": "CPU",
            "type": "Temperature",
            "value": 55.0,
        }
    ]


def test_ignore_non_cpu_sensors(monkeypatch):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        lambda: {
            "nvme": [make_temperature("SSD", 40)],
            "amdgpu": [make_temperature("GPU", 65)],
            "coretemp": [make_temperature("CPU", 50)],
        },
        raising=False,
    )

    sensors = linux.get_hardware_sensors()

    assert len(sensors) == 1
    assert sensors[0]["hardware"] == "coretemp"
    assert sensors[0]["value"] == 50.0


def test_ignore_missing_temperature(monkeypatch):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        lambda: {
            "coretemp": [
                make_temperature("Core 0", None),
                make_temperature("Core 1", 45),
            ]
        },
        raising=False,
    )

    sensors = linux.get_hardware_sensors()

    assert len(sensors) == 1
    assert sensors[0]["value"] == 45.0


def test_unlabelled_temperature_sensor(monkeypatch):
    monkeypatch.setattr(
        linux.psutil,
        "sensors_temperatures",
        lambda: {
            "coretemp": [make_temperature("", 48)]
        },
        raising=False,
    )

    sensors = linux.get_hardware_sensors()

    assert sensors[0]["name"] == "coretemp"


# cpu temp

def test_no_cpu_temperature():
    assert linux.get_cpu_temperature([]) is None


def test_prefer_package_temperature():
    sensors = [
        make_sensor("Core 0", 65),
        make_sensor("Core 1", 70),
        make_sensor("Package id 0", 60),
    ]

    assert linux.get_cpu_temperature(sensors) == 60.0


def test_multiple_cpu_packages():
    sensors = [
        make_sensor("Package id 0", 55),
        make_sensor("Package id 1", 62),
    ]

    assert linux.get_cpu_temperature(sensors) == 62.0


def test_prefer_tdie_over_tctl():
    sensors = [
        make_sensor("Tctl", 75),
        make_sensor("Tdie", 65),
    ]

    assert linux.get_cpu_temperature(sensors) == 65.0


def test_tctl_temperature():
    sensors = [
        make_sensor("Tctl", 68),
        make_sensor("Core 0", 72),
    ]

    assert linux.get_cpu_temperature(sensors) == 68.0


def test_temperature_name_case_insensitive():
    sensors = [
        make_sensor("PACKAGE ID 0", 55),
        make_sensor("Core 0", 65),
    ]

    assert linux.get_cpu_temperature(sensors) == 55.0


def test_fallback_to_highest_temperature():
    sensors = [
        make_sensor("Core 0", 45),
        make_sensor("Core 1", 58),
        make_sensor("Core 2", 52),
    ]

    assert linux.get_cpu_temperature(sensors) == 58.0


def test_ignore_invalid_cpu_sensor_types():
    sensors = [
        {
            **make_sensor("GPU Temperature", 80),
            "hardwareType": "GpuNvidia",
        },
        {
            **make_sensor("CPU Load", 90),
            "type": "Load",
        },
        make_sensor("Core 0", None),
        make_sensor("Core 1", 45),
    ]

    assert linux.get_cpu_temperature(sensors) == 45.0


# gpu

def test_prefer_nvidia_gpu(monkeypatch):
    nvidia_metrics = (45.0, 60.0, 2048.0, 8192.0)

    nvidia = Mock(return_value=nvidia_metrics)
    amd = Mock()

    monkeypatch.setattr(linux, "get_nvidia_metrics", nvidia)
    monkeypatch.setattr(linux, "get_amd_metrics", amd)

    assert linux.get_gpu_metrics([]) == nvidia_metrics

    nvidia.assert_called_once_with()
    amd.assert_not_called()


def test_partial_nvidia_metrics(monkeypatch):
    nvidia_metrics = (None, 60.0, None, None)

    amd = Mock()

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=nvidia_metrics),
    )
    monkeypatch.setattr(linux, "get_amd_metrics", amd)

    assert linux.get_gpu_metrics([]) == nvidia_metrics

    amd.assert_not_called()


def test_fallback_to_amd_gpu(monkeypatch):
    amd_metrics = (35.0, 55.0, 1024.0, 4096.0)

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=(None, None, None, None)),
    )

    amd = Mock(return_value=amd_metrics)
    monkeypatch.setattr(linux, "get_amd_metrics", amd)

    assert linux.get_gpu_metrics([]) == amd_metrics

    amd.assert_called_once_with()


def test_fallback_to_intel_gpu(monkeypatch):
    unavailable = (None, None, None, None)
    intel_metrics = (None, 48.0, None, None)

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=unavailable),
    )
    monkeypatch.setattr(
        linux,
        "get_amd_metrics",
        Mock(return_value=unavailable),
    )

    intel = Mock(return_value=intel_metrics)
    monkeypatch.setattr(linux, "get_intel_metrics", intel)

    assert linux.get_gpu_metrics([]) == intel_metrics

    intel.assert_called_once_with()


def test_prefer_amd_over_intel(monkeypatch):
    amd_metrics = (35.0, 55.0, 1024.0, 4096.0)

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=(None, None, None, None)),
    )
    monkeypatch.setattr(
        linux,
        "get_amd_metrics",
        Mock(return_value=amd_metrics),
    )

    intel = Mock()

    monkeypatch.setattr(linux, "get_intel_metrics", intel)

    assert linux.get_gpu_metrics([]) == amd_metrics

    intel.assert_not_called()


def test_no_supported_gpu(monkeypatch):
    unavailable = (None, None, None, None)

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=unavailable),
    )
    monkeypatch.setattr(
        linux,
        "get_amd_metrics",
        Mock(return_value=unavailable),
    )
    monkeypatch.setattr(
        linux,
        "get_intel_metrics",
        Mock(return_value=unavailable),
    )

    assert linux.get_gpu_metrics([]) == unavailable


def test_zero_gpu_usage_is_valid(monkeypatch):
    nvidia_metrics = (0.0, None, None, None)

    amd = Mock()

    monkeypatch.setattr(
        linux,
        "get_nvidia_metrics",
        Mock(return_value=nvidia_metrics),
    )
    monkeypatch.setattr(linux, "get_amd_metrics", amd)

    assert linux.get_gpu_metrics([]) == nvidia_metrics

    amd.assert_not_called()