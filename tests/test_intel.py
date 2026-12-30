import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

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


@pytest.fixture(autouse=True)
def disable_external_gpu_tool(monkeypatch):
    monkeypatch.setattr(
        intel.shutil,
        "which",
        lambda _: None,
    )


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


@pytest.mark.parametrize(
    "engines, expected",
    [
        (
            {
                "Render/3D": {"busy": 65.0},
                "Video": {"busy": 20.0},
            },
            65.0,
        ),
        (
            {"Render/3D": {"busy": 0}},
            0.0,
        ),
        (
            {"Render/3D": {"busy": 100}},
            100.0,
        ),
        (
            {"Render/3D": {"busy": 45.5}},
            45.5,
        ),
        (
            {
                "Render/3D": {"busy": 30},
                "Video": {"busy": 70},
            },
            70.0,
        ),
        (
            {
                "Render/3D": {"busy": 40},
                "Video": {"busy": None},
            },
            40.0,
        ),
        ({}, None),
        ({"Render/3D": {}}, None),
        ({"Render/3D": {"busy": "50"}}, None),
        ({"Render/3D": {"busy": True}}, None),
        ({"Render/3D": {"busy": -10}}, None),
        ({"Render/3D": {"busy": 110}}, None),
        ({"Render/3D": None}, None),
    ],
)
def test_parse_gpu_usage(engines, expected):
    output = json.dumps([
        {"engines": engines}
    ])

    assert intel._parse_gpu_usage(output) == expected


@pytest.mark.parametrize(
    "output",
    [
        "",
        "invalid JSON",
        "[",
        "{}",
        "null",
        "[]",
        "[null]",
        "[{}]",
        '[{"engines": null}]',
        '[{"engines": []}]',
    ],
)
def test_parse_invalid_gpu_output(output):
    assert intel._parse_gpu_usage(output) is None


def test_parse_uses_latest_sample():
    output = json.dumps([
        {
            "engines": {
                "Render/3D": {"busy": 10}
            }
        },
        {
            "engines": {
                "Render/3D": {"busy": 75}
            }
        },
    ])

    assert intel._parse_gpu_usage(output) == 75.0


def test_gpu_tool_unavailable(intel_device, monkeypatch):
    run = Mock()

    monkeypatch.setattr(intel.subprocess, "run", run)

    assert intel._get_gpu_usage(intel_device) is None

    run.assert_not_called()


def test_gpu_tool_success(intel_device, monkeypatch):
    executable = "/usr/bin/intel_gpu_top"

    monkeypatch.setattr(
        intel.shutil,
        "which",
        lambda _: executable,
    )

    output = json.dumps([
        {
            "engines": {
                "Render/3D": {"busy": 55.0}
            }
        }
    ])

    run = Mock(
        return_value=subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=output,
            stderr="",
        )
    )

    monkeypatch.setattr(intel.subprocess, "run", run)

    assert intel._get_gpu_usage(intel_device) == 55.0

    run.assert_called_once_with(
        [
            executable,
            "-J",
            "-s",
            str(intel.GPU_SAMPLE_INTERVAL_MS),
            "-n",
            "2",
            "-o",
            "-",
            "-d",
            f"sys:{intel_device.resolve()}",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=3,
    )


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(),
        PermissionError(),
        OSError(),
        subprocess.CalledProcessError(
            1, "intel_gpu_top"
        ),
        subprocess.TimeoutExpired(
            "intel_gpu_top", 3
        ),
    ],
)
def test_gpu_tool_failure(
    intel_device,
    monkeypatch,
    error,
):
    monkeypatch.setattr(
        intel.shutil,
        "which",
        lambda _: "/usr/bin/intel_gpu_top",
    )

    monkeypatch.setattr(
        intel.subprocess,
        "run",
        Mock(side_effect=error),
    )

    assert intel._get_gpu_usage(intel_device) is None


def test_complete_intel_metrics(
    populated_gpu,
    monkeypatch,
):
    monkeypatch.setattr(
        intel,
        "_get_gpu_usage",
        Mock(return_value=65.0),
    )

    assert intel.get_intel_metrics() == (
        65.0, 48.5, None, None
    )


def test_usage_without_temperature(
    intel_device,
    monkeypatch,
):
    monkeypatch.setattr(
        intel,
        "_get_gpu_usage",
        Mock(return_value=35.0),
    )

    assert intel.get_intel_metrics() == (
        35.0, None, None, None
    )