# Changelog

## 0.2.0

- Notification body now merges the agent's full final reply back to the last
  real user message, instead of showing only its last fragment (fixes a
  reply split across tool calls, e.g. a TodoWrite update, surfacing the
  wrong part).
- `AskUserQuestion` is recognized and surfaces the actual question text,
  instead of being skipped past.
- Filter out Claude Code's git status banner and todo checklist glyphs from
  the screen-scrape fallback.
- Wait briefly and re-check status before notifying, to avoid firing on a
  transient state with a stale excerpt.
- Renamed from `herdr-mac-notify` to `herdr-cc-mac-notify` to match its
  actual Claude Code-only scope.

## 0.1.0

Initial release: native macOS notification on `blocked`/`done`, with
workspace label and a message excerpt.
