# JARVIS Workspace and Google Workspace setup

## JARVIS Workspace

1. Start JARVIS on Windows.
2. Select **WORKSPACE** in the bottom dock.
3. Choose a scope: Full workspace, PC control, Browser, Files and folders, or Research and planning.
4. Describe the outcome you want, not just a sequence of clicks.
5. Select **SEND TASK TO JARVIS**.

JARVIS sends the task to the existing Gemini session. It is instructed to plan, use the tools available to the current installation, verify important results, and report missing tools instead of pretending they worked. The task history in this first version is kept for the current app session.

Workspace mode does not bypass existing approvals. JARVIS must still ask before sending messages, deleting or overwriting files, submitting consequential forms, making purchases, or changing important system settings.

The workspace panel is an orchestration interface, not a promise that every Windows application is already controllable. Windows UI Automation, browser access, and the actual application controls determine what can be operated. Test each important workflow on the target PC before relying on it.

## Connect Google Workspace

The Google connector uses the user's own Google OAuth Desktop application. It does not ask for a Google account password.

### 1. Create a Google Cloud project

1. Open https://console.cloud.google.com/.
2. Create or select a project.
3. Open **APIs & Services → Library** and enable Gmail API, Google Calendar API, Google Drive API, Google Sheets API, and YouTube Data API v3.

### 2. Configure OAuth

1. Open Google Auth Platform (or **APIs & Services → OAuth consent screen**, depending on the console layout).
2. Configure the consent screen for your own use. If the app is in Testing mode, add the Google account you will use as a test user.
3. Open **APIs & Services → Credentials**.
4. Choose **Create Credentials → OAuth client ID**.
5. Select **Desktop app** as the application type.
6. Copy the generated client ID and client secret.

Only use OAuth credentials from a Google Cloud project you created or trust. Do not give JARVIS your Google password.

### 3. Connect inside JARVIS

1. Open **PLUGINS HUB → PLUGIN SETTINGS**.
2. Find **Google Workspace account**.
3. Paste the OAuth Desktop client ID and client secret.
4. Select **SAVE**.
5. Select **CONNECT GOOGLE ACCOUNT**.
6. Complete Google's sign-in and consent flow in the browser that opens.

JARVIS stores the OAuth token encrypted with Windows DPAPI for the current Windows user under `%LOCALAPPDATA%\MIDCRUSH-JARVIS\credentials`. The token is not committed to GitHub.

### Current Google connector permissions

- Gmail: search messages and create drafts. It does not send email.
- Calendar: read upcoming events.
- Drive: search files by name and view file metadata.
- Sheets: read a specified spreadsheet range. It does not edit cells.
- YouTube: read the signed-in channel's basic statistics.

Some Google APIs must be enabled in the Cloud project before their corresponding operation will work. Google's consent screen may also show an unverified-app warning for a personal project; proceed only if you created that OAuth client and recognise the requested permissions.