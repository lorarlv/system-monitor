import time

import atexit
import json
import queue
import subprocess
import sys
import threading
from typing import Any

from ..paths import resource_path
from .nvidia import get_nvidia_metrics

HELPER_PATH = resource_path(
    "vendor",
    "HardwareHelper",
    "HardwareHelper.exe",
)

GPU_TYPES = {
    "GpuNvidia",
    "GpuAmd",
    "GpuIntel",
}

HELPER_RESPONSE_TIMEOUT = 3.0
HELPER_SHUTDOWN_TIMEOUT = 2.0
HELPER_RESTART_COOLDOWN = 10.0

_helper_process: subprocess.Popen[str] | None = None
_helper_responses: queue.Queue[str | None] | None = None
_helper_reader: threading.Thread | None = None
_helper_lock = threading.Lock()
_next_helper_restart = 0.0


def _read_helper_output(
    process: subprocess.Popen[str],
    responses: queue.Queue[str | None],
) -> None:
    try:
        if process.stdout is None:
            return

        for line in process.stdout:
            responses.put(line)

    except (OSError, ValueError):
        pass

    finally:
        responses.put(None)


def _start_helper() -> subprocess.Popen[str]:
    global _helper_process
    global _helper_responses
    global _helper_reader

    if (
        _helper_process is not None
        and _helper_process.poll() is None
    ):
        return _helper_process

    _stop_helper_locked()

    creation_flags = 0

    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW

    process = subprocess.Popen(
        [str(HELPER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=creation_flags,
    )

    responses: queue.Queue[str | None] = queue.Queue()

    reader = threading.Thread(
        target=_read_helper_output,
        args=(process, responses),
        daemon=True,
        name="hardware-helper-reader",
    )

    _helper_process = process
    _helper_responses = responses
    _helper_reader = reader

    reader.start()

    return process


def _stop_helper_locked(
    graceful: bool = True,
) -> None:
    global _helper_process
    global _helper_responses
    global _helper_reader

    process = _helper_process
    reader = _helper_reader

    _helper_process = None
    _helper_responses = None
    _helper_reader = None

    if process is None:
        return

    try:
        if process.poll() is None:
            if graceful and process.stdin is not None:
                try:
                    process.stdin.write("quit\n")
                    process.stdin.flush()

                    process.wait(
                        timeout=HELPER_SHUTDOWN_TIMEOUT
                    )

                except (
                    OSError,
                    ValueError,
                    subprocess.TimeoutExpired,
                ):
                    pass

            if process.poll() is None:
                process.kill()

        process.wait(
            timeout=HELPER_SHUTDOWN_TIMEOUT
        )

    except (
        OSError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(
            f"Hardware helper shutdown failed: {exc}",
            file=sys.stderr,
        )

    finally:
        if process.stdin is not None:
            try:
                process.stdin.close()
            except (OSError, ValueError):
                pass

        if reader is not None:
            reader.join(
                timeout=HELPER_SHUTDOWN_TIMEOUT
            )

        if (
            process.stdout is not None
            and (
                reader is None
                or not reader.is_alive()
            )
        ):
            try:
                process.stdout.close()
            except (OSError, ValueError):
                pass


def _stop_helper() -> None:
    with _helper_lock:
        _stop_helper_locked()


def _handle_helper_failure() -> None:
    global _next_helper_restart

    _stop_helper_locked(graceful=False)

    _next_helper_restart = (
        time.monotonic() + HELPER_RESTART_COOLDOWN
    )


def _read_sensors() -> list[dict[str, Any]]:
    global _next_helper_restart

    with _helper_lock:
        if time.monotonic() < _next_helper_restart:
            return []

        try:
            process = _start_helper()

            responses = _helper_responses

            if (
                process.stdin is None
                or responses is None
            ):
                _handle_helper_failure()
                return []

            process.stdin.write("read\n")
            process.stdin.flush()

            line = responses.get(
                timeout=HELPER_RESPONSE_TIMEOUT
            )

            if line is None:
                _handle_helper_failure()
                return []

            data = json.loads(line)

            if not isinstance(data, list):
                _handle_helper_failure()
                return []

            if not all(
                isinstance(sensor, dict)
                for sensor in data
            ):
                _handle_helper_failure()
                return []

            _next_helper_restart = 0.0

            return data

        except (
            OSError,
            ValueError,
            queue.Empty,
        ) as exc:
            print(
                f"Hardware helper failed: {exc}",
                file=sys.stderr,
            )

            _handle_helper_failure()

            return []


def get_hardware_sensors() -> list[dict[str, Any]]:
    return _read_sensors()

def print_cpu_sensors() -> None:
    sensors = get_hardware_sensors()

    for sensor in sensors:
        if sensor.get("hardwareType") != "Cpu":
            continue

        print(
            f"{sensor.get('hardware')} | "
            f"{sensor.get('name')} | "
            f"{sensor.get('type')} | "
            f"Value={sensor.get('value')}"
        )

def get_cpu_temperature(
    sensors: list[dict[str, Any]],
) -> float | None:
    cpu_temperatures: list[tuple[str, float]] = []

    for sensor in sensors:
        if sensor.get("hardwareType") != "Cpu":
            continue

        if sensor.get("type") != "Temperature":
            continue

        value = sensor.get("value")

        if value is None:
            continue

        name = str(sensor.get("name", ""))

        cpu_temperatures.append(
            (
                name,
                float(value),
            )
        )

    if not cpu_temperatures:
        return None

    preferred_names = [
        "CPU Package",
        "CPU Core Max",
        "Core Max",
        "CPU Core",
        "Tctl/Tdie",
        "Tdie",
    ]

    for preferred_name in preferred_names:
        for name, value in cpu_temperatures:
            if (
                preferred_name.lower()
                in name.lower()
            ):
                return value

    return max(
        value
        for _, value in cpu_temperatures
    )

def print_gpu_sensors() -> None:
    sensors = get_hardware_sensors()

    for sensor in sensors:
        if sensor.get("hardwareType") not in GPU_TYPES:
            continue

        print(
            f"{sensor.get('hardware')} | "
            f"{sensor.get('name')} | "
            f"{sensor.get('type')} | "
            f"Value={sensor.get('value')}"
        )

def get_gpu_metrics(
    sensors: list[dict[str, Any]],
) -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    gpu_usage = None
    gpu_temperature = None
    gpu_memory_used = None
    gpu_memory_total = None

    usage_names = {
        "D3D 3D",
        "GPU Core",
        "GPU Total",
        "GPU Load",
    }

    memory_used_names = {
        "D3D Shared Memory Used",
        "GPU Memory Used",
        "GPU Memory",
    }

    memory_total_names = {
        "D3D Shared Memory Total",
        "GPU Memory Total",
    }

    for sensor in sensors:
        if sensor.get("hardwareType") not in GPU_TYPES:
            continue

        name = str(sensor.get("name", ""))
        sensor_type = str(sensor.get("type", ""))
        value = sensor.get("value")

        if value is None:
            continue

        if (
            sensor_type == "Load"
            and name in usage_names
        ):
            if gpu_usage is None:
                gpu_usage = float(value)
            else:
                gpu_usage = max(
                    gpu_usage,
                    float(value),
                )

        elif (
            sensor_type == "Temperature"
            and gpu_temperature is None
        ):
            gpu_temperature = float(value)

        elif name in memory_used_names:
            gpu_memory_used = float(value)

        elif name in memory_total_names:
            gpu_memory_total = float(value)

    (
        nvidia_usage,
        nvidia_temperature,
        nvidia_memory_used,
        nvidia_memory_total,
    ) = get_nvidia_metrics()

    if nvidia_usage is not None:
        gpu_usage = nvidia_usage

    if nvidia_temperature is not None:
        gpu_temperature = nvidia_temperature

    if nvidia_memory_used is not None:
        gpu_memory_used = nvidia_memory_used

    if nvidia_memory_total is not None:
        gpu_memory_total = nvidia_memory_total

    return (
        gpu_usage,
        gpu_temperature,
        gpu_memory_used,
        gpu_memory_total,
    )

atexit.register(_stop_helper)

if __name__ == "__main__":
    print_gpu_sensors()