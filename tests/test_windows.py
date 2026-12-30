import json
import queue
import subprocess
from unittest.mock import Mock

import pytest

from system_monitor.hardware import windows


def make_sensor(
    name,
    value,
    sensor_type="Temperature",
    hardware_type="Cpu",
):
    return {
        "hardware": "Test Hardware",
        "hardwareType": hardware_type,
        "name": name,
        "type": sensor_type,
        "value": value,
    }


@pytest.fixture(autouse=True)
def reset_helper_state(monkeypatch):
    monkeypatch.setattr(windows, "_helper_process", None)
    monkeypatch.setattr(windows, "_helper_responses", None)
    monkeypatch.setattr(windows, "_helper_reader", None)
    monkeypatch.setattr(windows, "_next_helper_restart", 0.0)

    monkeypatch.setattr(
        windows,
        "get_nvidia_metrics",
        lambda: (None, None, None, None),
    )


@pytest.fixture
def helper(monkeypatch):
    process = Mock()
    process.poll.return_value = None

    responses = queue.Queue()

    monkeypatch.setattr(windows, "_helper_process", process)
    monkeypatch.setattr(windows, "_helper_responses", responses)

    return process, responses


# CPU temp 

def test_no_cpu_sensors():
    assert windows.get_cpu_temperature([]) is None


def test_cpu_package_temperature():
    sensors = [
        make_sensor("CPU Core", 65),
        make_sensor("CPU Package", 72),
    ]

    assert windows.get_cpu_temperature(sensors) == 72.0


def test_prefer_package_over_hotter_core():
    sensors = [
        make_sensor("CPU Core", 85),
        make_sensor("CPU Package", 70),
    ]

    assert windows.get_cpu_temperature(sensors) == 70.0


@pytest.mark.parametrize(
    "name",
    [
        "CPU Package",
        "CPU Core Max",
        "Core Max",
        "CPU Core",
        "Tctl/Tdie",
        "Tdie",
    ],
)
def test_preferred_cpu_sensor_names(name):
    sensors = [
        make_sensor("Other Temperature", 90),
        make_sensor(name, 60),
    ]

    assert windows.get_cpu_temperature(sensors) == 60.0


def test_cpu_temperature_case_insensitive():
    sensors = [
        make_sensor("cpu package", 55),
    ]

    assert windows.get_cpu_temperature(sensors) == 55.0


def test_cpu_temperature_fallback():
    sensors = [
        make_sensor("Sensor A", 45),
        make_sensor("Sensor B", 65),
    ]

    assert windows.get_cpu_temperature(sensors) == 65.0


def test_ignore_gpu_temperature():
    sensors = [
        make_sensor(
            "GPU Core",
            80,
            hardware_type="GpuNvidia",
        ),
    ]

    assert windows.get_cpu_temperature(sensors) is None


def test_ignore_cpu_load():
    sensors = [
        make_sensor(
            "CPU Total",
            90,
            sensor_type="Load",
        ),
    ]

    assert windows.get_cpu_temperature(sensors) is None


def test_ignore_missing_cpu_temperature():
    sensors = [
        make_sensor("CPU Package", None),
    ]

    assert windows.get_cpu_temperature(sensors) is None


def test_zero_cpu_temperature():
    sensors = [
        make_sensor("CPU Package", 0),
    ]

    assert windows.get_cpu_temperature(sensors) == 0.0


# GPU

def test_no_gpu_sensors():
    assert windows.get_gpu_metrics([]) == (
        None, None, None, None
    )


@pytest.mark.parametrize(
    "hardware_type",
    ["GpuNvidia", "GpuAmd", "GpuIntel"],
)
def test_supported_gpu_types(hardware_type):
    sensors = [
        make_sensor(
            "GPU Core",
            50,
            sensor_type="Load",
            hardware_type=hardware_type,
        ),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        50.0, None, None, None
    )


