---
name: once-show-my-recap
description: Use when the learner explicitly asks for a recap of recorded learning progress, recent practice, or upcoming reviews.
---

# Once Show My Recap

## Read the recap

Use the shared [state helper](../always-learning/scripts/state.py) with Python 3. Pass `--config <file>` before the command when the learner specifies an alternate locator. If the sibling skill is missing, install `always-learning` first.

Use `routes` to resolve subject IDs. Run `recap --visual --subject <id>` once with one flag per requested subject. Include paused subjects when named or when the learner requests all enrolled subjects. If several subjects are enrolled and the request is ambiguous, ask which to include. If the store is unconfigured, ask the learner to set it up with `once-start-learning`. Report integrity errors and stop. Keep the recap read-only.

Default to the last seven days. Use `--from` (inclusive) and `--to` (exclusive) with timezone-aware timestamps for an explicit range. Use `--all-time` for the whole history. Pass `--timezone` with the learner's IANA timezone when known. The default is UTC.

## Recap layout

Show the period and timezone once. If `period.from` is empty, state that there is no recorded evidence in the requested period. Stack one compact panel per subject and label paused subjects. Use one monochrome palette, consistent outcome fills, and a shared zero-based count scale. Show the panels together with no tabs.

1. **Recorded activity.** Stack assessed counts by `chart.bucket_starts` and `activity_buckets`, including zero buckets. The helper uses days through 14 days, Monday-start weeks through 90 days, and calendar months for longer periods. Show bucket starts in the report timezone. For a historical period, continue labeling the target path and reviews as current.
2. **Activity mix.** Use exact counts for incorrect, assisted, understood, independent, and applied in that order. Use the same fills as the history bars. Give an empty-state label when there is no assessed activity, with a short note if ungraded or legacy records exist.
3. **Target path.** Show Done → Current → Next. Use the latest recorded mastery for Done. Use the learner's stated focus for Current when available, or label `recent_practice` as Recent practice. Label `suggested_next` as Suggested next. Leave missing or duplicate steps empty. Reuse the Applied fill for Done. For Current, map recorded Applied, Practised, and Understood stages to the Applied, Independent, and Understood fills. Use the empty fill for unknown or legacy-only stages and for Next.
4. **More details.** Use a collapsed disclosure in the UI and give extra detail on request in the CLI. Include all targets with stages and recorded weak points, assessed records per calendar day when `chart.calendar_days` is positive, and up to two tips grounded in evidence. List ungraded counts, legacy ratings, and coverage status. Show analyzed words and sources only with complete coverage. Label legacy stages. Group active reviews as overdue, today, or upcoming in the report timezone. Name the subject in the shared agenda and keep paused dates with their subject. Keep the chart's exact counts in its legend.

## Render in the active surface

- **UI.** Use the host's chart surface, such as `visualize`, with a round pie. Follow the active app theme and inherit the system theme in Auto mode. Call the palettes **Dark recap** and **Light recap**.
- **CLI.** If the agent and terminal can show inline graphics, render an image in the reply and include its file link. Follow the terminal's active palette. Use a neutral transparent graphic when the palette is unknown. Call the palettes **CLI dark recap** and **CLI light recap**. Use an outer square made of equal, individually bordered square tiles for the activity mix.
- **Text.** Use one compact table when graphics are unavailable or the learner requests text. Keep exact values and dated reviews accessible. Give a shell command only when the learner asks for one.

### CLI tile sizing

For a nonempty mix, divide the assessed total by the greatest common divisor of the nonzero outcome counts. Find the smallest side whose square is divisible by that denominator. Fit an integer tile edge of at least eight pixels, including its border, in the available square. If the exact grid would make tiles smaller, use the largest readable grid and allocate whole tiles by largest remainder in result order. Label the displayed proportions as approximate and keep the exact counts beside the grid. Pack outcomes into adjacent blocks with solid fills and visible borders on every tile.
