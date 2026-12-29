import shutil
import subprocess
import sys
from pathlib import Path


def _find_nvidia_smi() -> str | None:
    path = shutil.which("nvidia-smi")

    if path is not None:
        return path

    if sys.platform != "win32":
        return None

    common_paths = [
        Path(
            r"C:\Program Files\NVIDIA Corporation"
            r"\NVSMI\nvidia-smi.exe"
        ),
        Path(
            r"C:\Windows\System32\nvidia-smi.exe"
        ),
    ]

    for candidate in common_paths:
        if candidate.exists():
            return str(candidate)

    return None


def get_nvidia_metrics() -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    nvidia_smi = _find_nvidia_smi()

    if nvidia_smi is None:
        return None, None, None, None

    creation_flags = 0

    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW

    try:
        result = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu="
                "utilization.gpu,"
                "temperature.gpu,"
                "memory.used,"
                "memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
            creationflags=creation_flags,
        )

    except (
        OSError,
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
    ):
        return None, None, None, None

    lines = result.stdout.strip().splitlines()

    if not lines:
        return None, None, None, None

    values = [
        value.strip()
        for value in lines[0].split(",")
    ]

    if len(values) < 4:
        return None, None, None, None

    def parse_value(value: str) -> float | None:
        try:
            return float(value)
        except ValueError:
            return None

    return (
        parse_value(values[0]),
        parse_value(values[1]),
        parse_value(values[2]),
        parse_value(values[3]),
    )