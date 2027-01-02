# Windows Portable Build Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reproducible Windows x64 portable ZIP for MIDCRUSH-JARVIS and smoke-test the frozen executable.

**Architecture:** Use PyInstaller onedir with the legacy folder layout so the app's runtime-relative paths and filesystem-based plugin/action discovery remain valid. A dedicated early CLI smoke test checks package contents, imports and discovery without entering the desktop/audio/network runtime. A Windows GitHub Actions workflow builds, smoke-tests and uploads the ZIP artifact.

**Tech Stack:** Python 3.11, PyInstaller 6, GitHub Actions Windows runner, standard-library unittest.

**Spec:** `docs/superpowers/specs/2027-01-02-windows-portable-build-design.md`

## Current execution status (2027-01-02)

- Packaged application source revision: `4a3692790b8f47fb85ff741c31cbfc5979ce1cda`.
- Python validation passed on this revision: run `53235390205`.
- Windows desktop/action regression passed on this revision: run `53235390201`.
- Windows portable package run `53235390248` completed successfully. The PyInstaller build, launch-free frozen-executable smoke test, ZIP creation and artifact upload all passed.
- Uploaded artifact: `MIDCRUSH-JARVIS-windows-x64` (283,310,540 bytes), artifact ID `18440735409`.
- Artifact SHA-256: `814ffcd50e303906ca1c630719b6741d1778bf86848ede00110c80b377db64c5`. GitHub Actions retention expires on 2027-01-16 at 02:27:33 UTC.
- The package is an unsigned Windows x64 onedir ZIP, not an installer or a published Release. It does not include Playwright browser binaries.
- Playwright's filesystem-relative Node driver is collected explicitly; the smoke test checks both `node.exe` and `package/cli.js` paths before artifact creation.
- The plan update recorded after the build is documentation-only; it does not change the packaged application source revision.

## Global Constraints

- Continue on `feature/jarvis-remote-hud`; keep PR #21 open, draft and unmerged.
- Use PyInstaller onedir with `contents_directory="."` to preserve executable-relative file paths.
- Keep dynamically discovered `actions/*.py` and `plugins/*.py` source files beside the executable.
- Package only explicit runtime assets; never copy local configuration, credentials, OAuth tokens, memory or logs.
- The smoke-test mode must not connect to Gemini or external apps, open the UI, or access audio/video devices.
- Do not embed Playwright browser binaries in this initial portable ZIP.
- No merge, release publication, deployment, or on-device test is authorized by this plan.

## Review Focus

1. Missing source folder or resource file — smoke test must name the missing path and fail non-zero.
2. Dynamic action/plugin import missing a hidden dependency — smoke test must discover valid built-ins and fail if discovery is empty.
3. Runtime secrets accidentally present in the bundle — packaging test must reject API-key/OAuth/user-data files.
4. Frozen app path differences — smoke test must validate the executable directory and PyInstaller resource directory separately.
5. Launch-free smoke mode accidentally entering UI/audio/network startup — test must pin the branch before those imports.

---

### Task 1: Add failing package-contract tests

**Files:**
- Create: `tools/test_windows_package.py`
- Modify: `.github/workflows/python-validation.yml`

**Interfaces:**
- The test contract covers `MIDCRUSH-JARVIS.spec`, `core/package_smoke.py`, the early `--package-smoke-test` branch in `main.py`, and `.github/workflows/windows-package.yml`.

- [x] **Step 1: Write failing tests** for:
  - onedir legacy root layout and explicit required data directories;
  - presence of dynamic action/plugin source folders and dashboard/model resources;
  - exclusion of credentials and user state from the spec;
  - early handling of `--package-smoke-test` before UI/audio imports;
  - smoke-test failure for missing required files and success for complete temporary fixtures;
  - Windows packaging workflow build, smoke-test and artifact-upload steps.
- [x] **Step 2: Register the test in Python validation CI.**
- [x] **Step 3: Trigger CI and confirm RED** is caused by the missing package spec/smoke implementation, not a test syntax error.

### Task 2: Implement the spec and launch-free smoke test

