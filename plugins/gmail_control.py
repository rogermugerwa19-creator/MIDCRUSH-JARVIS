"""Gmail integration for JARVIS.

Supports message search and draft creation. Sending always goes through the
human confirmation banner in core.confirm; the model cannot self-confirm it.
"""
from __future__ import annotations

from core import outcome
from plugins import _google_core as google


PLUGIN = {
    "name": "gmail_control",
    "description": (
        "Access the user's Gmail account after Google Workspace authorization. "
        "Use action='search' to find messages with Gmail search syntax, action='draft' "
        "to save an email draft, and action='send' to request sending an email. "
        "Sending is never immediate: it requires the user's on-screen CONFIRM action. "
        "Use action='authorize' for the one-time Google sign-in."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "authorize | status | search | draft | send"
            },
            "query": {
                "type": "STRING",
                "description": "Gmail search syntax, for example from:someone@example.com or subject:receipt"
            },
            "to": {
                "type": "STRING",
                "description": "Recipient email address"
            },
            "subject": {
                "type": "STRING",
                "description": "Email subject"
            },
            "body": {
                "type": "STRING",
                "description": "Email message body"
            },
            "max_results": {
                "type": "INTEGER",
                "description": "Maximum number of search results, 1 to 15"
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
            return outcome.failed("gmail_control", message)

        if action == "status":
            ok, message = google.check_connection()
            return (
                outcome.done("gmail_control", result="connected", detail=message)
                if ok else outcome.failed("gmail_control", message)
            )

        if action == "search":
            return google.search_gmail(
                params.get("query", ""),
                max_results=params.get("max_results", 8),
            )

        if action == "draft":
            return google.create_gmail_draft(
                params.get("to", ""),
                params.get("subject", ""),
                params.get("body", ""),
            )

        if action == "send":
            return google.request_gmail_send(
                player,
                params.get("to", ""),
                params.get("subject", ""),
                params.get("body", ""),
            )

        return outcome.failed(
            "gmail_control",
            f"unsupported action {action!r}; use authorize, status, search, draft, or send",
        )
    except Exception as exc:
        return outcome.failed(
            "gmail_control",
            f"Gmail operation failed: {type(exc).__name__}: {exc}",
        )
