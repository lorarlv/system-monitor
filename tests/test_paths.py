from pathlib import Path
from types import SimpleNamespace

from system_monitor import paths


def test_source_resource_path(monkeypatch):
    monkeypatch.setattr(
        paths,
        "sys",
        SimpleNamespace(frozen=False),
    )

    project_root = (
        Path(paths.__file__).resolve().parents[2]
    )

    assert paths.resource_path(
        "frontend", "dist", "index.html"
    ) == (
        project_root / "frontend" / "dist" / "index.html"
    )


def test_source_root_path(monkeypatch):
    monkeypatch.setattr(
        paths,
        "sys",
        SimpleNamespace(),
    )

    assert paths.resource_path() == (
        Path(paths.__file__).resolve().parents[2]
    )


def test_frozen_resource_path(tmp_path, monkeypatch):
    monkeypatch.setattr(
        paths,
        "sys",
        SimpleNamespace(
            frozen=True,
            _MEIPASS=str(tmp_path),
        ),
    )

    assert paths.resource_path(
        "frontend", "dist", "index.html"
    ) == (
        tmp_path / "frontend" / "dist" / "index.html"
    )


def test_frozen_helper_path(tmp_path, monkeypatch):
    monkeypatch.setattr(
        paths,
        "sys",
        SimpleNamespace(
            frozen=True,
            _MEIPASS=str(tmp_path),
        ),
    )

    assert paths.resource_path(
        "vendor",
        "HardwareHelper",
        "HardwareHelper.exe",
    ) == (
        tmp_path
        / "vendor"
        / "HardwareHelper"
        / "HardwareHelper.exe"
    )


def test_frozen_root_path(tmp_path, monkeypatch):
    monkeypatch.setattr(
        paths,
        "sys",
        SimpleNamespace(
            frozen=True,
            _MEIPASS=str(tmp_path),
        ),
    )

    assert paths.resource_path() == tmp_path