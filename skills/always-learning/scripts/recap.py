import re
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import evidence
import storage
from selection import ranked_candidates, selected_subjects
from storage import StorageError


def months_before(value, count):
    year, month = divmod(value.year * 12 + value.month - 1 - count, 12)
    if year < 1:
        raise OverflowError
    month += 1
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def relative_start(until, length, zone):
    if not re.fullmatch(r"[1-9][0-9]*[dwmy]", length):
        raise StorageError("--last must use a positive amount and d, w, m, or y")
    try:
        amount, unit = int(length[:-1]), length[-1]
        local_end = until.astimezone(zone)
        if unit in ("d", "w"):
            start = local_end - timedelta(days=amount if unit == "d" else amount * 7)
        else:
            start = months_before(local_end, amount if unit == "m" else amount * 12)
        return start.astimezone(timezone.utc)
    except (OverflowError, ValueError) as error:
        raise StorageError("recap period is outside the range of its timezone") from error


def period_bounds(start, end, now, all_time, last, zone):
    until = now if end is None else evidence.timestamp(end)
    if sum((start is not None, last is not None, all_time)) > 1:
        raise StorageError("--from, --last, and --all-time are mutually exclusive")
    if all_time:
        return None, until
    since = relative_start(until, last if last is not None else "1m", zone) if start is None else evidence.timestamp(start)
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


def subject_snapshot(root, subject):
    state = storage.load_subject(root, subject["id"], full=False)
    records, legacy = verified_history(root / subject["path"], state)
    return subject, state["targets"], records, legacy


def first_record(snapshots, until):
    times = (evidence.timestamp(record["at"] if "event_id" in record else record["reviewed_at"])
             for _, _, records, _ in snapshots for record in records)
    return min((time for time in times if time < until), default=None)


def bucket_start(day, unit):
    if unit == "week":
        return day - timedelta(days=day.weekday())
    if unit == "month":
        return day.replace(day=1)
    return day


def spans_months(since, local_end, count):
    if (local_end.year - 1) * 12 + local_end.month - 1 < count:
        return False
    return since <= months_before(local_end, count).astimezone(timezone.utc)


def chart_period(since, until, zone_name, zone, activity):
    if since is None:
        return {"unit": None, "timezone": zone_name, "calendar_days": 0, "bucket_starts": []}
    local_end = until.astimezone(zone)
    unit = "day"
    if spans_months(since, local_end, 12):
        unit = "month"
    elif spans_months(since, local_end, 2):
        unit = "week"
    dates = {since.astimezone(zone).date(), (until - timedelta(microseconds=1)).astimezone(zone).date()}
    for days in activity:
        dates.update(days)
    first, last = min(dates), max(dates)
    buckets = []
    cursor, final = bucket_start(first, unit), bucket_start(last, unit)
    while True:
        buckets.append(cursor.isoformat())
        if cursor == final:
            break
        if unit == "month":
            cursor = (cursor + timedelta(days=32)).replace(day=1)
        else:
            cursor += timedelta(days=1 if unit == "day" else 7)
    return {"unit": unit, "timezone": zone_name, "calendar_days": (last - first).days + 1,
            "bucket_starts": buckets}


def activity_by_day(events, zone):
    counts = defaultdict(Counter)
    for event in events:
        if event["result"] in evidence.ASSESSED:
            day = evidence.timestamp(event["at"]).astimezone(zone).date()
            counts[day][event["result"]] += 1
    return counts


def activity_buckets(days, chart):
    counts = {start: dict.fromkeys(evidence.ASSESSED, 0) for start in chart["bucket_starts"]}
    for day, day_counts in days.items():
        bucket = counts[bucket_start(day, chart["unit"]).isoformat()]
        for result, count in day_counts.items():
            bucket[result] += count
    return list(counts.values())


def target_path(subject, targets, events, now):
    mastered = {target["id"] for target in targets if target["stage"] == "Mastered"}
    assessed = [event for event in reversed(events) if event["result"] in evidence.ASSESSED]

    def recorded_at(event):
        return evidence.timestamp(event["at"])

    done = max((event for event in assessed if event["done"] and event["target_id"] in mastered),
               key=recorded_at, default=None)
    recent = max((event for event in assessed if event["target_id"] not in mastered),
                 key=recorded_at, default=None)
    recent_id = recent["target_id"] if recent else None
    suggestion = None
    if subject["enabled"]:
        choices = ((rank, candidate) for rank, candidate in ranked_candidates(subject, targets, (), now)
                   if candidate["target_id"] != recent_id)
        best = min(choices, default=None)
        if best:
            suggestion = best[1]["target_id"]
    return {"done": done["target_id"] if done else None, "recent_practice": recent_id, "suggested_next": suggestion}


def summarize_subject(snapshot, since, until):
    subject, targets, records, legacy = snapshot
    events = records[len(legacy):]
    period_events = [event for event in events if since is not None and since <= evidence.timestamp(event["at"]) < until]
    results = Counter(event["result"] for event in period_events)
    ratings = Counter(event["rating"] for event in legacy
                      if since is not None and since <= evidence.timestamp(event["reviewed_at"]) < until)
    summary = {
        "id": subject["id"], "title": subject["title"], "enabled": subject["enabled"],
        "period_results": {result: results[result] for result in evidence.RESULTS},
        "period_legacy_ratings": dict(sorted(ratings.items())),
        "word_coverage": word_coverage(period_events, ratings),
        "current_targets": current_targets(targets, events, legacy),
    }
    return summary, period_events


def recap(config, identifiers, *, start=None, end=None, all_time=False, last=None, visual=False, zone_name="UTC"):
    now = datetime.now(timezone.utc)
    try:
        zone = timezone.utc if zone_name == "UTC" else ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise StorageError(f"unknown timezone: {zone_name}") from error
    since, until = period_bounds(start, end, now, all_time, last, zone)
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        subjects = selected_subjects(storage.load_registry(root), identifiers)
        snapshots = [subject_snapshot(root, subject) for subject in subjects]
    if start is None and last is None:
        first = first_record(snapshots, until)
        if all_time or (first is not None and first > since):
            since = first
    summaries = [summarize_subject(snapshot, since, until) for snapshot in snapshots]
    report = {
        "period": {"from": evidence.time_text(since) if since is not None else None, "to": evidence.time_text(until)},
        "subjects": [summary for summary, _ in summaries],
    }
    if visual:
        try:
            activity = [activity_by_day(events, zone) for _, events in summaries]
            chart = chart_period(since, until, zone_name, zone, activity)
        except OverflowError as error:
            raise StorageError("recap period is outside the range of its timezone") from error
        report["chart"] = chart
        for (subject, targets, records, legacy), summary, days in zip(snapshots, report["subjects"], activity):
            summary["activity_buckets"] = activity_buckets(days, chart)
            summary["target_path"] = target_path(subject, targets, records[len(legacy):], now)
    return report
