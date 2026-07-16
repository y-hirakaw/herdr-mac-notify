# herdr-cc-mac-notify

A [Herdr](https://herdr.dev) plugin: native macOS notifications for Claude
Code panes, with the workspace, and the agent's actual last message or
question — not just `"claude finished: workspace · 1"`.

![Notification example](assets/notification.png)

## Install

```bash
herdr plugin install y-hirakaw/herdr-cc-mac-notify
```

## Turn off Herdr's own toast

It would otherwise duplicate this one:

```toml
[ui.toast]
delivery = "off"
```

## How it gets the message

Reads Claude Code's own session log directly when available (exact text, no
screen parsing), falling back to reading the pane's screen.

## Requirements

- macOS, Python 3 (preinstalled)
- Tested against Herdr 0.7.4
