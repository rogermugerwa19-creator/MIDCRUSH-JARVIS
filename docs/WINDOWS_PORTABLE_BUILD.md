# MIDCRUSH-JARVIS — Windows Portable Build

The Windows CI workflow creates a **Windows x64 portable folder ZIP** named
`MIDCRUSH-JARVIS-windows-x64.zip`. It is an onedir distribution: the executable
must stay with the sibling folders and files.

## Download

1. Open the repository's [Actions page](https://github.com/rogermugerwa19-creator/MIDCRUSH-JARVIS/actions).
2. Open the successful **Windows portable package** run for the feature branch.
3. Find the **Artifacts** section and download `MIDCRUSH-JARVIS-windows-x64`.
4. Extract the complete folder from the ZIP.
5. Run `MIDCRUSH-JARVIS.exe` from inside that folder.

The uploaded artifact is temporary CI output, not a published GitHub Release.
The current workflow keeps it for 14 days.

## First launch

The application opens its normal Gemini setup screen. Enter your Gemini API key
there. No API key is included in the build or stored in this repository by the
packaging workflow.

Connect Gmail, Calendar, WhatsApp and any other supported integrations you intend
to use from the desktop **PLUGINS** manager. Only integrations that are installed,
enabled and connected will work.

## What's included

The package contains the native desktop application and reviewed runtime assets:
dynamic actions and plugins, the browser companion dashboard, agent prompt files,
locales, the face/hand model assets, the app icon and prompt resources.

It does not include user-specific data or credentials such as API keys, OAuth token
stores, personal memory, workflow history or local logs.

## Known first-build limitation

Playwright browser binaries are not included in this initial portable ZIP. The
browser automation features may need Chromium and Firefox installed separately.
The existing source setup route documents:

```powershell
python -m playwright install chromium firefox
```

This can require a separate Python installation. Native JARVIS voice, Gemini,
desktop controls and connected-app features do not rely on these browser downloads.

The EXE is not code-signed. Windows SmartScreen may display a warning for an
unfamiliar application. Use only the artifact uploaded by the repository's
GitHub Actions workflow.

## Verification scope

CI builds the Windows x64 onedir package and runs
`MIDCRUSH-JARVIS.exe --package-smoke-test`. That smoke mode checks required
bundle files, imports key runtime packages, and discovers selected dynamic actions
and plugins without starting the UI, camera, microphone, Gemini session or external
connector actions.

A hosted Windows runner cannot verify your actual webcam, microphone, GPU drivers,
local browser profiles, connected-account permissions or display scaling. Those
require a test on the target Windows computer after extracting the ZIP.
