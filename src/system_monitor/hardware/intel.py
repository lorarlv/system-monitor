from pathlib import Path

DRM_PATH = Path("/sys/class/drm")
INTEL_VENDOR_ID = "0x8086"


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


def get_intel_metrics() -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    device = _find_intel_gpu()

    if device is None:
        return None, None, None, None

    temperature = _get_gpu_temperature(device)

    return None, temperature, None, None