**Files:**
- Create: `MIDCRUSH-JARVIS.spec`
- Create: `core/package_smoke.py`
- Modify: `main.py`

**Interfaces:**
- `core.package_smoke.check_bundle(app_dir: Path, resource_dir: Path) -> list[str]` returns missing/invalid required paths.
- `core.package_smoke.run_package_smoke_test() -> int` checks bundle paths, critical runtime imports and action/plugin discovery; it prints a concise result and returns 0 only when all required checks pass.
- `main.py` handles `--package-smoke-test` after its minimal stdlib setup and before importing UI/audio/Gemini runtime modules.

- [x] **Step 1: Implement path checks** using explicit required paths for action/plugin sources, prompt/avatar/model data, dashboard pages, agents and locales.
- [x] **Step 2: Add runtime import and discovery checks** without network, camera, microphone, UI or account actions.
- [x] **Step 3: Add the early CLI branch** in `main.py`.
- [x] **Step 4: Add PyInstaller analysis data and hidden imports** for dynamic action/plugin modules; set the EXE contents directory to `.`; use the existing icon; build as onedir and windowed.
- [x] **Step 5: Run Python package-contract tests and all current Python tests**; compile changed modules.

### Task 3: Add Windows build workflow and first-run notes

**Files:**
- Create: `.github/workflows/windows-package.yml`
- Create: `docs/WINDOWS_PORTABLE_BUILD.md`
- Modify: `.github/workflows/python-validation.yml` only if test registration needs adjustment.

- [x] **Step 1: Create a Windows x64 Actions workflow** for pull requests to `main` and manual dispatch.
- [x] **Step 2: Install the declared application requirements and PyInstaller 6**, build from the spec, and run `dist/MIDCRUSH-JARVIS/MIDCRUSH-JARVIS.exe --package-smoke-test` (Windows runner passed).
- [x] **Step 3: Add first-run notes** explaining extraction, first-run Gemini key setup, keeping the folder together, and the Playwright browser limitation.
- [x] **Step 4: Zip the whole onedir folder** as `MIDCRUSH-JARVIS-windows-x64.zip` and upload it as a workflow artifact.
- [x] **Step 5: Trigger the workflow and inspect the actual result**; the package build, smoke test, ZIP and artifact upload all passed.

### Task 4: Verify, review and record

- [x] **Step 1: Run the full Python validation workflow** and the existing Windows desktop/action regression workflow on the latest head.
- [x] **Step 2: Verify the Windows package workflow succeeds**, including the executable smoke-test and uploaded artifact metadata.
- [x] **Step 3: Review spec data paths, dynamic imports, secrets exclusion, CLI ordering and first-run notes.**
- [x] **Step 4: Record exact workflow run IDs, artifact name, packaged source commit and unperformed device checks in this plan.
- [x] **Step 5: Keep PR #21 open, draft and unmerged.**

## Execution Notes

- Execution method: native implementation through the connected GitHub repository tools, Context7 PyInstaller documentation, and Superpowers TDD/verification.
- No local shell or local Windows desktop is available in this session. Build execution and smoke testing therefore run on GitHub's hosted Windows runner; physical-device testing remains a separate user-side check.
- The user explicitly asked to proceed with the packaging/build milestone. Continue without another method-selection checkpoint.


## Verified delivery and remaining device checks

- Windows package workflow run: `53235390248` — success.
- Python validation run: `53235390205` — success.
- Windows desktop/action regression run: `53235390201` — success.
- Artifact: `MIDCRUSH-JARVIS-windows-x64`, ID `18440735409`, 283,310,540 bytes, expires 2027-01-16 02:27:33 UTC.
- Artifact SHA-256: `814ffcd50e303906ca1c630719b6741d1778bf86848ede00110c80b377db64c5`.
- Verified in CI: the frozen EXE package smoke test completed with exit code 0; the ZIP artifact was uploaded.
- Not verified on the user's own computer: live microphone and speaker operation, webcam gesture recognition, GPU/display driver compatibility, browser automation after installing browser binaries, Google OAuth consent, and real connected-account operations.
- Keep PR #21 open, draft and unmerged until target-device testing and review are complete.