@pytest.mark.parametrize(
    "name",
    ["D3D 3D", "GPU Core", "GPU Total", "GPU Load"],
)
def test_gpu_usage_sensor_names(name):
    sensors = [
        make_sensor(
            name,
            45,
            sensor_type="Load",
            hardware_type="GpuIntel",
        ),
    ]

    assert windows.get_gpu_metrics(sensors)[0] == 45.0


def test_complete_gpu_metrics():
    sensors = [
        make_sensor("GPU Core", 65, "Load", "GpuNvidia"),
        make_sensor("GPU Core", 72, "Temperature", "GpuNvidia"),
        make_sensor("GPU Memory Used", 2048, "SmallData", "GpuNvidia"),
        make_sensor("GPU Memory Total", 8192, "SmallData", "GpuNvidia"),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        65.0, 72.0, 2048.0, 8192.0
    )


def test_intel_shared_memory():
    sensors = [
        make_sensor(
            "D3D Shared Memory Used",
            950,
            "SmallData",
            "GpuIntel",
        ),
        make_sensor(
            "D3D Shared Memory Total",
            16384,
            "SmallData",
            "GpuIntel",
        ),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        None, None, 950.0, 16384.0
    )


def test_maximum_gpu_usage():
    sensors = [
        make_sensor("GPU Core", 30, "Load", "GpuAmd"),
        make_sensor("GPU Total", 75, "Load", "GpuAmd"),
    ]

    assert windows.get_gpu_metrics(sensors)[0] == 75.0


def test_first_gpu_temperature():
    sensors = [
        make_sensor("GPU Core", 60, "Temperature", "GpuAmd"),
        make_sensor("GPU Hot Spot", 85, "Temperature", "GpuAmd"),
    ]

    assert windows.get_gpu_metrics(sensors)[1] == 60.0


def test_ignore_non_gpu_sensors():
    sensors = [
        make_sensor("CPU Package", 80),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        None, None, None, None
    )


def test_ignore_missing_gpu_values():
    sensors = [
        make_sensor("GPU Core", None, "Load", "GpuIntel"),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        None, None, None, None
    )


def test_ignore_unrelated_gpu_sensors():
    sensors = [
        make_sensor("GPU Core", 350, "Clock", "GpuIntel"),
    ]

    assert windows.get_gpu_metrics(sensors) == (
        None, None, None, None
    )


def test_zero_gpu_usage():
    sensors = [
        make_sensor("GPU Core", 0, "Load", "GpuIntel"),
    ]

    assert windows.get_gpu_metrics(sensors)[0] == 0.0


def test_nvidia_fallback(monkeypatch):
    monkeypatch.setattr(
        windows,
        "get_nvidia_metrics",
        lambda: (55.0, 70.0, 2048.0, 8192.0),
    )

    assert windows.get_gpu_metrics([]) == (
        55.0, 70.0, 2048.0, 8192.0
    )


def test_nvidia_overrides_helper(monkeypatch):
    sensors = [
        make_sensor("GPU Core", 30, "Load", "GpuNvidia"),
        make_sensor("GPU Core", 60, "Temperature", "GpuNvidia"),
        make_sensor("GPU Memory Used", 1024, "SmallData", "GpuNvidia"),
        make_sensor("GPU Memory Total", 4096, "SmallData", "GpuNvidia"),
    ]

    monkeypatch.setattr(
        windows,
        "get_nvidia_metrics",
        lambda: (80.0, 75.0, 2048.0, 8192.0),
    )

    assert windows.get_gpu_metrics(sensors) == (
        80.0, 75.0, 2048.0, 8192.0
    )


def test_partial_nvidia_metrics(monkeypatch):
    sensors = [
        make_sensor("GPU Core", 30, "Load", "GpuNvidia"),
        make_sensor("GPU Core", 60, "Temperature", "GpuNvidia"),
    ]

    monkeypatch.setattr(
        windows,
        "get_nvidia_metrics",
        lambda: (80.0, None, None, None),
    )

    assert windows.get_gpu_metrics(sensors) == (
        80.0, 60.0, None, None
    )


# helper communication

def test_reuse_running_helper(helper, monkeypatch):
    process, _ = helper

    popen = Mock()
    monkeypatch.setattr(windows.subprocess, "Popen", popen)

    assert windows._start_helper() is process

    popen.assert_not_called()


