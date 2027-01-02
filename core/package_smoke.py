"""Non-interactive integrity check for the frozen Windows portable build.

This module is intentionally safe to run before the desktop UI, audio devices,
camera, Gemini session, dashboard server, or external connector actions start.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

APP_FILES = (
    "actions/web_search.py",
    "actions/open_app.py",
    "plugins/gmail_control.py",
    "plugins/calendar_control.py",
    "plugins/google_workspace.py",
    "plugins/workflow_assistant.py",
)

RESOURCE_FILES = (
    "core/prompt.txt",
    "core/face_model.obj",
    "dashboard/server.py",
    "dashboard/static/app.html",
    "dashboard/static/login.html",
    "dashboard/static/crypto-js.min.js",
    "models/hands/palm_detection_mediapipe_2023feb.onnx",
    "models/hands/handpose_estimation_mediapipe_2023feb.onnx",
    "models/face/face_detection_yunet_2023mar.onnx",
    "models/face/face_recognition_sface_2021dec_int8.onnx",
    "agents/general.md",
    "agents/researcher.md",
    "locales/en.json",
    "locales/names/language_names.json",
    "config/jarvis.ico",
)

REQUIRED_IMPORTS = (
    "numpy",
    "sounddevice",
    "google.genai",
    "PyQt6",
    "ui",
    "cv2",
    "fastapi",
    "uvicorn",
    "cryptography",
    "playwright",
)


def check_bundle(app_dir: Path, resource_dir: Path) -> list[str]:
    """Return missing package paths without reading or modifying user data."""
    app_dir = Path(app_dir)
    resource_dir = Path(resource_dir)
    errors: list[str] = []

    for relative in APP_FILES:
        if not (app_dir / relative).is_file():
            errors.append(f"app/{relative}")
    for relative in RESOURCE_FILES:
        if not (resource_dir / relative).is_file():
            errors.append(f"resource/{relative}")
    return errors


def run_package_smoke_test() -> int:
    """Check the frozen build and dynamic registries without starting JARVIS."""
    frozen = bool(getattr(sys, "frozen", False))
    app_dir = (
        Path(sys.executable).resolve().parent
        if frozen else Path(__file__).resolve().parents[1]
    )
    resource_dir = Path(getattr(sys, "_MEIPASS", app_dir)).resolve()
    errors = check_bundle(app_dir, resource_dir)

    # PyInstaller's frozen path is not guaranteed to include the onedir root
    # for filesystem-discovered plugin modules. Put that exact root first.
    app_root = str(app_dir.resolve())
    if app_root not in sys.path:
        sys.path.insert(0, app_root)

    for module_name in REQUIRED_IMPORTS:
        try:
            importlib.import_module(module_name)
        except Exception as exc:
            errors.append(
                f"import {module_name}: {type(exc).__name__}: {exc}"
            )

    # Playwright's Python package computes its Node and CLI paths relative to
    # inspect.getfile(playwright). Confirm both are real files in the frozen
    # folder without launching Node or downloading browser binaries.
    try:
        from playwright._impl._driver import compute_driver_executable

        node_executable, cli_script = compute_driver_executable()
        if not Path(node_executable).is_file():
            errors.append(f"Playwright Node executable missing: {node_executable}")
        if not Path(cli_script).is_file():
            errors.append(f"Playwright CLI script missing: {cli_script}")
    except Exception as exc:
        errors.append(
            f"Playwright driver: {type(exc).__name__}: {exc}"
        )

    try:
        from core.action_loader import discover_actions
        from core.plugin_loader import discover_plugins

        actions = discover_actions(
            actions_dir=app_dir / "actions",
            reserved_names=set(),
            logger=lambda _message: None,
        )
        plugins = discover_plugins(
            plugins_dir=app_dir / "plugins",
            core_tool_names=actions.names(),
            logger=lambda _message: None,
            notify=lambda _message: None,
        )
        for name in ("web_search", "open_app"):
            if not actions.has(name):
                errors.append(f"action not discovered: {name}")
        for name in ("gmail_control", "calendar_control", "workflow_assistant"):
            if not plugins.has(name):
                errors.append(f"plugin not discovered: {name}")
    except Exception as exc:
        errors.append(f"registry discovery: {type(exc).__name__}: {exc}")

    if errors:
        print("[JARVIS package smoke] FAIL")
        for error in errors:
            print(f" - {error}")
        return 1

    print("[JARVIS package smoke] PASS")
    print(" - required bundle files are present")
    print(" - required runtime imports are available")
    print(" - dynamic action and plugin registries loaded")
    print(" - no UI, camera, microphone, Gemini session, or connector action was started")
    return 0
