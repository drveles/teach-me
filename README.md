# Teach Me

A collection of Agent Skills for durable, practical learning.

## Current foundation

Teach Me currently draws on ideas from *Make It Stick* by Peter C. Brown, Henry L. Roediger III, and Mark A. McDaniel:

- retrieval practice
- spaced practice
- interleaving
- desirable difficulties
- corrective feedback
- transfer to real problems

The goal is recall and application, not familiarity.

## Install and update

Install the collection:

```sh
npx skills add drveles/teach-me
```

Select all five skills for the complete learning loop. Choose your agents and installation scope in the CLI. Run the same command to update the collection. See the [CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md).

Use [`once-start-learning`](skills/once-start-learning/SKILL.md) to choose a folder for a new store. When upgrading an existing legacy store, follow the migration instructions below before creating a new one. Installation replaces skill files; it does not migrate learning data.

## Skills

### [`always-learning`](skills/always-learning/SKILL.md)

Uses relevant everyday work and dedicated practice to develop enrolled skills across chats. Each turn, `routes --check` reads the shared registry and checks that each subject's files exist. The skill skips incomplete subjects and reports missing data. If the study folder is missing or has no enrolled subjects, it suggests starting fresh or importing prior learning.

For English, it offers brief corrections during everyday tasks and optional dedicated practice. It revisits patterns through retrieval and new situations, records only demonstrated attempts, and respects pause, skip, and just-answer requests. See [English coaching](skills/always-learning/references/english.md).

Use `routes` for subject metadata, `select --subject <id>` for up to three eligible targets, and `read-target --subject <id> --target <id>` for a target definition. `read-subject --subject <id>` shows the subject's goal, definition of done, and teaching rules. `pause --subject <id>` and `resume --subject <id>` control individual subjects.

### [`once-start-learning`](skills/once-start-learning/SKILL.md)

Use this skill with `always-learning` installed to set up a subject with a purpose, scope, and observable definition of done. On first setup, choose a dedicated data directory, such as a folder inside an Obsidian vault.

All five skills use one folder. Setup and import save its absolute path in `~/.config/always-learning/location.json`. The folder or any parent can be a symlink. Each command follows the link again and stops if it breaks. If you keep other skills' data in the same directory, choose a dedicated subfolder for Teach Me.

The [shared helper](skills/always-learning/scripts/state.py) supports `locate`, `configure --path <directory>`, and `start-subject --id <id> --title <title> --goal <goal> --scope <scope> --done <outcome>`. To change the shared folder, explicitly select another one during setup or import. The helper uses `configure --path <directory> --switch` and leaves the previous data in place. Use `--config <file>` before each command only for a separate locator.

Use `migrate --from <legacy-root> --to <new-directory>` to copy a legacy store to a new location and save that location in an unused locator. Migration preserves the source store, review history, and due dates. Coaching, setup, and evidence use the same locator.

When a selected subject was migrated by an older helper, the current helper can index its verified legacy log and unresolved prerequisites from the archived plan. The compact state records that index after validation.

### [`always-save-progress`](skills/always-save-progress/SKILL.md)

Use this skill with `always-learning` installed as a sibling. The shared helper can define and read retrieval targets and record evidence in the configured store. `define-target` reuses an identical target ID and requires `--update` for changes. Definitions live in `progress.md`.

`record-evidence` records a concise result and source reference with a stable event ID per subject. An identical retry is safe. Event IDs with conflicting details are rejected. The helper keeps the compact state current and uses actual attempts to schedule reviews at 3, 7, and 30 days. An early success preserves the pending due date. Incorrect or assisted attempts restart the sequence. Mastery requires observed satisfaction of the target's acceptance criteria at a successful due 30-day review.

Optional subject-level `observed` events record the locally counted number of analyzed words once per source message. They leave target stages and review dates unchanged.

### [`once-show-my-recap`](skills/once-show-my-recap/SKILL.md)

Ask for a recap of one or more enrolled subjects, including paused subjects. The default is one calendar month, shortened if recorded history is newer. You can ask for the last 3 months, 6 months, 2 years, a longer range, or all time. Activity is grouped by day for ranges under two months, by Monday-start week from two months, and by month from one year. Subjects share a count scale.

The [recap skill](skills/once-show-my-recap/SKILL.md) uses Python 3.9+ and the standard library. Interactive chats show a circular pie and expandable **More details**. Image-only chats get the same pie as a still graphic. Terminals show stacked columns, a bordered square grid and a horizontal target path in sequence. Five Unicode textures represent grayscale fills. When exact proportions cannot fit, the grid is marked approximate and the legend gives exact counts. ASCII is reserved for terminals that cannot display Unicode or an explicit request. You can also ask for a table.

The light and dark versions share a grayscale palette across activity, the legend and the target path. Ask for more details to see all targets, the daily average, review dates and practice tips. The target path and reviews show current information even when the activity period is historical.

From the repository root, run `python3 skills/always-learning/scripts/state.py recap --subject <id>` and repeat `--subject` to include additional subjects. The read-only command returns JSON. Use `routes` to find subject IDs and put `--config <file>` before `recap` when using a separate locator.

Use `--last` with a duration such as `3m`, `6m`, or `2y`, `--from` (inclusive) and `--to` (exclusive) with timezone-aware ISO-8601 timestamps, or `--all-time` for the whole history. `--visual` adds activity buckets and the target path to the read-only JSON. Use `--timezone <IANA>` to set the timezone for relative periods and buckets. Analyzed word and source counts require complete assessed-source coverage for the period.

### [`once-import-my-current-state`](skills/once-import-my-current-state/SKILL.md)

Import prior learning from notes, chats, screenshots, exports, HTML or pasted text, including during enrollment. The importer reuses goals and targets, asks for missing outcomes and keeps source references. Demonstrated mistakes appear on the activity chart by attempt date and guide practice. Claims, saved cards and lesson completion stay ungraded. The importer counts each attempt once and leaves source files unchanged.

## Verify

```sh
python3 -m unittest discover -s tests -v
python3 skills/always-learning/scripts/state.py --help
npx skills add . --list
```

Behavior scenarios are in [`tests/scenarios`](tests/scenarios).

Run the learning behavior evals with an authenticated Codex CLI using `python3 tests/evaluate.py --model gpt-6.2-sol --output eval-results/english-1`. Each run requires a new output directory and copies the sibling skills into an isolated fixture with its own locator and synthetic subjects. The runner checks responses, persisted evidence, and subject isolation. Use `--case <id>` to select a case and `--timeout` to limit each solver or judge invocation. Reports, prompts, and traces stay in the ignored output directory.

The synthetic cases cover everyday coaching, retrieval, hinted answers, transfer, pause, just answer, fresh-chat continuity, and unrelated keyword overlap. The runner uses an isolated Codex profile with the existing login. [Behavior cases](tests/english_cases.json)

Run `python3 tests/evaluate_import.py --model gpt-6.2-sol --output eval-results/import-1` to check a dated mistake on the chart and review schedule, mixed-source imports, retries, a distinct later attempt and enrollment with a missing outcome.
