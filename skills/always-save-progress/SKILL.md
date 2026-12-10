---
name: always-save-progress
description: Use to save an observed learning attempt or define a reusable target for an enabled subject in the shared learning store.
---

# Always Save Progress

Find the absolute directory containing this `SKILL.md`. The [state helper](../always-learning/scripts/state.py) is `always-learning/scripts/state.py` under its parent directory. Run it with Python 3 and quote the absolute script path. Pass `--config "<absolute locator>"` before the command when the session uses an alternate locator. If a relative path fails, resolve it from the installed skill directory and retry. Report unresolved storage errors.

## Define a target

Reuse the matching target ID for a recurring pattern. Inspect a candidate with `read-target --subject <id> --target <id>`. Define a missing target with `define-target --subject <id> --id <id>` and supply `--explanation`, `--question`, and one or more `--criterion` and `--concept` flags. Use `--update` for an intentional change to an existing definition. Omit dependency flags to keep existing or planned prerequisites. Repeat `--dependency` to replace them or use `--clear-dependencies` to remove them. Quote each prose argument.

## Save evidence

Use `record-evidence` with `--subject`, `--target`, `--event-id`, `--result`, `--evidence`, and `--source`. Use a stable event ID for each distinct attempt and reuse it on retries. Give a traceable source reference and summarize what the learner demonstrated. Add `--at` for a known timezone-bearing attempt time.

- `understood` is an observed accurate explanation. `independent` is successful practice without a revealing hint. `applied` is observed independent use in a new context or repeated real use.
- `incorrect` is a demonstrated error. `assisted` is an answer reached with help. For either result, include `--weakpoint` whenever the learner's initial attempt or the help they needed reveals a specific gap. Name that gap in a few words. Omit the flag when the gap is unclear.
- `reported` and `unknown` preserve ungraded observations. Treat imported claims as self-reports. A skipped prompt or absent response needs no event.

Supply `--done` only when observed evidence satisfies this target's acceptance criteria in `progress.md`. The helper manages the 3-, 7-, and 30-day intervals and requires a successful due 30-day review for mastery. Confirm a save only after the helper succeeds.

To record prose coverage, use a subject-level `observed` event with `--analyzed-words` and no target. Count the learner's analyzed own prose deterministically with a local tool. Use one stable source reference per originating message and save the count without copying the prose into evidence.
