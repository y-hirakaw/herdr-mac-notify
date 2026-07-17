#!/usr/bin/env python3
"""Herdr event hook: show a rich native macOS notification on agent state change.

Triggered by the `pane.agent_status_changed` plugin event. Only fires for
`blocked` and `done`, since `working`/`idle`/`unknown` transitions are noise
for a "something needs me" notification.
"""

import json
import os
import re
import subprocess
import sys
import time

NOTIFY_STATES = {"blocked", "done"}
HERDR_BIN = os.environ.get("HERDR_BIN_PATH", "herdr")
EXCERPT_MAX_CHARS = 200
EXCERPT_READ_LINES = 80
EXCERPT_TAIL_LINES = 8
CLAUDE_PROJECTS_DIR = os.path.expanduser("~/.claude/projects")
# Mirrors Herdr's own ui.toast.delay_seconds: a status can flicker (e.g. a
# brief blocked reading mid-turn) before settling. Waiting and re-checking
# avoids notifying on a transient state with a stale excerpt.
#
# Also gives Claude Code's own session log time to finish writing the entry
# for the state that just changed (e.g. an AskUserQuestion tool_use): the
# screen can flip to `blocked` slightly before that line is fully flushed to
# disk, and reading it mid-write would silently fall back to older content.
DEBOUNCE_SECONDS = 1.5

# Lines that are Claude Code TUI chrome rather than actual message content:
# box-drawing separators, the input prompt, the mode/effort status bar, and
# the trailing tip hint. Filtered out so the excerpt is the agent's last real
# reply instead of decoration around it.
SEPARATOR_LINE_RE = re.compile(r"^[\s─━═╌╍╾╼\-_=]*$")
# Claude Code's own auto-generated git status banner (e.g. "Committed abc123,
# pushed to main"), not the agent's own words.
GIT_STATUS_RE = re.compile(r"^(Committed|Reverted|Merged)\s+[0-9a-fA-F]{6,40}\b")
CHROME_PREFIXES = ("❯", "⏸", "⏵", "▶", "⎿", "⏺", "✽", "☐", "☒", "☑")
CHROME_SUBSTRINGS = (
    "esc to interrupt",
    "(click)",
    "shift+tab to cycle",
)


def is_chrome_line(line):
    stripped = line.strip()
    if not stripped:
        return True
    if SEPARATOR_LINE_RE.match(line):
        return True
    if stripped.startswith(CHROME_PREFIXES):
        return True
    if GIT_STATUS_RE.match(stripped):
        return True
    if "/effort" in stripped and "·" in stripped:
        return True
    if any(marker in stripped for marker in CHROME_SUBSTRINGS):
        return True
    return False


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


def last_message_excerpt(pane_id):
    """Best-effort excerpt of the agent's actual last reply, not UI chrome."""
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
                str(EXCERPT_READ_LINES),
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    content_lines = [
        line.strip()
        for line in result.stdout.splitlines()
        if not is_chrome_line(line)
    ]
    if not content_lines:
        return None
    return " ".join(content_lines[-EXCERPT_TAIL_LINES:])


def pane_title(pane):
    return pane.get("terminal_title_stripped") or pane.get("terminal_title")


def claude_transcript_path(cwd, session_id):
    """Claude Code's own convention: ~/.claude/projects/<cwd with / replaced
    by ->/<session-id>.jsonl.

    Undocumented and Claude-Code-internal, not a Herdr API. Best-effort only;
    callers must fall back gracefully if the file is missing or unreadable.
    """
    if not cwd or not session_id:
        return None
    slug = cwd.replace("/", "-")
    path = os.path.join(CLAUDE_PROJECTS_DIR, slug, f"{session_id}.jsonl")
    return path if os.path.isfile(path) else None


