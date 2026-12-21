---
name: once-show-my-recap
description: Use when the learner explicitly asks for a recap of recorded learning progress, recent practice, or upcoming reviews.
---

# Once Show My Recap

## Choose the reply format

Use the [bundled renderer](scripts/render.py) for every recap. **Default to ASCII charts on the first reply** whenever the client or its inline graphics support is uncertain. Omit the format argument or use `ascii`. Paste the chart verbatim in one monospace block, preserving spaces. Do this immediately, without asking the learner to request graphs.

| Reply surface | Format | Delivery |
|---|---|---|
| Terminal with confirmed inline graphics | `cli-image` | Embed the square-tile graphic in the reply. |
| Codex CLI, other terminals without confirmed graphics, unknown client or batch output | `ascii` | Show the activity bars, square grid, exact counts and target path. |
| Graphical chat with interactive HTML support | `ui` | Display the fragment through the host's supported inline viewer. |
| Graphical chat with inline images only | `ui-image` | Embed the round-pie graphic. |
| Explicit request for Unicode charts | `cli` | Return the Unicode chart in one monospace block. |
| Explicit request for a table or no charts | `text` | Return the table directly. |

Honor explicit format requests first. Otherwise use the current reply surface. A shell, a tool listing, editor metadata or an old session cannot establish graphics support. A current `codex-tui` client is a terminal even when tagged `vscode`. Never emit app directives or HTML there. If inline delivery fails on any client, return the ASCII chart in the same reply. Reserve `text` for an explicit learner request.

## Read the recap

Resolve both Python 3 helpers from the installed skills, independent of the working directory. Find the shared [state helper](../always-learning/scripts/state.py) in the sibling `always-learning` skill. If missing, ask for that skill. Pass `--config <file>` before the state command when the learner specifies an alternate locator.

Use `routes` to resolve subject IDs. Run `recap --visual --subject <id>` once with one flag per requested subject. Include paused subjects when named or when the learner requests all enrolled subjects. If several subjects are enrolled and the request is ambiguous, ask which to include. If the store is unconfigured, ask the learner to set it up with `once-start-learning`. Report integrity errors and stop. Keep the recap read-only.

Omit range flags by default. The helper uses one rolling calendar month capped at the earliest available record. Pass explicit requests as `--last 3m`, `--last 6m`, `--last 2y` or any positive number of days, weeks, months or years with the corresponding suffix. Use `--from` (inclusive) and `--to` (exclusive) with timezone-aware timestamps for exact dates and `--all-time` for all history. Use the learner's IANA `--timezone` when known, otherwise UTC. Keep the same subjects and timezone on range changes.

## Render and deliver

Pipe the complete JSON from the successful state command directly into Python 3 running `scripts/render.py` with the optional format as its first argument. Both commands are internal. Give a shell command only if requested. Use the renderer output verbatim. Keep the computed date and count pairs, including zero buckets, even for sparse charts. The helper uses days under two months, Monday-start weeks from two months and calendar months from one year.

- For inline HTML or images, use `--output` with a fresh file in the host's permitted display location. The output is a self-contained HTML fragment or SVG. Use a supported local converter if the client requires a raster image. Follow the host's embedding rules and verify delivery support before responding.
- Follow the active app or terminal's light/dark setting with `--theme light` or `--theme dark`. Auto follows system preference. Keep the supplied black, white and gray fills throughout, including the path. Never redraw with host accent colors. Keep all subjects together with a shared scale and no tabs.
- For character charts use `--width` when the usable column count is known (minimum 12). Keep the exact legend when the square grid is approximate.
- Pass `--focus SUBJECT_ID TARGET_ID` for a stated current focus. Otherwise keep Recent practice and Suggested next distinct from confirmed plans. The target path and review dates are current even for historical activity.
- Use the collapsed **More details** in the UI. For terminal details add `--details` to the character chart with the same subjects and period. Respect the learner's language preference in accompanying text. Keep the main reply concise and avoid repeating the rendered information.
