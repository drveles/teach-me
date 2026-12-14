# Subject Management

Use the sibling [once-start-learning skill](../../once-start-learning/SKILL.md) when the learner asks to enroll or choose the shared storage location. For prior learning, use [once-import-my-current-state](../../once-import-my-current-state/SKILL.md). A one-off explanation is insufficient for enrollment.

Run the absolute `always-learning/scripts/state.py` path with Python 3 and `routes` to discover subject IDs and enabled status. For a relevant subject's goal, definition of done, and teaching rules, use `read-subject --subject <id>`. This returns the header only.

Use `pause --subject <id>` or `resume --subject <id>` to change one subject. Repeat `--subject` when the learner explicitly asks to change several. For all enrolled subjects, pass every ID from `routes`. Confirm the change after the helper succeeds.

Pass the same explicit `--config` before each command in all sibling workflows. Report invalid configured storage without creating another store.
