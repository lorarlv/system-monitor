from pathlib import Path

import pytest

from system_monitor.hardware import intel


def write_sensor(path: Path, value: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value)


@pytest.fixture
def drm_path(tmp_path, monkeypatch):
    path = tmp_path / "drm"
    path.mkdir()

    monkeypatch.setattr(intel, "DRM_PATH", path)

    return path


@pytest.fixture
def intel_device(drm_path):
    device = drm_path / "card0" / "device"

    write_sensor(device / "vendor", "0x8086")

    return device


@pytest.fixture
def populated_gpu(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "i915")
    write_sensor(hwmon / "temp1_input", "48500")

    return intel_device


# device detection

def test_no_gpu(drm_path):
    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


def test_detect_intel_gpu(intel_device):
    assert intel._find_intel_gpu() == intel_device


def test_ignore_non_intel_gpu(drm_path):
    device = drm_path / "card0" / "device"

    write_sensor(device / "vendor", "0x1002")

    assert intel._find_intel_gpu() is None


def test_ignore_display_connector(drm_path):
    device = drm_path / "card0-HDMI-A-1" / "device"

    write_sensor(device / "vendor", "0x8086")

    assert intel._find_intel_gpu() is None


def test_detect_intel_after_other_gpu(drm_path):
    amd_device = drm_path / "card0" / "device"
    intel_device = drm_path / "card1" / "device"

    write_sensor(amd_device / "vendor", "0x1002")
    write_sensor(intel_device / "vendor", "0x8086")

    assert intel._find_intel_gpu() == intel_device


def test_select_first_intel_gpu(drm_path):
    first = drm_path / "card0" / "device"
    second = drm_path / "card1" / "device"

    write_sensor(first / "vendor", "0x8086")
    write_sensor(second / "vendor", "0x8086")

    assert intel._find_intel_gpu() == first


def test_missing_vendor_file(drm_path):
    device = drm_path / "card0" / "device"
    device.mkdir(parents=True)

    assert intel._find_intel_gpu() is None


def test_missing_drm_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        intel,
        "DRM_PATH",
        tmp_path / "missing",
    )

    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


# temp monitor

def test_read_gpu_temperature(populated_gpu):
    assert intel.get_intel_metrics() == (
        None, 48.5, None, None
    )


@pytest.mark.parametrize("driver", ["i915", "xe"])
def test_supported_drivers(intel_device, driver):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", driver)
    write_sensor(hwmon / "temp1_input", "52000")

    assert intel.get_intel_metrics() == (
        None, 52.0, None, None
    )


def test_missing_hwmon_directory(intel_device):
    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


def test_missing_temperature_file(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "i915")

    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


def test_invalid_temperature(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "i915")
    write_sensor(hwmon / "temp1_input", "invalid")

    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


def test_zero_temperature(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "i915")
    write_sensor(hwmon / "temp1_input", "0")

    assert intel.get_intel_metrics() == (
        None, 0.0, None, None
    )


def test_temperature_with_whitespace(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "i915\n")
    write_sensor(hwmon / "temp1_input", " 48500\n")

    assert intel.get_intel_metrics() == (
        None, 48.5, None, None
    )


def test_ignore_unrelated_hwmon(intel_device):
    hwmon = intel_device / "hwmon" / "hwmon0"

    write_sensor(hwmon / "name", "coretemp")
    write_sensor(hwmon / "temp1_input", "75000")

    assert intel.get_intel_metrics() == (
        None, None, None, None
    )


def test_multiple_hwmon_devices(intel_device):
    first = intel_device / "hwmon" / "hwmon0"
    second = intel_device / "hwmon" / "hwmon1"
    third = intel_device / "hwmon" / "hwmon2"

    write_sensor(first / "name", "coretemp")
    write_sensor(first / "temp1_input", "75000")

    write_sensor(second / "name", "i915")

    write_sensor(third / "name", "xe")
    write_sensor(third / "temp1_input", "49000")

    assert intel.get_intel_metrics() == (
        None, 49.0, None, None
    )


# errors

def test_permission_denied(populated_gpu, monkeypatch):
    original_read_text = Path.read_text

    def restricted_read_text(path, *args, **kwargs):
        if path.name == "temp1_input":
            raise PermissionError("Access denied")

        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(
        Path,
        "read_text",
        restricted_read_text,
    )

    assert intel.get_intel_metrics() == (
        None, None, None, None
    )