from pathlib import Path

import json
import shutil
import subprocess

DRM_PATH = Path("/sys/class/drm")
INTEL_VENDOR_ID = "0x8086"
GPU_SAMPLE_INTERVAL_MS = 500


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except OSError:
        return None


def _read_number(path: Path) -> float | None:
    value = _read_text(path)

    if value is None:
        return None

    try:
        return float(value)
    except ValueError:
        return None


def _find_intel_gpu() -> Path | None:
    for card in sorted(DRM_PATH.glob("card*")):
        if not card.name[4:].isdigit():
            continue

        device = card / "device"
        vendor = _read_text(device / "vendor")

        if vendor == INTEL_VENDOR_ID:
            return device

    return None


def _get_gpu_temperature(device: Path) -> float | None:
    for hwmon in sorted((device / "hwmon").glob("hwmon*")):
        if _read_text(hwmon / "name") not in {"i915", "xe"}:
            continue

        temperature = _read_number(hwmon / "temp1_input")

        if temperature is not None:
            return temperature / 1000

    return None


def _parse_gpu_usage(output: str) -> float | None:
    try:
        samples = json.loads(output)
    except json.JSONDecodeError:
        return None

    if not isinstance(samples, list) or not samples:
        return None

    sample = samples[-1]

    if not isinstance(sample, dict):
        return None

    engines = sample.get("engines")

    if not isinstance(engines, dict):
        return None

    usage_values = []

    for engine in engines.values():
        if not isinstance(engine, dict):
            continue

        busy = engine.get("busy")

        if isinstance(busy, bool):
            continue

        if isinstance(busy, (int, float)):
            if 0 <= busy <= 100:
                usage_values.append(float(busy))

    if not usage_values:
        return None

    return max(usage_values)


def _get_gpu_usage(device: Path) -> float | None:
    executable = shutil.which("intel_gpu_top")

    if executable is None:
        return None

    try:
        result = subprocess.run(
            [
                executable,
                "-J",
                "-s",
                str(GPU_SAMPLE_INTERVAL_MS),
                "-n",
                "2",
                "-o",
                "-",
                "-d",
                f"sys:{device.resolve()}",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
        )
    except (
        OSError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ):
        return None

    return _parse_gpu_usage(result.stdout)


def get_intel_metrics() -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    device = _find_intel_gpu()

    if device is None:
        return None, None, None, None

    usage = _get_gpu_usage(device)
    temperature = _get_gpu_temperature(device)

    return usage, temperature, None, None