def test_read_valid_sensor_response(helper):
    process, responses = helper

    sensors = [
        make_sensor("CPU Package", 65),
    ]

    responses.put(json.dumps(sensors))

    assert windows.get_hardware_sensors() == sensors

    process.stdin.write.assert_called_once_with("read\n")
    process.stdin.flush.assert_called_once()


def test_read_empty_sensor_response(helper):
    _, responses = helper

    responses.put("[]")

    assert windows.get_hardware_sensors() == []
    assert windows._next_helper_restart == 0.0


@pytest.mark.parametrize(
    "response",
    [
        None,
        "",
        "invalid JSON",
        "{}",
        "null",
        "[1, 2, 3]",
        '["invalid sensor"]',
    ],
)
def test_invalid_helper_response(
    helper,
    monkeypatch,
    response,
):
    _, responses = helper

    responses.put(response)

    cleanup = Mock()

    monkeypatch.setattr(
        windows,
        "_stop_helper_locked",
        cleanup,
    )

    assert windows.get_hardware_sensors() == []

    cleanup.assert_called_once_with(graceful=False)

    assert windows._next_helper_restart > 0


def test_helper_response_timeout(helper, monkeypatch):
    _, responses = helper

    monkeypatch.setattr(
        responses,
        "get",
        Mock(side_effect=queue.Empty),
    )

    cleanup = Mock()

    monkeypatch.setattr(
        windows,
        "_stop_helper_locked",
        cleanup,
    )

    assert windows.get_hardware_sensors() == []

    cleanup.assert_called_once_with(graceful=False)

    responses.get.assert_called_once_with(
        timeout=windows.HELPER_RESPONSE_TIMEOUT
    )


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(),
        PermissionError(),
        OSError(),
    ],
)
def test_helper_start_failure(monkeypatch, error):
    monkeypatch.setattr(
        windows,
        "_start_helper",
        Mock(side_effect=error),
    )

    assert windows.get_hardware_sensors() == []
    assert windows._next_helper_restart > 0


def test_broken_helper_pipe(helper, monkeypatch):
    process, _ = helper

    process.stdin.write.side_effect = BrokenPipeError()

    cleanup = Mock()

    monkeypatch.setattr(
        windows,
        "_stop_helper_locked",
        cleanup,
    )

    assert windows.get_hardware_sensors() == []

    cleanup.assert_called_once_with(graceful=False)


def test_missing_helper_stdin(helper, monkeypatch):
    process, _ = helper

    process.stdin = None

    cleanup = Mock()

    monkeypatch.setattr(
        windows,
        "_stop_helper_locked",
        cleanup,
    )

    assert windows.get_hardware_sensors() == []

    cleanup.assert_called_once_with(graceful=False)


def test_missing_response_queue(helper, monkeypatch):
    monkeypatch.setattr(
        windows,
        "_helper_responses",
        None,
    )

    cleanup = Mock()

    monkeypatch.setattr(
        windows,
        "_stop_helper_locked",
        cleanup,
    )

    assert windows.get_hardware_sensors() == []

    cleanup.assert_called_once_with(graceful=False)


# restart cooldown

def test_restart_cooldown_after_failure(monkeypatch):
    monkeypatch.setattr(
        windows.time,
        "monotonic",
        lambda: 100.0,
    )

    windows._handle_helper_failure()

    assert windows._next_helper_restart == (
        100.0 + windows.HELPER_RESTART_COOLDOWN
    )


def test_skip_restart_during_cooldown(monkeypatch):
    monkeypatch.setattr(
        windows.time,
        "monotonic",
        lambda: 105.0,
    )

    monkeypatch.setattr(
        windows,
        "_next_helper_restart",
        110.0,
    )

    start = Mock()

    monkeypatch.setattr(
        windows,
        "_start_helper",
        start,
    )

    assert windows.get_hardware_sensors() == []

    start.assert_not_called()


