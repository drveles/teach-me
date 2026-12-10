from collections import Counter
from datetime import datetime, timedelta, timezone

import evidence
import storage
from selection import selected_subjects
from storage import StorageError


def period_bounds(start, end):
    until = datetime.now(timezone.utc) if end is None else evidence.timestamp(end)
    try:
        since = until - timedelta(days=7) if start is None else evidence.timestamp(start)
    except OverflowError as error:
        raise StorageError("default recap period is outside the UTC range; provide --from") from error
    if since >= until:
        raise StorageError("--from must be earlier than --to")
    return since, until


def verified_history(path, state):
    from state import event_errors, event_transition_errors

    log = path / "log.jsonl"
    try:
        raw, records, recovered = evidence.read_history(path, state)
    except KeyError as error:
        raise StorageError(f"invalid pending evidence in {log}: missing {error}") from error
    if recovered and not raw.endswith(b"\n"):
        raise StorageError(f"unterminated pending evidence in {log}")
    legacy = [record for record in records if "event_id" not in record]
    if legacy != records[:len(legacy)]:
        raise StorageError(f"legacy reviews must precede evidence in {log}")
    identifiers = {target["id"] for target in state["targets"]}
    try:
        errors = event_errors(legacy, log, identifiers) or event_transition_errors(legacy, log)
    except OverflowError as error:
        raise StorageError(f"legacy review timestamp is outside the supported range in {log}") from error
    if errors:
        raise StorageError("\n".join(errors))
    if "log_cursor" not in state:
        legacy_stages = {record["item_id"]: "Understood" if record["rating"] in ("good", "easy") else "Unknown"
                         for record in legacy}
        for target in state["targets"]:
            identifier = target["id"]
            if target["stage"] != legacy_stages.get(identifier, "Unknown"):
                raise StorageError(f"legacy stage does not match the latest rating for {identifier} in {path}")
    return records, legacy


def word_coverage(events, legacy_ratings):
    coverage = {event["source"]: event["analyzed_words"] for event in events if event["result"] == "observed"}
    if not coverage:
        return {"status": "unavailable"}
    assessed_sources = {event["source"] for event in events if event["result"] in evidence.ASSESSED}
    if legacy_ratings or not assessed_sources.issubset(coverage):
        return {"status": "partial"}
    return {"status": "complete", "analyzed_words": sum(coverage.values()), "source_count": len(coverage)}


def current_targets(targets, events, legacy):
    supported = {event["target_id"] for event in events if event["result"] in ("understood", *evidence.PRACTICE)}
    legacy_ratings = {event["item_id"]: event["rating"] for event in legacy}
    summaries = []
    for target in targets:
        summary = {field: target[field] for field in ("id", "stage", "weakpoint", "next_review_at")}
        identifier = target["id"]
        if (target["stage"] == "Understood" and identifier not in supported
                and legacy_ratings.get(identifier) in ("good", "easy")):
            summary["stage_basis"] = "legacy_rating"
        summaries.append(summary)
    return summaries


def summarize_subject(root, subject, since, until):
    state = storage.load_subject(root, subject["id"], full=False)
    records, legacy = verified_history(root / subject["path"], state)
    events = records[len(legacy):]
    period_events = [event for event in events if since <= evidence.timestamp(event["at"]) < until]
    results = Counter(event["result"] for event in period_events)
    ratings = Counter(event["rating"] for event in legacy
                      if since <= evidence.timestamp(event["reviewed_at"]) < until)
    return {
        "id": subject["id"], "title": subject["title"], "enabled": subject["enabled"],
        "period_results": {result: results[result] for result in evidence.RESULTS},
        "period_legacy_ratings": dict(sorted(ratings.items())),
        "word_coverage": word_coverage(period_events, ratings),
        "current_targets": current_targets(state["targets"], events, legacy),
    }


def recap(config, identifiers, *, start=None, end=None):
    since, until = period_bounds(start, end)
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        subjects = list(selected_subjects(storage.load_registry(root), identifiers))
        summaries = [summarize_subject(root, subject, since, until) for subject in subjects]
    return {"period": {"from": evidence.time_text(since), "to": evidence.time_text(until)}, "subjects": summaries}
