---
name: once-show-my-recap
description: Use when the learner explicitly asks for a recap of recorded learning progress, recent practice, or upcoming reviews.
---

# Once Show My Recap

## Choose the reply format

Use the [bundled renderer](scripts/render.py). Choose by where the learner will read the reply. Honor explicit format requests first.

- **Terminal** (Codex CLI, OpenCode, Claude Code and other terminal agents) — use `cli`, the default. Paste the output verbatim in one fenced monospace block on the first reply. Preserve every row, shared tile border and space. Never create image files or HTML, call an app viewer, or emit graphics escape sequences for terminal output.
- **Graphical chat** — use `ui` for an interactive HTML viewer or `ui-image` for an image-only viewer. If delivery fails, show the native `cli` chart in the same reply.
- **Unknown client or batch output** — use `cli`. Uncertain image support, a pipe, a tool listing or a subprocess's `TERM=dumb` says nothing about Unicode in the reply. A current `codex-tui` client is a terminal even when tagged `vscode`.

**ASCII is the last resort.** The renderer retries with ASCII if Unicode output fails. Select `ascii` yourself only for an explicit request, a confirmed ASCII-only channel or a failed Unicode display. Use `text` only when the learner asks for a table or no charts.

## Read the recap

Resolve both Python 3 helpers from the installed skills, independent of the working directory. Find the shared [state helper](../always-learning/scripts/state.py) in the sibling `always-learning` skill. If missing, ask for that skill. Pass `--config <file>` before the state command when the learner specifies an alternate locator.

Use `routes` to resolve subject IDs. Run `recap --visual --subject <id>` once with one flag per requested subject. Include paused subjects when named or when the learner requests all enrolled subjects. If several subjects are enrolled and the request is ambiguous, ask which to include. If the store is unconfigured, ask the learner to set it up with `once-start-learning`. Report integrity errors and stop. Keep the recap read-only.

Omit range flags by default. The helper uses one rolling calendar month capped at the earliest available record. Pass explicit requests as `--last 3m`, `--last 6m`, `--last 2y` or any positive number of days, weeks, months or years with the corresponding suffix. Use `--from` (inclusive) and `--to` (exclusive) with timezone-aware timestamps for exact dates and `--all-time` for all history. Use the learner's IANA `--timezone` when known, otherwise UTC. Keep the same subjects and timezone on range changes.

## Render and deliver

Pipe the complete JSON from the successful state command directly into Python 3 running `scripts/render.py` with the optional format as its first argument. Both commands are internal. Give a shell command only if requested. Use the renderer output verbatim. Keep the computed date and count pairs, including zero buckets, even for sparse charts. The helper uses days under two months, Monday-start weeks from two months and calendar months from one year.

- In graphical chats only, use `--output` with a fresh file in the host's permitted display location. Embed the self-contained HTML fragment or round-pie SVG through the host's supported viewer. Match the app with `--theme light` or `--theme dark`. Auto follows system preference. Keep the supplied grayscale fills, shared scale and all subjects together without tabs.
- Terminal recaps have three consecutive sections. Recorded activity uses continuous stacked columns with date labels fitted to the period and width. Activity mix uses adjacent, individually bordered tiles and an exact legend. Target path connects three steps horizontally. Use the same five grayscale textures across all three. Let the terminal supply foreground and background. Set `--width` when the usable column count is known (minimum 12).
- Pass `--focus SUBJECT_ID TARGET_ID` for a stated current focus. Otherwise keep Recent practice and Suggested next distinct from confirmed plans. The target path and review dates are current even for historical activity.
- Use the collapsed **More details** in the UI. For terminal details add `--details` to the character chart with the same subjects and period. Respect the learner's language preference in accompanying text. Keep the main reply concise and avoid repeating the rendered information.