def test_restart_after_cooldown(helper, monkeypatch):
    process, responses = helper

    monkeypatch.setattr(
        windows.time,
        "monotonic",
        lambda: 110.0,
    )

    monkeypatch.setattr(
        windows,
        "_next_helper_restart",
        110.0,
    )

    start = Mock(return_value=process)

    monkeypatch.setattr(
        windows,
        "_start_helper",
        start,
    )

    sensors = [
        make_sensor("CPU Package", 65),
    ]

    responses.put(json.dumps(sensors))

    assert windows.get_hardware_sensors() == sensors

    start.assert_called_once()

    assert windows._next_helper_restart == 0.0


def test_failed_restart_renews_cooldown(monkeypatch):
    monkeypatch.setattr(
        windows.time,
        "monotonic",
        lambda: 110.0,
    )

    monkeypatch.setattr(
        windows,
        "_next_helper_restart",
        110.0,
    )

    monkeypatch.setattr(
        windows,
        "_start_helper",
        Mock(side_effect=OSError()),
    )

    assert windows.get_hardware_sensors() == []

    assert windows._next_helper_restart == (
        110.0 + windows.HELPER_RESTART_COOLDOWN
    )


# shutdown

def test_stop_without_running_helper():
    windows._stop_helper()

    assert windows._helper_process is None


def test_graceful_helper_shutdown(helper):
    process, _ = helper

    process.poll.side_effect = [None, 0]

    windows._stop_helper()

    process.stdin.write.assert_called_once_with("quit\n")
    process.stdin.flush.assert_called_once()
    process.kill.assert_not_called()

    process.stdin.close.assert_called_once()
    process.stdout.close.assert_called_once()

    assert windows._helper_process is None
    assert windows._helper_responses is None
    assert windows._helper_reader is None


def test_force_helper_shutdown(helper):
    process, _ = helper

    windows._stop_helper_locked(graceful=False)

    process.stdin.write.assert_not_called()
    process.kill.assert_called_once()

    process.wait.assert_called_once_with(
        timeout=windows.HELPER_SHUTDOWN_TIMEOUT
    )

    assert windows._helper_process is None


def test_graceful_shutdown_timeout(helper):
    process, _ = helper

    process.wait.side_effect = [
        subprocess.TimeoutExpired(
            "HardwareHelper",
            windows.HELPER_SHUTDOWN_TIMEOUT,
        ),
        0,
    ]

    windows._stop_helper()

    process.kill.assert_called_once()

    assert process.wait.call_count == 2
    assert windows._helper_process is None


def test_already_exited_helper(helper):
    process, _ = helper

    process.poll.return_value = 0

    windows._stop_helper()

    process.stdin.write.assert_not_called()
    process.kill.assert_not_called()

    process.wait.assert_called_once()

    assert windows._helper_process is None


def test_reader_thread_cleanup(helper, monkeypatch):
    reader = Mock()
    reader.is_alive.return_value = False

    monkeypatch.setattr(
        windows,
        "_helper_reader",
        reader,
    )

    windows._stop_helper_locked(graceful=False)

    reader.join.assert_called_once_with(
        timeout=windows.HELPER_SHUTDOWN_TIMEOUT
    )

    assert windows._helper_reader is None


# bg output reader

def test_reader_collects_responses():
    process = Mock()
    process.stdout = iter([
        '[{"value": 65}]\n',
        '[{"value": 70}]\n',
    ])

    responses = queue.Queue()

    windows._read_helper_output(process, responses)

    assert responses.get_nowait() == '[{"value": 65}]\n'
    assert responses.get_nowait() == '[{"value": 70}]\n'
    assert responses.get_nowait() is None
    assert responses.empty()


def test_reader_missing_stdout():
    process = Mock()
    process.stdout = None

    responses = queue.Queue()

    windows._read_helper_output(process, responses)

    assert responses.get_nowait() is None


@pytest.mark.parametrize(
    "error",
    [OSError(), ValueError()],
)
def test_reader_handles_stream_failure(error):
    def broken_stream():
        yield "[]\n"
        raise error

    process = Mock()
    process.stdout = broken_stream()

    responses = queue.Queue()

    windows._read_helper_output(process, responses)

    assert responses.get_nowait() == "[]\n"
    assert responses.get_nowait() is None


