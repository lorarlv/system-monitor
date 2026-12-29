from typing import Any

import psutil

from .nvidia import get_nvidia_metrics
from .amd import get_amd_metrics
from .intel import get_intel_metrics


CPU_SENSOR_DRIVERS = {
    "coretemp",
    "k10temp",
    "zenpower",
    "cpu_thermal",
    "cpu-thermal",
}


def get_hardware_sensors() -> list[dict[str, Any]]:
    read_temperatures = getattr(
        psutil,
        "sensors_temperatures",
        None,
    )

    if read_temperatures is None:
        return []

    try:
        temperatures = read_temperatures()
    except OSError:
        return []

    sensors = []

    for driver, entries in temperatures.items():
        if driver not in CPU_SENSOR_DRIVERS:
            continue

        for entry in entries:
            if entry.current is None:
                continue

            sensors.append(
                {
                    "hardware": driver,
                    "hardwareType": "Cpu",
                    "name": entry.label or driver,
                    "type": "Temperature",
                    "value": float(entry.current),
                }
            )

    return sensors


def get_cpu_temperature(
    sensors: list[dict[str, Any]],
) -> float | None:
    temperatures = [
        sensor
        for sensor in sensors
        if sensor.get("hardwareType") == "Cpu"
        and sensor.get("type") == "Temperature"
        and sensor.get("value") is not None
    ]

    if not temperatures:
        return None

    preferred_names = (
        "Package id",
        "Tdie",
        "Tctl",
    )

    for preferred_name in preferred_names:
        matches = [
            float(sensor["value"])
            for sensor in temperatures
            if preferred_name.lower()
            in str(sensor.get("name", "")).lower()
        ]

        if matches:
            return max(matches)

    return max(
        float(sensor["value"])
        for sensor in temperatures
    )


def get_gpu_metrics(
    sensors: list[dict[str, Any]],
) -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
]:
    nvidia_metrics = get_nvidia_metrics()

    if any(value is not None for value in nvidia_metrics):
        return nvidia_metrics

    amd_metrics = get_amd_metrics()

    if any(value is not None for value in amd_metrics):
        return amd_metrics
    
    return get_intel_metrics()