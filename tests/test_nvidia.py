import subprocess
from unittest.mock import Mock

import pytest

from system_monitor.hardware import nvidia


NO_METRICS = (None, None, None, None)


def test_find_nvidia_smi_on_path(monkeypatch):
    executable = "/example/nvidia-smi"

    monkeypatch.setattr(
        nvidia.shutil,
        "which",
        lambda name: executable,
    )

    assert nvidia._find_nvidia_smi() == executable


def test_find_nvidia_smi_windows_fallback(monkeypatch):
    monkeypatch.setattr(nvidia.sys, "platform", "win32")
    monkeypatch.setattr(nvidia.shutil, "which", lambda name: None)

    monkeypatch.setattr(
        nvidia.Path,
        "exists",
        lambda self: "NVSMI" in str(self),
    )

    result = nvidia._find_nvidia_smi()

    assert result is not None
    assert "NVSMI" in result
    assert result.endswith("nvidia-smi.exe")


def test_find_nvidia_smi_windows_missing(monkeypatch):
    monkeypatch.setattr(nvidia.sys, "platform", "win32")
    monkeypatch.setattr(nvidia.shutil, "which", lambda name: None)
    monkeypatch.setattr(nvidia.Path, "exists", lambda self: False)

    assert nvidia._find_nvidia_smi() is None


def test_find_nvidia_smi_linux_missing(monkeypatch):
    monkeypatch.setattr(nvidia.sys, "platform", "linux")
    monkeypatch.setattr(nvidia.shutil, "which", lambda name: None)

    assert nvidia._find_nvidia_smi() is None


@pytest.fixture
def mock_nvidia(monkeypatch):
    monkeypatch.setattr(
        nvidia,
        "_find_nvidia_smi",
        lambda: "nvidia-smi",
    )

    run = Mock()
    monkeypatch.setattr(nvidia.subprocess, "run", run)

    return run


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (
            "45, 62, 2048, 8192\n",
            (45.0, 62.0, 2048.0, 8192.0),
        ),
        (
            "45, 62, 2048, 8192\n"
            "80, 75, 4096, 16384\n",
            (45.0, 62.0, 2048.0, 8192.0),
        ),
        (
            "45, N/A, 2048, 8192\n",
            (45.0, None, 2048.0, 8192.0),
        ),
        (
            "N/A, N/A, N/A, N/A\n",
            NO_METRICS,
        ),
        (
            "",
            NO_METRICS,
        ),
        (
            "45, 62\n",
            NO_METRICS,
        ),
        (
            "0, 35, 0, 8192\n",
            (0.0, 35.0, 0.0, 8192.0),
        ),
        (
            "12.5, 48.5, 1024.5, 8192\n",
            (12.5, 48.5, 1024.5, 8192.0),
        ),
    ],
    ids=[
        "valid-measurements",
        "multiple-gpus",
        "partial-measurements",
        "unavailable-measurements",
        "empty-output",
        "incomplete-output",
        "zero-values",
        "decimal-values",
    ],
)
def test_get_nvidia_metrics(mock_nvidia, output, expected):
    mock_nvidia.return_value = subprocess.CompletedProcess(
        args=["nvidia-smi"],
        returncode=0,
        stdout=output,
        stderr="",
    )

    assert nvidia.get_nvidia_metrics() == expected


def test_get_nvidia_metrics_missing_executable(monkeypatch):
    monkeypatch.setattr(
        nvidia,
        "_find_nvidia_smi",
        lambda: None,
    )

    run = Mock()
    monkeypatch.setattr(nvidia.subprocess, "run", run)

    assert nvidia.get_nvidia_metrics() == NO_METRICS

    run.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError(),
        OSError(),
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["nvidia-smi"],
        ),
        subprocess.TimeoutExpired(
            cmd=["nvidia-smi"],
            timeout=3,
        ),
    ],
    ids=[
        "file-not-found",
        "os-error",
        "subprocess-failure",
        "timeout",
    ],
)
def test_get_nvidia_metrics_subprocess_failure(
    mock_nvidia,
    error,
):
    mock_nvidia.side_effect = error

    assert nvidia.get_nvidia_metrics() == NO_METRICS


@pytest.mark.parametrize(
    ("platform", "expected_flags"),
    [
        ("win32", 0x08000000),
        ("linux", 0),
    ],
)
def test_get_nvidia_metrics_creation_flags(
    monkeypatch,
    mock_nvidia,
    platform,
    expected_flags,
):
    monkeypatch.setattr(nvidia.sys, "platform", platform)

    monkeypatch.setattr(
        nvidia.subprocess,
        "CREATE_NO_WINDOW",
        0x08000000,
        raising=False,
    )

    mock_nvidia.return_value = subprocess.CompletedProcess(
        args=["nvidia-smi"],
        returncode=0,
        stdout="45, 62, 2048, 8192\n",
        stderr="",
    )

    nvidia.get_nvidia_metrics()

    mock_nvidia.assert_called_once_with(
        [
            "nvidia-smi",
            "--query-gpu=utilization.gpu,temperature.gpu,"
            "memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=3,
        creationflags=expected_flags,
    )