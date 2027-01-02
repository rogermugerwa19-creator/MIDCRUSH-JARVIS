# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec for the Windows portable build."""
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).resolve()


def source_modules(directory: str) -> list[str]:
    folder = ROOT / directory
    if not folder.is_dir():
        raise SystemExit(f"Required source directory is missing: {folder}")
    return [
        f"{directory}.{path.stem}"
        for path in sorted(folder.glob("*.py"))
        if path.is_file()
    ]


# These registries use spec_from_file_location at runtime. Keep the .py
# sources as real files beside the executable AND add them to analysis so
# PyInstaller can discover their non-standard dependencies.
# Playwright resolves node.exe and package/cli.js relative to its Python
# package path. Collect its driver files as filesystem data and its package
# modules as source files through hooks/hook-playwright.py.
playwright_datas, playwright_binaries, playwright_hiddenimports = collect_all("playwright")

hiddenimports = (
    source_modules("actions")
    + source_modules("plugins")
    + source_modules("providers")
    + collect_submodules("google.genai")
    + playwright_hiddenimports
)

# The official PyInstaller hooks-contrib hook for sounddevice collects the
# Windows PortAudio DLL. Keep that hook enabled by not excluding sounddevice.
binaries = playwright_binaries

datas = playwright_datas + [
    (str(ROOT / "actions"), "actions"),
    (str(ROOT / "plugins"), "plugins"),
    (str(ROOT / "dashboard"), "dashboard"),
    (str(ROOT / "agents"), "agents"),
    (str(ROOT / "locales"), "locales"),
    (str(ROOT / "models"), "models"),
    (str(ROOT / "core" / "prompt.txt"), "core"),
    (str(ROOT / "core" / "face_model.obj"), "core"),
    (str(ROOT / "config" / "jarvis.ico"), "config"),
    (str(ROOT / "LICENSE"), "."),
]

for relative in (
    "actions", "plugins", "dashboard", "agents", "locales", "models",
    "core/prompt.txt", "core/face_model.obj", "config/jarvis.ico", "LICENSE",
):
    if not (ROOT / relative).exists():
        raise SystemExit(f"Required build input is missing: {ROOT / relative}")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[str(ROOT / "hooks")],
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
    name="MIDCRUSH-JARVIS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "config" / "jarvis.ico"),
    contents_directory=".",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="MIDCRUSH-JARVIS",
)
