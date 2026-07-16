#!/usr/bin/env python3
"""Herdr event hook: show a rich native macOS notification on agent state change.

Triggered by the `pane.agent_status_changed` plugin event. Only fires for
`blocked` and `done`, since `working`/`idle`/`unknown` transitions are noise
for a "something needs me" notification.
"""

import json
import os
import subprocess
import sys

NOTIFY_STATES = {"blocked", "done"}
HERDR_BIN = os.environ.get("HERDR_BIN_PATH", "herdr")
EXCERPT_MAX_CHARS = 200


def herdr_json(*args):
    try:
        result = subprocess.run(
            [HERDR_BIN, *args], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return None


def workspace_label(workspace_id):
    if not workspace_id:
        return None
    response = herdr_json("workspace", "get", workspace_id)
    if not response:
        return None
    return response.get("result", {}).get("workspace", {}).get("label")


def pane_excerpt(pane_id):
    if not pane_id:
        return None
    response = herdr_json("pane", "get", pane_id)
    if response:
        pane = response.get("result", {}).get("pane", {})
        title = pane.get("terminal_title_stripped") or pane.get("terminal_title")
        if title:
            return title

    try:
        result = subprocess.run(
            [
                HERDR_BIN,
                "pane",
                "read",
                pane_id,
                "--source",
                "recent-unwrapped",
                "--lines",
                "8",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    return lines[-1] if lines else None


def applescript_quote(value):
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def show_notification(title, subtitle, body):
    script = (
        f"display notification {applescript_quote(body)} "
        f"with title {applescript_quote(title)} "
        f"subtitle {applescript_quote(subtitle)}"
    )
    subprocess.run(["osascript", "-e", script])


def main():
    raw = os.environ.get("HERDR_PLUGIN_EVENT_JSON")
    if not raw:
        return

    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError:
        return

    data = envelope.get("data", {})
    status = data.get("agent_status")
    if status not in NOTIFY_STATES:
        return

    pane_id = data.get("pane_id")
    agent = data.get("display_agent") or data.get("agent") or "agent"
    subtitle = workspace_label(data.get("workspace_id")) or data.get("workspace_id") or ""
    body = (pane_excerpt(pane_id) or "(no recent output)")[:EXCERPT_MAX_CHARS]

    show_notification(f"{agent} {status}", subtitle, body)


if __name__ == "__main__":
    try:
        main()
    except Exception as err:  # notify hooks should never crash the server
        print(f"herdr-mac-notify: {err}", file=sys.stderr)
