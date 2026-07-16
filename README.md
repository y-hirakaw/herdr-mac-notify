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
(other states are ignored as noise), it calls back into `herdr` to fetch:

- the workspace label (`herdr workspace get`)
- the pane's terminal title, which Claude Code and similar agents keep updated
  with a short description of the current task (`herdr pane get`), falling
  back to the last non-blank line of recent output (`herdr pane read`) when no
  title is available

...then shows the notification with `osascript`.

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
