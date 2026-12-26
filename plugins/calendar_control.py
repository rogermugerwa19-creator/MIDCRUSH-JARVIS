"""Google Calendar integration for JARVIS.

Reading is immediate. Creating and deleting events requires a user-confirmed
HUD action through core.confirm, not a model-supplied confirmation argument.
"""
from __future__ import annotations

from core import outcome
from plugins import _google_core as google


PLUGIN = {
    "name": "calendar_control",
    "description": (
        "Access the user's Google Calendar after Google Workspace authorization. "
        "Use action='list' to read upcoming events, action='create' to request a "
        "new event, and action='delete' to request removing an event by its ID. "
        "Creating and deleting events always requires the user's on-screen CONFIRM "
        "action. Use action='authorize' for the one-time Google sign-in."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "authorize | status | list | create | delete"
            },
            "max_results": {
                "type": "INTEGER",
                "description": "Maximum upcoming events to return, 1 to 15"
            },
            "summary": {
                "type": "STRING",
                "description": "Event title"
            },
            "start": {
                "type": "STRING",
                "description": "Start date/time in ISO format, such as 2026-12-27T09:00"
            },
            "end": {
                "type": "STRING",
                "description": "End date/time in ISO format, such as 2026-12-27T10:00"
            },
            "timezone": {
                "type": "STRING",
                "description": "IANA time zone, default Africa/Kampala"
            },
            "location": {
                "type": "STRING",
                "description": "Optional event location"
            },
            "event_description": {
                "type": "STRING",
                "description": "Optional event notes"
            },
            "event_id": {
                "type": "STRING",
                "description": "Google Calendar event ID returned by action=list"
            }
        },
        "required": ["action"]
    }
}


PLUGIN_SETTINGS = {
    "namespace": "google_workspace",
    "title": "GOOGLE WORKSPACE",
    "fields": [
        {
            "key": "client_secret_file",
            "type": "text",
            "label": "Google OAuth Desktop client JSON path",
            "default": "config/client_secret.json",
            "placeholder": "config/client_secret.json"
        },
        {
            "key": "calendar_id",
            "type": "text",
            "label": "Calendar ID",
            "default": "primary",
            "placeholder": "primary"
        }
    ],
    "action": {
        "label": "CHECK GOOGLE CONNECTION",
        "run": google.check_connection
    }
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "status").strip().lower()

    try:
        if action == "authorize":
            message = google.start_authorization(player=player)
            if message.startswith("Google sign-in has been opened"):
                return outcome.started("google_workspace_auth", destination="browser")
            if message.startswith("Google sign-in is already running"):
                return message
            return outcome.failed("calendar_control", message)

        if action == "status":
            ok, message = google.check_connection()
            return (
                outcome.done("calendar_control", result="connected", detail=message)
                if ok else outcome.failed("calendar_control", message)
            )

        if action == "list":
            return google.list_calendar_events(
                max_results=params.get("max_results", 8)
            )

        if action == "create":
            return google.request_calendar_create(
                player,
                params.get("summary", ""),
                params.get("start", ""),
                params.get("end", ""),
                timezone_name=params.get("timezone", "Africa/Kampala"),
                location=params.get("location", ""),
                description=params.get("event_description", ""),
            )

        if action == "delete":
            return google.request_calendar_delete(
                player,
                params.get("event_id", ""),
            )

        return outcome.failed(
            "calendar_control",
            f"unsupported action {action!r}; use authorize, status, list, create, or delete",
        )
    except Exception as exc:
        return outcome.failed(
            "calendar_control",
            f"Calendar operation failed: {type(exc).__name__}: {exc}",
        )