def ask_user_question_text(block):
    """AskUserQuestion is a tool_use, not a text block, but the question is
    exactly what a `blocked` notification should show — Claude is waiting on
    an answer, same as if it had just said it."""
    if block.get("name") != "AskUserQuestion":
        return None
    questions = block.get("input", {}).get("questions")
    if not isinstance(questions, list) or not questions:
        return None
    parts = [q.get("question", "").strip() for q in questions if isinstance(q, dict)]
    parts = [part for part in parts if part]
    return " / ".join(parts) or None


def read_transcript_lines(path):
    """Read transcript lines, retrying once if the last line looks like it
    was caught mid-write (incomplete JSON)."""
    for attempt in range(2):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError:
            return None
        last_nonblank = next((l for l in reversed(lines) if l.strip()), None)
        if last_nonblank is None:
            return lines
        try:
            json.loads(last_nonblank.strip())
            return lines
        except json.JSONDecodeError:
            if attempt == 0:
                time.sleep(0.5)
    return lines


def is_genuine_user_message(entry):
    """True for real human input, false for a tool_result round-trip (which
    doesn't mark the end of the agent's current reply)."""
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return any(
            isinstance(block, dict) and block.get("type") != "tool_result"
            for block in content
        )
    return False


def last_assistant_text_from_transcript(path):
    """The agent's full final reply, not just its last fragment.

    A single reply can span multiple consecutive assistant entries (tool
    calls in between, or Claude Code splitting a long response), so this
    merges every text block back to the last genuine user message rather
    than reading only the most recent assistant entry — otherwise the
    excerpt is whatever came last (e.g. after a TodoWrite update), not the
    reply's actual beginning.
    """
    lines = read_transcript_lines(path)
    if lines is None:
        return None

    collected_texts = []
    checked_most_recent = False

    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        entry_type = entry.get("type")
        if entry_type == "user":
            if is_genuine_user_message(entry):
                break
            continue
        if entry_type != "assistant":
            continue

        content = entry.get("message", {}).get("content")
        if not isinstance(content, list):
            continue

        entry_texts = [
            block.get("text", "").strip()
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and block.get("text", "").strip()
        ]

        if not checked_most_recent:
            checked_most_recent = True
            if not entry_texts:
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        question = ask_user_question_text(block)
                        if question:
                            # The last thing the agent did is ask and wait;
                            # that's the whole excerpt, not earlier text.
                            return question

        if entry_texts:
            collected_texts = entry_texts + collected_texts

    return " ".join(collected_texts) if collected_texts else None


def transcript_excerpt(pane):
    """Exact last spoken text, straight from Claude Code's own session log.

    Only available once Herdr's Claude Code integration has reported a native
    session reference for this pane (`agent_session`). Falls through to
    screen-based extraction otherwise.
    """
    session = pane.get("agent_session")
    if not session or session.get("agent") != "claude" or session.get("kind") != "id":
        return None
    cwd = pane.get("foreground_cwd") or pane.get("cwd")
    path = claude_transcript_path(cwd, session.get("value"))
    if not path:
        return None
    return last_assistant_text_from_transcript(path)


def pane_excerpt(pane_id, pane):
    return (
        transcript_excerpt(pane)
        or last_message_excerpt(pane_id)
        or pane_title(pane)
    )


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
    if not pane_id:
        return

    time.sleep(DEBOUNCE_SECONDS)

    response = herdr_json("pane", "get", pane_id)
    pane = response.get("result", {}).get("pane", {}) if response else {}
    if pane.get("agent_status") != status:
        return  # transient; whatever it settles on will fire its own event

    agent = data.get("display_agent") or data.get("agent") or "agent"
    subtitle = workspace_label(data.get("workspace_id")) or data.get("workspace_id") or ""
    body = (pane_excerpt(pane_id, pane) or "(no recent output)")[:EXCERPT_MAX_CHARS]

    show_notification(f"{agent} {status}", subtitle, body)


if __name__ == "__main__":
    try:
        main()
    except Exception as err:  # notify hooks should never crash the server
        print(f"herdr-mac-notify: {err}", file=sys.stderr)
