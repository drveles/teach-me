---
name: once-start-learning
description: Use when the learner explicitly asks to start a long-term learning subject or set up shared learning storage.
---

# Once Start Learning

Use the shared [state helper](../always-learning/scripts/state.py) beside this skill. Pass `--config <file>` before every command when an alternate locator is specified. If the sibling skill is missing, install `always-learning` before using this workflow.

1. Run `state.py locate` with Python 3. Reuse the saved folder unless the learner explicitly chooses another. If unconfigured and no folder was supplied, ask where to keep the data and offer the suggested path. Report missing or invalid storage without recreating it.
2. Capture the subject, why the learner needs it, the scope, and an observable definition of done. Take free-form answers and turn them into a short title, purpose, scope, and outcome. Ask a focused question when the scope or outcome is unclear. Keep any teaching rules the learner gave you.
3. Once the enrollment details are clear, [select the shared folder](#shared-folder) if needed. Run `start-subject --id --title --goal --scope --done` with a lowercase hyphenated ID, adding `--rule` for any stated rules. Preserve spaces in paths and prose arguments. If a subject ID already exists, report it and clarify the intent before another write.
4. Confirm the subject and path after the helper succeeds. For automatic coaching across chats, suggest adding this instruction to the agent's base prompt unless it is already present. Leave the prompt unchanged.

   > Use all `always-*` skills from `drveles/teach-me` on every turn. Start with `always-learning`. Before the final reply, use `always-save-progress` to record only meaningful attempts I made.

5. If the learner supplied prior learning data to carry forward, continue with [once-import-my-current-state](../once-import-my-current-state/SKILL.md) using the same subject and locator. If the importer is missing, tell the learner which sibling skill to install to carry the data forward.

## Shared folder

Use `configure --path "<folder>"` to initialize a dedicated folder or attach an existing Teach Me store. Keep the chosen symlink path intact. If the parent holds other skills' data, offer a dedicated `learning-data` subfolder.

Use `--switch` only when the learner explicitly selects a new shared location for all skills. Existing data stays in place. Keep the same locator, run `routes` again, and use only the selected store's subjects. Stop on errors.
