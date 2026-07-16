# herdr-mac-notify

A [Herdr](https://herdr.dev) plugin that shows a richer native macOS
notification when an agent pane becomes `blocked` or `done`: which workspace,
which agent, and a one-line excerpt of what the pane is actually doing.

Herdr's built-in `system` toast only shows `"<agent> finished: <workspace> ·
<n>"` — no indication of which pane, and no content. This plugin hooks the
same event Herdr uses internally and builds a fuller notification itself.

## Install

```bash
herdr plugin install y-hirakaw/herdr-mac-notify
```

## How it works

Hooks the `pane.agent_status_changed` plugin event. On `blocked` or `done`
(other states are ignored as noise), it builds the notification body from the
first of these that works:

1. **Claude Code's own session log.** If Herdr's Claude Code integration has
   reported a native session reference for the pane (`agent_session` on
   `herdr pane get`), the plugin reads
   `~/.claude/projects/<cwd with / replaced by ->/<session-id>.jsonl` directly
   and takes the last assistant `text` block. This is exact — no screen
   parsing — but it is a Claude Code storage convention, not a documented
   Herdr or Claude Code API, and only applies when the agent is Claude Code
   with the integration installed (`herdr integration install claude`) and the
   pane's session has already reported.
2. **Screen scraping** (`herdr pane read --source recent-unwrapped`), with
   Claude Code TUI chrome (box-drawing separators, the input prompt, the
   mode/effort status bar, tool-call and spinner lines) filtered out. Used for
   any other agent, or when step 1 isn't available.
3. **The pane's terminal title** (`herdr pane get`) as a last resort.

The workspace label comes from `herdr workspace get`. Everything is then shown
with `osascript`.

Both the transcript path convention and the chrome filter are tuned against
Claude Code specifically and will need updating if that UI or storage format
changes, or if you want steps 1/2 to work well with other agents.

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
