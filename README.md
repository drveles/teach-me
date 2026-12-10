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

## Skills

### [`always-learning`](skills/always-learning/SKILL.md)

Uses semantically relevant everyday work for cross-session learning. It maintains explicit goals, trusted sources, dependency-aware objectives, retrieval items, and review history.

For English, it offers brief corrections during everyday tasks and optional dedicated practice. It revisits patterns through retrieval and new situations, records only demonstrated attempts, and respects pause, skip, and just-answer requests. See [English coaching](skills/always-learning/references/english.md).

```sh
npx skills add drveles/teach-me@always-learning
```

### [`once-start-learning`](skills/once-start-learning/SKILL.md)

Use this skill with `always-learning` installed to set up a subject with a purpose, scope, and observable definition of done. On first setup, choose a dedicated data directory, such as a folder inside an Obsidian vault.

The shared helper at [state.py](skills/always-learning/scripts/state.py) supports `locate`, `configure --path <directory>`, and `start-subject --id <id> --title <title> --goal <goal> --scope <scope> --done <outcome>`. The locator defaults to `~/.config/always-learning/location.json`. Use `--config <file>` before the command to select another locator. The store has a Markdown registry and per-subject progress, state, and evidence files.

Use `migrate --from <legacy-root> --to <new-directory>` to copy a legacy store to a new location and save that location in an unused locator. Migration preserves the source store, review history, and due dates. The existing `always-learning` coaching workflow still uses its legacy storage.

### [`always-save-progress`](skills/always-save-progress/SKILL.md)

Use this skill with `always-learning` installed as a sibling. The shared helper can define and read retrieval targets and record evidence in the configured store. `define-target` reuses an identical target ID and requires `--update` for changes. Definitions live in `progress.md`.

`record-evidence` records a concise result and source reference with a stable event ID per subject. An identical retry is safe. Event IDs with conflicting details are rejected. The helper keeps the compact state current and uses actual attempts to schedule reviews at 3, 7, and 30 days. An early success preserves the pending due date. Incorrect or assisted attempts restart the sequence. Mastery requires observed satisfaction of the target's acceptance criteria at a successful due 30-day review.

Optional subject-level `observed` events record the locally counted number of analyzed words once per source message. They leave target stages and review dates unchanged.

## Verify

```sh
python3 -m unittest discover -s tests -v
python3 skills/always-learning/scripts/state.py --help
npx skills add . --list
```

Behavior scenarios are in [`tests/scenarios`](tests/scenarios).

Run the six English behavior evals with an authenticated Codex CLI using `python3 tests/evaluate.py --model gpt-6-luna --output eval-results/english-1`. Each run requires a new output directory, uses disposable learner state, and checks both responses and persisted progress. The model is configurable; `--timeout` limits each solver or judge invocation in seconds. Reports and traces stay in the ignored output directory. No Yandex tools are required.

Cases are in [english_cases.json](tests/english_cases.json). These are small synthetic regression checks, not evidence of learner improvement or comprehensive language coverage. Passing requires all six cases. The runner uses an isolated Codex profile with the existing login, while the judge sees only the prompt, rubric, response, and state evidence.
