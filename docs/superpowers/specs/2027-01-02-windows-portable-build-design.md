# Windows Portable Build — Design

**Date:** 2027-01-02  
**Project:** MIDCRUSH-JARVIS  
**Target:** Windows x64 portable onedir ZIP

## Goal

Produce a reproducible Windows x64 build of MIDCRUSH-JARVIS that can be extracted and launched without installing Python or the project's Python packages, while preserving the existing native desktop UI, Gemini startup flow, paired browser dashboard, plugin registry, and action registry.

## Architecture

Use PyInstaller's onedir format. Preserve the legacy root layout with `contents_directory="."` because `main.py` resolves writable configuration relative to the executable and discovers `actions/*.py` and `plugins/*.py` from sibling directories. Package those source directories as data as well as including their modules for dependency analysis.

Bundle only reviewed application assets: actions, plugins, dashboard static files, agents, locales, models, prompt/avatar resources, and the application icon. Do not bundle ignored runtime state such as API keys, OAuth tokens, plugin settings, personal memory, logs, or workflow records.

Add a non-interactive `--package-smoke-test` path before UI/audio startup. It checks required bundle files, imports critical runtime libraries, and exercises action/plugin discovery without connecting to Gemini, opening the camera, launching the dashboard, or performing external account actions.

GitHub Actions builds on a Windows x64 runner, runs the packaged executable's smoke test, and uploads a versioned portable ZIP as a workflow artifact. The initial package does not embed Playwright browser binaries; browser automation may still require the user to install supported browser engines using the documented setup route.

## Acceptance criteria

1. The PyInstaller onedir bundle keeps the executable, `actions/`, `plugins/`, `core/prompt.txt`, `dashboard/static/`, `models/`, `agents/`, and `locales/` at paths the current application expects.
2. Dynamic action and plugin source files remain present and loadable at runtime.
3. `MIDCRUSH-JARVIS.exe --package-smoke-test` exits successfully without opening the UI, using a camera/microphone, connecting to Gemini, or invoking external integrations.
4. The package contains no `config/api_keys.json`, OAuth token store, user memory, workflow history, or local logs.
5. A Windows x64 GitHub Actions build creates and uploads `MIDCRUSH-JARVIS-windows-x64.zip`.
6. The existing Python validation and Windows regression workflows remain green.
7. The build remains on `feature/jarvis-remote-hud`; PR #21 stays draft and unmerged. No release or deployment is created.

## Constraints and limitations

- Do not claim a real-device visual test or microphone/camera test from a cloud runner.
- Do not include credentials or ask for the user's Gemini key during packaging; the app's normal first-run setup remains responsible for it.
- Do not include Playwright browser payloads in this first package. Clearly disclose this limitation in the first-run notes.
- Do not replace the existing source installer or change normal source-run behavior.
