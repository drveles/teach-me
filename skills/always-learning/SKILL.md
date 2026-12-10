---
name: always-learning
description: Use at the start of every user turn to check enabled learning goals and select relevant practice, including brief English coaching during everyday tasks.
---

# Always Learning

For `just answer`, answer directly. End skipped exercises without saving. Otherwise find the absolute directory containing this `SKILL.md` and run its `scripts/state.py routes` with Python 3 each turn. Use absolute helper and sibling paths. Resolve links from the document containing them. The locator defaults to `~/.config/always-learning/location.json`. Pass an alternate `--config` before every command.

Report storage errors without repairing them. If unconfigured, complete the main task and offer setup only when the learner wants learning. For enrollment, pause, or resume, read [subject management](references/subject-management.md).

Choose enabled subjects that fit the current request. Paths, identifiers, log tokens, and overdue dates alone are insufficient. The learner's own English can be relevant across tasks.

Read [the teaching loop](references/teaching-loop.md) to select relevant targets from fresh state. Read [English coaching](references/english.md) when English applies. Leave ambiguous matches alone.

Put the main answer first and English corrections at the bottom. Honor strict scope and length requests. Save meaningful observed attempts through the sibling `always-save-progress` skill before sending the final reply.
