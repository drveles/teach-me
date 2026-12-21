import re
from datetime import datetime, timezone

import evidence
import storage
from storage import StorageError


MAX_CANDIDATES = 3


def routes(config, *, check=False):
    root = storage.resolve_root(config, check_subjects=False)
    if root is None:
        return {"configured": False, "subjects": []}
    subjects = storage.load_registry(root)
    if check:
        for subject in subjects:
            try:
                storage.checked_subject_directory(root, subject["id"])
            except StorageError as error:
                subject["storage_error"] = str(error)
    return {"configured": True, "root": str(root), "subjects": subjects}


def selected_subjects(registry, identifiers):
    subjects = {subject["id"]: subject for subject in registry}
    for identifier in dict.fromkeys(identifiers):
        storage.validate_id(identifier, "subject id")
        if identifier not in subjects:
            raise StorageError(f"unknown subject: {identifier}")
        yield subjects[identifier]


def set_subjects_enabled(config, identifiers, enabled):
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        registry = storage.load_registry(root)
        selected = list(selected_subjects(registry, identifiers))
        for subject in selected:
            storage.load_subject(root, subject["id"], full=False)
        if any(subject["enabled"] != enabled for subject in selected):
            for subject in selected:
                subject["enabled"] = enabled
            storage.write_registry(root, registry)
    return {"subjects": [{"id": subject["id"], "enabled": enabled} for subject in selected]}


def words(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def matches(target, hints):
    values = (target["id"], target["cue"] or "", *target["concepts"])
    return not hints or any(f" {hint} " in f" {words(value)} " for hint in hints for value in values)


def selected_snapshots(root, identifiers):
    snapshots = []
    with storage.directory_lock(root):
        for subject in selected_subjects(storage.load_registry(root), identifiers):
            if not subject["enabled"]:
                continue
            compact = storage.load_subject(root, subject["id"], full=False)
            evidence.validate_snapshot(root / subject["path"], compact)
            snapshots.append((subject, compact))
    return snapshots


def ranked_candidates(subject, targets, hints, now, practice=False):
    ready = {target["id"] for target in targets
             if target["stage"] in storage.STAGES[2:] and target.get("last_practice_succeeded")
             and not target["weakpoint"]}
    for target in targets:
        if not ready.issuperset(target["dependencies"]) or not matches(target, hints):
            continue
        due = evidence.timestamp(target["next_review_at"]) if target["next_review_at"] else None
        due_now = due is not None and due <= now
        first_practice = due is None and target["stage"] in storage.STAGES[:2]
        if not practice and (target["stage"] == "Mastered" or not (due_now or first_practice)):
            continue
        weakpoint = target["weakpoint"]
        candidate = {
            "subject_id": subject["id"], "target_id": target["id"], "stage": target["stage"],
            "next_review_at": target["next_review_at"], "reference": f"{subject['path']}/{target['reference']}",
            "concepts": [concept[:80] for concept in target["concepts"][:3]],
            "weakpoint": weakpoint[:120] if weakpoint else None,
        }
        weak = weakpoint is not None or target.get("last_practice_succeeded") is False
        order = (not due_now, not weak, storage.STAGES.index(target["stage"]),
                 due or datetime.max.replace(tzinfo=timezone.utc), subject["id"], target["id"])
        yield order, candidate


def select(config, identifiers, concepts=(), *, limit=MAX_CANDIDATES, now=None, practice=False):
    if not 1 <= limit <= MAX_CANDIDATES:
        raise StorageError(f"limit must be between 1 and {MAX_CANDIDATES}")
    hints = [words(storage.clean_metadata(value, "concept hint")) for value in concepts]
    now = datetime.now(timezone.utc) if now is None else evidence.timestamp(now)
    root = storage.require_root(config, check_subjects=False)
    candidates = []
    for subject, compact in selected_snapshots(root, identifiers):
        candidates.extend(ranked_candidates(subject, compact["targets"], hints, now, practice))
    return {"candidates": [candidate for _, candidate in sorted(candidates)[:limit]]}


def read_subject(config, identifier):
    root = storage.require_root(config, check_subjects=False)
    evidence.subject_path(root, identifier)
    path = storage.checked_subject_directory(root, identifier) / "progress.md"
    lines, sections = [], []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.startswith("## "):
                sections.append(line[3:].rstrip("\r\n"))
                if sections[-1] == "Targets":
                    break
            lines.append(line)
    if tuple(sections) != storage.PROGRESS_SECTIONS:
        raise StorageError(f"invalid progress sections in {path}")
    return {"subject_id": identifier, "definition": "".join(lines).rstrip()}


def list_targets(config, identifier):
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        subject, = selected_subjects(storage.load_registry(root), [identifier])
        compact = storage.load_subject(root, identifier, full=False)
    fields = ("id", "stage", "cue", "concepts", "last_event")
    return {"subject_id": identifier, "targets": [
        {**{field: target[field] for field in fields},
         "reference": f"{subject['path']}/{target['reference']}"}
        for target in compact["targets"]
    ]}