# helper initialization

@pytest.mark.parametrize(
    "platform, expected_flags",
    [
        ("win32", 0x08000000),
        ("linux", 0),
    ],
)
def test_start_new_helper(
    monkeypatch,
    platform,
    expected_flags,
):
    monkeypatch.setattr(
        windows.sys,
        "platform",
        platform,
    )

    monkeypatch.setattr(
        windows.subprocess,
        "CREATE_NO_WINDOW",
        0x08000000,
        raising=False,
    )

    process = Mock()
    process.poll.return_value = None

    popen = Mock(return_value=process)

    monkeypatch.setattr(
        windows.subprocess,
        "Popen",
        popen,
    )

    reader = Mock()
    thread = Mock(return_value=reader)

    monkeypatch.setattr(
        windows.threading,
        "Thread",
        thread,
    )

    assert windows._start_helper() is process

    popen.assert_called_once_with(
        [str(windows.HELPER_PATH)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=expected_flags,
    )

    assert windows._helper_process is process
    assert windows._helper_reader is reader
    assert isinstance(
        windows._helper_responses,
        queue.Queue,
    )

    thread.assert_called_once_with(
        target=windows._read_helper_output,
        args=(process, windows._helper_responses),
        daemon=True,
        name="hardware-helper-reader",
    )

    reader.start.assert_called_once()


def test_replace_exited_helper(helper, monkeypatch):
    old_process, old_responses = helper

    old_process.poll.return_value = 1

    new_process = Mock()
    new_process.poll.return_value = None

    monkeypatch.setattr(
        windows.subprocess,
        "Popen",
        Mock(return_value=new_process),
    )

    monkeypatch.setattr(
        windows.threading,
        "Thread",
        Mock(return_value=Mock()),
    )

    assert windows._start_helper() is new_process

    old_process.wait.assert_called_once()
    old_process.stdin.close.assert_called_once()
    old_process.stdout.close.assert_called_once()

    assert windows._helper_process is new_process
    assert windows._helper_responses is not old_responses


# failure handling cleanup

@pytest.mark.parametrize(
    "error",
    [
        OSError(),
        subprocess.TimeoutExpired("HardwareHelper", 2),
    ],
)
def test_shutdown_failure(helper, error, capsys):
    process, _ = helper

    process.wait.side_effect = error

    windows._stop_helper_locked(graceful=False)

    assert windows._helper_process is None
    assert windows._helper_responses is None
    assert windows._helper_reader is None

    process.stdin.close.assert_called_once()
    process.stdout.close.assert_called_once()

    assert "shutdown failed" in capsys.readouterr().err


def test_cleanup_without_stdin(helper):
    process, _ = helper

    process.stdin = None

    windows._stop_helper()

    process.kill.assert_called_once()
    process.stdout.close.assert_called_once()


def test_cleanup_without_stdout(helper):
    process, _ = helper

    process.stdout = None

    windows._stop_helper_locked(graceful=False)

    process.stdin.close.assert_called_once()

    assert windows._helper_process is None


@pytest.mark.parametrize(
    "error",
    [OSError(), ValueError()],
)
def test_stream_close_failure(helper, error):
    process, _ = helper

    process.stdin.close.side_effect = error
    process.stdout.close.side_effect = error

    windows._stop_helper_locked(graceful=False)

    assert windows._helper_process is None
    assert windows._helper_responses is None
    assert windows._helper_reader is None


def test_reader_still_alive_after_join(
    helper,
    monkeypatch,
):
    process, _ = helper

    reader = Mock()
    reader.is_alive.return_value = True

    monkeypatch.setattr(
        windows,
        "_helper_reader",
        reader,
    )

    windows._stop_helper_locked(graceful=False)

    reader.join.assert_called_once_with(
        timeout=windows.HELPER_SHUTDOWN_TIMEOUT
    )

    process.stdout.close.assert_not_called()

    assert windows._helper_process is None