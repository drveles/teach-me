---
name: always-learning
description: Use at the start of every user turn to check enabled learning goals and select relevant practice, including brief English coaching during everyday tasks.
---

# Always Learning

For `just answer`, answer directly. End skipped exercises without saving. Otherwise run this skill's `scripts/state.py routes --check` with Python 3 each turn. Use absolute helper and sibling paths. Resolve links from the document containing them. The shared locator defaults to `~/.config/always-learning/location.json`. Pass any explicit `--config` before every command.

If storage is unconfigured, the study folder is missing or uninitialized, or no subjects are enrolled, finish the main task and give one brief tip. Use `once-start-learning` to start fresh or `once-import-my-current-state` to bring in prior learning. Paused subjects still count as enrolled.

Report storage errors without creating or repairing data. Skip subjects with a `storage_error`. For enrollment, pause, or resume, read [subject management](references/subject-management.md).

Choose enabled subjects that fit the current request. Paths, identifiers, log tokens, and overdue dates alone are insufficient. The learner's own English can be relevant across tasks.

Read [the teaching loop](references/teaching-loop.md) to select relevant targets from fresh state. Read [English coaching](references/english.md) when English applies. Leave ambiguous matches alone.

Put the main answer first and English corrections at the bottom. Honor strict scope and length requests. Save meaningful observed attempts through the sibling `always-save-progress` skill before sending the final reply.
