# herdr-cc-mac-notify

A [Herdr](https://herdr.dev) plugin that shows a richer native macOS
notification when a **Claude Code** pane becomes `blocked` or `done`: which
workspace, which pane, and the agent's actual last message.

Herdr's built-in `system` toast only shows `"<agent> finished: <workspace> ·
<n>"` — no indication of which pane, and no content. This plugin hooks the
same event Herdr uses internally and builds a fuller notification itself. It
is intentionally scoped to Claude Code rather than agent-agnostic, since the
good version of the excerpt (see below) relies on Claude Code's own session
log.

## Install

```bash
herdr plugin install y-hirakaw/herdr-cc-mac-notify
```

## How it works

Hooks the `pane.agent_status_changed` plugin event. On `blocked` or `done`
(other states are ignored as noise), it waits `DEBOUNCE_SECONDS` and
re-checks the pane's status — mirroring Herdr's own `ui.toast.delay_seconds`
— so a transient flicker mid-turn doesn't fire a notification with a stale,
half-written excerpt. Once the status is confirmed settled, it builds the
notification body from the first of these that works:

1. **Claude Code's own session log.** If Herdr's Claude Code integration has
   reported a native session reference for the pane (`agent_session` on
   `herdr pane get`), the plugin reads
   `~/.claude/projects/<cwd with / replaced by ->/<session-id>.jsonl` directly
   and takes the last assistant `text` block, or the last `AskUserQuestion`
   tool call's question text if that's what's actually blocking (a question
   is a `tool_use`, not a `text` block, but it's what should show up in the
   notification). This is exact — no screen parsing — but it is a Claude Code
   storage convention, not a documented Herdr or Claude Code API, and
   requires the integration installed (`herdr integration install claude`)
   with the pane's session already reported.
2. **Screen scraping** (`herdr pane read --source recent-unwrapped`), with
   Claude Code TUI chrome (box-drawing separators, the input prompt, the
   mode/effort status bar, tool-call and spinner lines) filtered out. Used
   when step 1 isn't available.
3. **The pane's terminal title** (`herdr pane get`) as a last resort.

The workspace label comes from `herdr workspace get`. Everything is then shown
with `osascript`.

Both the transcript path convention and the chrome filter are tuned against
Claude Code's current TUI and storage format, and will need updating if
either changes.

## Recommended companion config

Herdr's own `system` toast would duplicate this notification. Turn it off and
keep sound, which is a separate setting:

```toml
[ui.toast]
delivery = "off"

[ui.sound]
enabled = true
```

## Requirements

- macOS (uses `osascript`)
- Python 3 (preinstalled on macOS)
- Tested against Herdr 0.7.4
