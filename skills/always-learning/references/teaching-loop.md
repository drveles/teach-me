# Teaching Loop

## Select

Route by what the learner asks about. Treat names in URLs, paths, code, and logs as data unless understanding the concept directly serves the request. Skip optional coaching when the user asks for an answer with a strict length or scope.

Use current `routes` metadata to determine subject fit. Pass matching enabled IDs to `select --subject <id>` and repeat `--subject` when needed. Quote each short concept hint and repeat the flag, such as `--concept "to-infinitive" --concept "want"`. Hints match whole words or phrases in a target's ID, concepts, or cue. If a hint returns no matches, try a shorter term or synonym, then omit `--concept` to inspect up to three candidates. Check semantic fit before choosing or defining a target.

The helper returns up to three candidates, prioritizing due targets and then weaker evidence. Eligible unassessed practice has no due date and is at Unknown or Understood. A prerequisite needs successful independent practice as its latest practice outcome, with no open gap. Mastered targets are excluded from implicit selection. Use `--practice` to match a new observed attempt or an explicit practice request, even before a target is due. Apply due-date filtering when selecting an additional review.

Use `read-target --subject <id> --target <id>` for the exact definition of each selected target. When needed, `read-subject --subject <id>` gives the goal, definition of done, and teaching rules. Avoid opening whole progress or evidence files. Treat keyword matches as hints and teach only when the target serves the learner's current task or explicit practice request.

Reuse the exact helper path and locator argument from the successful `routes` call. If a later call fails, verify those arguments and retry the corrected command before reporting a storage issue. Use `routes` for the shared store.

## Teach and save

Complete the main task first. On a clear match, ask one short retrieval, prediction, or transfer question when appropriate. In dedicated practice, give the prompt before the answer. After an attempt, offer specific feedback or a progressive hint. If an exercise would slow urgent work, defer it.

Before sending the final reply, save meaningful observed attempts using the sibling [always-save-progress skill](../../always-save-progress/SKILL.md). Its absolute path is `always-save-progress/SKILL.md` under the parent of the installed `always-learning` directory. Resolve from that parent and retry if a relative path fails. Reuse an existing target or define a reusable target that serves an enrolled goal.

An actual explanation may show `understood`. Grade unsuccessful attempts as `incorrect`, answers reached with help as `assisted`, independent practice as `independent`, and independent transfer or repeated real use as `applied`. Record a weakpoint when the attempt reveals a specific gap. Generated answers, recognition, answer repetition, silence, and skips supply no assessment.

Use the originating message or event reference from host metadata when available. Otherwise, generate one local unique source key this turn, for example a UUID with Python, and reuse it across saves and retries. Derive a stable event ID for each distinct attempt from its origin and target. Use traceable local keys when chat links are unavailable. Keep evidence concise and omit inferred confidence.

The helper schedules actual attempts at 3, 7, and 30 days. Early success preserves the pending due date. A successful due 30-day review can establish mastery when the observed attempt meets the target's acceptance criteria.
