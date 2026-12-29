from pathlib import Path


DRM_PATH = Path("/sys/class/drm")
AMD_VENDOR_ID = "0x1002"
BYTES_PER_MIB = 1024 ** 2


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


def _find_amd_gpu() -> Path | None:
    for card in sorted(DRM_PATH.glob("card*")):
        if not card.name[4:].isdigit():
            continue

        device = card / "device"
        vendor = _read_text(device / "vendor")

        if vendor == AMD_VENDOR_ID:
            return device

    return None


def _get_gpu_temperature(device: Path) -> float | None:
    hwmon_path = device / "hwmon"

    for hwmon in sorted(hwmon_path.glob("hwmon*")):
        if _read_text(hwmon / "name") != "amdgpu":
            continue

        temperature = _read_number(hwmon / "temp1_input")

        if temperature is not None:
            return temperature / 1000

    return None


def get_amd_metrics() -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    device = _find_amd_gpu()

    if device is None:
        return None, None, None, None

    usage = _read_number(device / "gpu_busy_percent")
    temperature = _get_gpu_temperature(device)

    memory_used = _read_number(
        device / "mem_info_vram_used"
    )

    memory_total = _read_number(
        device / "mem_info_vram_total"
    )

    if memory_used is not None:
        memory_used /= BYTES_PER_MIB

    if memory_total is not None:
        memory_total /= BYTES_PER_MIB

    return usage, temperature, memory_used, memory_total