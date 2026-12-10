---
name: once-start-learning
description: Use when the learner explicitly asks to start a long-term learning subject or set up shared learning storage.
---

# Once Start Learning

Use the shared [state helper](../always-learning/scripts/state.py) beside this skill. Pass `--config <file>` before every command when an alternate locator is specified. If the sibling skill is missing, install `always-learning` before using this workflow.

1. Run `state.py locate` with Python 3. If it reports a missing or invalid configured store, report the error and stop. If it is unconfigured, ask where to keep the data and offer the suggested path. Reuse an existing configured location.
2. Capture the subject, why the learner needs it, the scope, and an observable definition of done. Take free-form answers and turn them into a short title, purpose, scope, and outcome. Ask a focused question when the scope or outcome is unclear. Keep any teaching rules the learner gave you.
3. Use a lowercase hyphenated ID for each subject. After the learner selects a location and the enrollment details are clear, use `configure --path` if needed. Run `start-subject --id --title --goal --scope --done`, adding `--rule` for any stated rules. Preserve spaces in paths and prose arguments. If a subject ID already exists, report it and clarify the intent before another write.
4. Confirm the subject and path after the helper succeeds. Each subject starts with an empty evidence log. Treat learning claims or materials supplied during enrollment as context only and tell the learner that setup did not import them.
