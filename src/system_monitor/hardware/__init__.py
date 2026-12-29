import sys


if sys.platform == "win32":
    from .windows import (
        get_hardware_sensors,
        get_cpu_temperature,
        get_gpu_metrics,
    )

elif sys.platform.startswith("linux"):
    from .linux import (
        get_hardware_sensors,
        get_cpu_temperature,
        get_gpu_metrics,
    )

else:
    def get_hardware_sensors():
        return []

    def get_cpu_temperature(sensors):
        return None

    def get_gpu_metrics(sensors):
        return None, None, None, None


__all__ = [
    "get_hardware_sensors",
    "get_cpu_temperature",
    "get_gpu_metrics",
]