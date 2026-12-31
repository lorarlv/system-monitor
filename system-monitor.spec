import sys
from pathlib import Path

project_root = Path(SPECPATH)
frontend_dist = project_root / "frontend" / "dist"
helper_dir = project_root / "vendor" / "HardwareHelper"

is_windows = sys.platform == "win32"

if not (frontend_dist / "index.html").is_file():
    raise FileNotFoundError(
        "Frontend build not found. Run npm run build "
        "inside the frontend directory first."
    )

datas = [(str(frontend_dist), "frontend/dist")]

if is_windows:
    if not (helper_dir / "HardwareHelper.exe").is_file():
        raise FileNotFoundError(
            "Windows hardware helper not found. "
            "Publish the hardware helper before packaging."
        )

    datas.append((str(helper_dir), "vendor/HardwareHelper"))

a = Analysis(
    [str(project_root / "build_entry.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SystemMonitor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=is_windows,
    console=not is_windows,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=is_windows,
    upx_exclude=[],
    name="SystemMonitor",
)