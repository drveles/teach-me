---
name: once-show-my-recap
description: Use when the learner explicitly asks for a recap of recorded learning progress, recent practice, or upcoming reviews.
---

# Once Show My Recap

Use the shared [state helper](../always-learning/scripts/state.py) with Python 3. Pass `--config <file>` before the command when the learner specifies an alternate locator. If the sibling skill is missing, install `always-learning` first.

Run `recap --subject <id>` with one flag per requested subject, including paused subjects when requested. Use `routes` to resolve IDs when needed. If multiple subjects are enrolled and the request is ambiguous, ask which to include. If the store is unconfigured, ask the learner to set it up with `once-start-learning`. Report any integrity error from the helper and stop.

The default period is the last seven days. Use `--from` and `--to` with timezone-aware ISO-8601 timestamps for an explicit period. The start is included and the end is excluded. If omitted, the end is now and the start is seven days before the end.

Report period counts by recorded result, including assisted and incorrect attempts. Keep ungraded reports and legacy ratings distinct from assessments. Show paused status, current target stages, weak points, and next review dates separately from the period. Label any stage based on a legacy rating. Use analyzed word and source counts only when the helper marks coverage complete. State when the period lacks evidence or coverage. Keep the recap read-only and limit conclusions to the recorded targets and results.
