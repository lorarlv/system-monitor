from pathlib import Path

import pytest

from system_monitor.hardware import amd


NO_METRICS = (None, None, None, None)


def write_sensor(path: Path, value: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value)


@pytest.fixture
def drm_path(tmp_path, monkeypatch):
    path = tmp_path / "drm"
    path.mkdir()

    monkeypatch.setattr(amd, "DRM_PATH", path)

    return path


@pytest.fixture
def amd_device(drm_path):
    device = drm_path / "card0" / "device"

    write_sensor(device / "vendor", "0x1002")

    return device


@pytest.fixture
def populated_gpu(amd_device):
    write_sensor(
        amd_device / "gpu_busy_percent", "45"
    )
    write_sensor(
        amd_device / "mem_info_vram_used",
        str(2048 * 1024 ** 2),
    )
    write_sensor(
        amd_device / "mem_info_vram_total",
        str(8192 * 1024 ** 2),
    )

    hwmon = amd_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "amdgpu")
    write_sensor(hwmon / "temp1_input", "62500")

    return amd_device


def test_no_gpu(drm_path):
    assert amd.get_amd_metrics() == NO_METRICS


def test_detect_amd_gpu(amd_device):
    assert amd._find_amd_gpu() == amd_device


def test_ignore_non_amd_gpu(drm_path):
    write_sensor(
        drm_path / "card0" / "device" / "vendor",
        "0x10de",
    )

    assert amd._find_amd_gpu() is None


def test_ignore_display_connector(drm_path):
    write_sensor(
        drm_path / "card0-HDMI-A-1" / "device" / "vendor",
        "0x1002",
    )

    assert amd._find_amd_gpu() is None


def test_detect_amd_after_non_amd(drm_path):
    write_sensor(
        drm_path / "card0" / "device" / "vendor",
        "0x8086",
    )

    device = drm_path / "card1" / "device"
    write_sensor(device / "vendor", "0x1002")

    assert amd._find_amd_gpu() == device


def test_select_first_amd_gpu(amd_device, drm_path):
    write_sensor(
        drm_path / "card1" / "device" / "vendor",
        "0x1002",
    )

    assert amd._find_amd_gpu() == amd_device


def test_complete_gpu_metrics(populated_gpu):
    assert amd.get_amd_metrics() == (
        45.0, 62.5, 2048.0, 8192.0
    )


def test_missing_sensor_files(amd_device):
    assert amd.get_amd_metrics() == NO_METRICS


def test_partial_gpu_metrics(amd_device):
    write_sensor(
        amd_device / "gpu_busy_percent", "35"
    )

    assert amd.get_amd_metrics() == (
        35.0, None, None, None
    )


def test_zero_sensor_values(amd_device):
    write_sensor(
        amd_device / "gpu_busy_percent", "0"
    )
    write_sensor(
        amd_device / "mem_info_vram_used", "0"
    )

    assert amd.get_amd_metrics() == (
        0.0, None, 0.0, None
    )


def test_invalid_sensor_value(amd_device):
    write_sensor(
        amd_device / "gpu_busy_percent",
        "invalid",
    )

    assert amd.get_amd_metrics() == NO_METRICS


def test_sensor_whitespace(amd_device):
    write_sensor(
        amd_device / "gpu_busy_percent",
        "  45\n",
    )

    assert amd.get_amd_metrics()[0] == 45.0


# Temperature monitoring


def test_ignore_unrelated_hwmon(amd_device):
    hwmon = amd_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "coretemp")
    write_sensor(hwmon / "temp1_input", "60000")

    assert amd._get_gpu_temperature(amd_device) is None


def test_missing_temperature(amd_device):
    hwmon = amd_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "amdgpu")

    assert amd._get_gpu_temperature(amd_device) is None


def test_invalid_temperature(amd_device):
    hwmon = amd_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "amdgpu")
    write_sensor(hwmon / "temp1_input", "invalid")

    assert amd._get_gpu_temperature(amd_device) is None


def test_multiple_hwmon_devices(amd_device):
    first = amd_device / "hwmon" / "hwmon0"
    second = amd_device / "hwmon" / "hwmon1"

    write_sensor(first / "name", "coretemp")
    write_sensor(first / "temp1_input", "80000")

    write_sensor(second / "name", "amdgpu")
    write_sensor(second / "temp1_input", "55000")

    assert amd._get_gpu_temperature(amd_device) == 55.0


# Error handling


def test_permission_error(tmp_path, monkeypatch):
    def deny_access(*args, **kwargs):
        raise PermissionError("Access denied")

    monkeypatch.setattr(Path, "read_text", deny_access)

    assert amd._read_text(tmp_path / "sensor") is None


def test_missing_drm_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        amd, "DRM_PATH", tmp_path / "missing"
    )

    assert amd.get_amd_metrics() == NO_METRICS