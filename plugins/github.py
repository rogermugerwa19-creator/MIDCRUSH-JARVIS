"""Read-only GitHub connector using a fine-grained personal access token.

The token is stored with Windows DPAPI, not in api_keys.json or the repository.
This first version can inspect repositories, issues and pull requests; it cannot
create, edit, merge or delete anything.
"""
from __future__ import annotations

import urllib.parse

PLUGIN = {
    "name": "github",
    "description": (
        "Read-only access to the user's GitHub repositories, issues and pull "
        "requests. Supports listing repositories, searching repository names, "
        "listing issues and pull requests, and repository summaries. It cannot "
        "write, merge, close or delete GitHub resources."
    ),
    "tier": "core",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "operation": {
                "type": "STRING",
                "enum": ["list_repositories", "list_issues", "list_pull_requests", "repo_summary"],
                "description": "Read-only GitHub operation.",
            },
            "query": {"type": "STRING", "description": "Optional repository name/description filter."},
            "owner": {"type": "STRING", "description": "Repository owner."},
            "repo": {"type": "STRING", "description": "Repository name."},
            "state": {
                "type": "STRING", "enum": ["open", "closed", "all"],
                "description": "Issue or pull-request state; defaults to open.",
            },
        },
        "required": ["operation"],
    },
}

PLUGIN_SETTINGS = {
    "namespace": "github",
    "title": "GitHub account (read-only)",
    "fields": [
        {
            "key": "token", "label": "Fine-grained GitHub access token",
            "type": "password", "secure": True,
            "placeholder": "Enter once; stored encrypted on this Windows account",
        },
    ],
    "action": {"label": "CONNECT / TEST GITHUB", "run": None},
}


def _token() -> str:
    from plugins._secure_store import load_secret
    token = load_secret("github_pat")
    if not token:
        raise RuntimeError("GitHub is not connected. Open Plugins Hub → Plugin Settings and connect it.")
    return token


def _request(path: str, params: dict | None = None):
    import requests
    url = "https://api.github.com" + path
    response = requests.get(
        url,
        params=params or {},
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {_token()}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=(8, 20),
    )
    if response.status_code == 401:
        raise RuntimeError("GitHub rejected the token. Check it and reconnect.")
    if response.status_code == 403:
        raise RuntimeError("GitHub denied access or the API rate limit was reached. Check token permissions.")
    response.raise_for_status()
    return response.json()


def _connect(settings: dict):
    token = str(settings.get("token") or "").strip()
    try:
        from plugins._secure_store import load_secret, save_secret
        if not token:
            token = load_secret("github_pat") or ""
        if not token:
            return False, "Enter a fine-grained GitHub token with read-only repository, issue and pull-request permissions."
        save_secret("github_pat", token)
        user = _request("/user")
        return True, f"Connected to GitHub as {user.get('login', 'account')}. Read-only access verified."
    except Exception as exc:
        return False, f"GitHub connection failed: {exc}"


PLUGIN_SETTINGS["action"]["run"] = _connect


def _repo_name(owner: str, repo: str) -> tuple[str, str]:
    owner = str(owner or "").strip()
    repo = str(repo or "").strip()
    if not owner or not repo or any(x in owner + repo for x in ("\n", "\r", "\x00")):
        raise ValueError("Provide both a valid repository owner and repository name.")
    return owner, repo


def _list_repositories(query: str) -> str:
    rows = _request("/user/repos", {"sort": "updated", "per_page": 50, "visibility": "all"})
    needle = query.strip().casefold()
    if needle:
        rows = [r for r in rows if needle in (r.get("name", "") + " " + (r.get("description") or "")).casefold()]
    if not rows:
        return "No matching GitHub repositories were found."
    return "GitHub repositories (up to 15):\n" + "\n".join(
        f"- {r.get('full_name')} | {r.get('private') and 'private' or 'public'} | "
        f"updated {r.get('updated_at', 'unknown')} | {r.get('html_url', '')}"
        for r in rows[:15]
    )


def _list_issues(owner: str, repo: str, state: str) -> str:
    owner, repo = _repo_name(owner, repo)
    rows = _request(
        f"/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}/issues",
        {"state": state, "per_page": 20},
    )
    rows = [r for r in rows if "pull_request" not in r]
    if not rows:
        return f"No {state} issues found in {owner}/{repo}."
    return f"Issues in {owner}/{repo}:\n" + "\n".join(
        f"- #{r.get('number')} {r.get('title')} | {r.get('state')} | "
        f"{r.get('html_url', '')}"
        for r in rows[:20]
    )


def _list_pull_requests(owner: str, repo: str, state: str) -> str:
    owner, repo = _repo_name(owner, repo)
    rows = _request(
        f"/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}/pulls",
        {"state": state, "per_page": 20, "sort": "updated", "direction": "desc"},
    )
    if not rows:
        return f"No {state} pull requests found in {owner}/{repo}."
    return f"Pull requests in {owner}/{repo}:\n" + "\n".join(
        f"- #{r.get('number')} {r.get('title')} | {r.get('state')} | "
        f"{r.get('html_url', '')}"
        for r in rows[:20]
    )


def _repo_summary(owner: str, repo: str) -> str:
    owner, repo = _repo_name(owner, repo)
    r = _request(
        f"/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}"
    )
    return (
        f"{r.get('full_name')}\n"
        f"Description: {r.get('description') or 'No description'}\n"
        f"Default branch: {r.get('default_branch', 'unknown')}\n"
        f"Stars: {r.get('stargazers_count', 0)} | Forks: {r.get('forks_count', 0)}\n"
        f"Open issues: {r.get('open_issues_count', 0)}\n"
        f"URL: {r.get('html_url', '')}"
    )


def run(parameters: dict, player=None, session_memory=None) -> str:
    operation = str(parameters.get("operation") or "").strip()
    state = str(parameters.get("state") or "open").strip().lower()
    if state not in {"open", "closed", "all"}:
        return "State must be open, closed or all."
    try:
        if operation == "list_repositories":
            return _list_repositories(str(parameters.get("query") or ""))
        if operation == "list_issues":
            return _list_issues(parameters.get("owner"), parameters.get("repo"), state)
        if operation == "list_pull_requests":
            return _list_pull_requests(parameters.get("owner"), parameters.get("repo"), state)
        if operation == "repo_summary":
            return _repo_summary(parameters.get("owner"), parameters.get("repo"))
        return "Unknown GitHub operation."
    except Exception as exc:
        return f"GitHub could not complete {operation}: {exc}"
