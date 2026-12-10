import json
import os
import re
from datetime import datetime, timedelta, timezone
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256

import storage
from storage import StorageError


PRACTICE = {"independent": "Practised", "applied": "Applied"}
FAILURE = ("incorrect", "assisted")
ASSESSED = ("understood", *FAILURE, *PRACTICE)
RESULTS = ("unknown", "reported", "observed", *ASSESSED)
INTERVALS = (3, 7, 30)
LEGACY_ARCHIVE = re.compile(r"(?ms)^## Legacy (MISSION|RESOURCES|PLAN)\.md\r?\n\r?\n(`{3,})markdown\r?\n(.*?)^\2\r?$")


def subject_path(root, identifier, *, writing=False):
    storage.validate_id(identifier, "subject id")
    for subject in storage.load_registry(root):
        if subject["id"] == identifier:
            if writing and not subject["enabled"]:
                raise StorageError(f"subject is paused: {identifier}")
            return storage.subject_directory(root, identifier)
    raise StorageError(f"unknown subject: {identifier}")


def target_for(state, identifier):
    for target in state["targets"]:
        if target["id"] == identifier:
            return target
    raise StorageError(f"unknown target: {identifier}")


def checked_text(value, label, *, multiline=False):
    storage.clean_metadata(value, label)
    if not multiline and len(value.splitlines()) != 1:
        raise StorageError(f"{label} must be on one line")
    return "\n".join(value.splitlines()).strip()


def unique_texts(values, label, *, multiline=False):
    result = [checked_text(value, label, multiline=multiline) for value in values]
    if len(set(result)) != len(result):
        raise StorageError(f"duplicate {label}")
    return result


def check_dependencies(targets, planned=None):
    graph = {**(planned or {}), **{target["id"]: target["dependencies"] for target in targets}}
    for identifier, dependencies in graph.items():
        if len(set(dependencies)) != len(dependencies):
            raise StorageError(f"duplicate dependency for {identifier}")
        for dependency in dependencies:
            if dependency not in graph:
                raise StorageError(f"unknown dependency {dependency} for {identifier}")
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as error:
        raise StorageError("target dependency cycle: " + " -> ".join(error.args[1])) from error


def planned_dependencies(path, state, *, progress=None):
    if "planned_dependencies" in state:
        return state["planned_dependencies"]
    known = {target["id"] for target in state["targets"]}
    unresolved = {target["id"]: set(target["dependencies"]) - known for target in state["targets"]}
    if progress is None:
        if not any(unresolved.values()):
            return {}
        progress = progress_for_state(path, state).decode("utf-8")
    archives = list(LEGACY_ARCHIVE.finditer(progress))
    if [match[1] for match in archives] != ["MISSION", "RESOURCES", "PLAN"]:
        return {}
    from state import StateError, parse_objectives

    try:
        plan = parse_objectives(archives[-1][3].replace("\r\n", "\n"), path / "progress.md")
    except StateError as error:
        raise StorageError(str(error)) from error
    if any(not missing.issubset(plan.get(identifier, {}).get("depends_on", []))
           for identifier, missing in unresolved.items()):
        return {}
    return {identifier: objective["depends_on"] for identifier, objective in plan.items() if identifier not in known}


def validate_snapshot(path, state, *, recover_tail=False):
    log = path / "log.jsonl"
    size = log.stat().st_size
    cursor = state.get("log_cursor")
    normalized = recovered = False
    if cursor is not None and size != cursor["bytes"]:
        if not recover_tail:
            raise StorageError(f"uncommitted evidence or unexpected log size in {log}")
        _, _, recovered = read_history(path, state)
    elif cursor is None and size:
        from state import event_errors, event_transition_errors

        raw, records, _ = read_history(path, state)
        errors = event_errors(records, log, {target["id"] for target in state["targets"]})
        errors.extend(event_transition_errors(records, log))
        if errors:
            raise StorageError("\n".join(errors))
        state["log_cursor"] = storage.log_cursor(raw, len(records))
        normalized = True
    planned = planned_dependencies(path, state)
    check_dependencies(state["targets"], planned)
    if planned and "planned_dependencies" not in state:
        state["planned_dependencies"] = planned
        normalized = True
    if normalized and not recovered:
        definition_spans(path, state, progress_for_state(path, state).decode("utf-8"))
        storage.write_subject_state(path, state)


def digest(contents):
    return sha256(contents).hexdigest()


def progress_for_state(path, state):
    progress = path / "progress.md"
    contents = progress.read_bytes()
    pending = state.get("progress_pending")
    if pending is None:
        return contents
    if not isinstance(pending, dict) or any(
        not isinstance(pending.get(key), str) or not storage.SHA256.fullmatch(pending[key])
        for key in ("before", "after")
    ):
        raise StorageError(f"invalid pending progress in {path}")
    current = digest(contents)
    if current == pending["after"]:
        return contents
    staged = path / ".progress.md.pending"
    if current != pending["before"] or not staged.is_file() or staged.is_symlink():
        raise StorageError(f"unexpected progress or missing pending progress in {path}")
    updated = staged.read_bytes()
    if digest(updated) != pending["after"]:
        raise StorageError(f"invalid pending progress contents in {path}")
    return updated


def finish_definition(path, state, contents):
    if "progress_pending" in state:
        progress = path / "progress.md"
        if progress.read_bytes() != contents:
            os.replace(path / ".progress.md.pending", progress)
        del state["progress_pending"]
        storage.write_subject_state(path, state)
        (path / ".progress.md.pending").unlink(missing_ok=True)


def definition_spans(path, state, contents):
    sections, end = storage.progress_target_spans(contents, path / "progress.md")
    if sections.keys() != {target["id"] for target in state["targets"]}:
        raise StorageError(f"target references do not match progress sections in {path}")
    return sections, end


def replace_definition(progress, begin, end, definition, existing):
    newline = "\r\n" if progress.partition("\n")[0].endswith("\r") else "\n"
    definition = definition.rstrip("\n").replace("\n", newline)
    if existing:
        old = progress[begin:end]
        suffix = old[len(old.rstrip("\r\n")):]
        return (progress[:begin] + definition + suffix + progress[end:]).encode("utf-8")
    prefix = progress[:begin]
    gap = newline * 2 if not prefix.endswith(newline) else newline
    gap = "" if prefix.endswith(newline * 2) else gap
    suffix = newline * 2 if progress[end:] else newline
    return (prefix + gap + definition + suffix + progress[end:]).encode("utf-8")


def define_target(config, subject, identifier, explanation, question, criteria, concepts,
                  sources=(), dependencies=None, cue=None, *, update=False):
    storage.validate_id(identifier, "target id")
    explanation = checked_text(explanation, "explanation", multiline=True)
    question = checked_text(question, "question", multiline=True)
    criteria = unique_texts(criteria, "criterion", multiline=True)
    concepts = unique_texts(concepts, "concept")
    sources = unique_texts(sources, "source reference")
    if dependencies is not None:
        dependencies = unique_texts(dependencies, "dependency")
        for dependency in dependencies:
            storage.validate_id(dependency, "target dependency")
    if not criteria or not concepts:
        raise StorageError("at least one criterion and concept are required")
    cue = checked_text(cue, "cue") if cue is not None else None
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        path = subject_path(root, subject, writing=True)
        state = storage.load_subject(root, subject, full=False)
        raw = progress_for_state(path, state)
        progress = raw.decode("utf-8")
        spans, end = definition_spans(path, state, progress)
        _, _, recovered = read_history(path, state)
        targets = {target["id"]: target for target in state["targets"]}
        planned = planned_dependencies(path, state, progress=progress).copy()
        if dependencies is None:
            dependencies = targets.get(identifier, {}).get("dependencies", planned.get(identifier, []))
        fields = {"cue": cue, "concepts": concepts, "dependencies": dependencies}
        definition = storage.target_section(identifier, explanation, question, criteria, concepts, sources, dependencies)
        existing = identifier in targets
        same_text = False
        if existing:
            target = targets[identifier]
            begin, end = spans[identifier]
            current = progress[begin:end].replace("\r\n", "\n").rstrip()
            source_field = storage.TARGET_SOURCES.search(current)
            if source_field and source_field[1] == "Sources" and source_field[2] == ", ".join(sources):
                current = (current[:source_field.start()] + storage.source_references_line(sources)
                           + current[source_field.end():])
            same_text = current == definition.rstrip()
            if same_text and all(target[key] == value for key, value in fields.items()):
                finish_definition(path, state, raw)
                if recovered:
                    storage.write_subject_state(path, state)
                return target
            if not update:
                raise StorageError(f"target {identifier} already exists; use --update to change its definition")
        else:
            if update:
                raise StorageError(f"unknown target for --update: {identifier}")
            target = {
                "id": identifier, "stage": "Unknown", "weakpoint": None,
                "next_review_at": None, "interval_step": None, "last_event": None,
                "reference": storage.target_reference(identifier),
            }
            begin = end
        new_target = {**target, **fields}
        targets[identifier] = new_target
        planned.pop(identifier, None)
        check_dependencies(targets.values(), planned)
        finish_definition(path, state, raw)
        state["targets"] = list(targets.values())
        state["planned_dependencies"] = planned
        if same_text:
            storage.write_subject_state(path, state)
        else:
            replacement = replace_definition(progress, begin, end, definition, existing)
            staged = path / ".progress.md.pending"
            storage.write_bytes(staged, replacement)
            state["progress_pending"] = {"before": digest(raw), "after": digest(replacement)}
            try:
                storage.write_subject_state(path, state)
            except OSError:
                staged.unlink(missing_ok=True)
                raise
            finish_definition(path, state, replacement)
        return new_target


def read_target(config, subject, identifier):
    storage.validate_id(identifier, "target id")
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        path = subject_path(root, subject)
        state = storage.load_subject(root, subject, full=False)
        validate_snapshot(path, state, recover_tail=True)
        target = target_for(state, identifier)
        progress = progress_for_state(path, state).decode("utf-8")
        spans, _ = definition_spans(path, state, progress)
        start, end = spans[identifier]
        return {"target": target, "definition": progress[start:end]}


def add_target_source(config, subject, identifier, source):
    storage.validate_id(identifier, "target id")
    source = checked_text(source, "source reference")
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        path = subject_path(root, subject, writing=True)
        state = storage.load_subject(root, subject, full=False)
        target_for(state, identifier)
        raw = progress_for_state(path, state)
        progress = raw.decode("utf-8")
        spans, _ = definition_spans(path, state, progress)
        start, end = spans[identifier]
        fields = list(storage.TARGET_SOURCES.finditer(progress, start, end))
        if len(fields) != 1:
            raise StorageError(f"expected one Sources field for target {identifier}")
        field = fields[0]
        existing = storage.source_references(field)
        finish_definition(path, state, raw)
        if source in existing:
            return {"target_id": identifier, "saved": False}
        updated = (progress[:field.start()] + storage.source_references_line([*existing, source])
                   + progress[field.end(2):])
        storage.write_text(path / "progress.md", updated)
    return {"target_id": identifier, "saved": True}


def set_subject_done(config, subject, done):
    done = storage.clean_metadata(done, "definition of done")
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        path = subject_path(root, subject, writing=True)
        state = storage.load_subject(root, subject, full=False)
        raw = progress_for_state(path, state)
        progress = raw.decode("utf-8")
        definition_spans(path, state, progress)
        body = re.search(r"(?ms)^## Definition of done(\r?\n)(.*?)^## Teaching rules\r?$", progress)
        current = body[2].strip()
        if current and current != done:
            raise StorageError(f"subject already has a definition of done: {subject}")
        finish_definition(path, state, raw)
        if current == done:
            return {"subject_id": subject, "saved": False}
        newline = body[1]
        updated = progress[:body.start(2)] + newline + done + newline * 2 + progress[body.end(2):]
        storage.write_text(path / "progress.md", updated)
    return {"subject_id": subject, "saved": True}


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as error:
        raise StorageError(f"invalid ISO-8601 timestamp: {value!r}") from error
    if parsed.tzinfo is None:
        raise StorageError(f"timestamp must include a timezone: {value}")
    try:
        return parsed.astimezone(timezone.utc)
    except OverflowError as error:
        raise StorageError(f"timestamp is outside the UTC range: {value}") from error


def time_text(value):
    return value.isoformat().replace("+00:00", "Z")


def review_time(at, days):
    try:
        return time_text(at + timedelta(days=days))
    except OverflowError as error:
        raise StorageError("attempt time is too late to calculate the next review") from error


def event_payload(identifier, target, result, evidence, source, weakpoint, done, analyzed_words):
    storage.validate_id(identifier, "event id")
    if result not in RESULTS:
        raise StorageError(f"invalid evidence result: {result}")
    if result == "observed":
        if target is not None or weakpoint is not None:
            raise StorageError("observed coverage requires no --target or --weakpoint")
        if type(analyzed_words) is not int or analyzed_words < 1:
            raise StorageError("observed coverage requires positive --analyzed-words")
    else:
        storage.validate_id(target, "target id")
        if analyzed_words is not None:
            raise StorageError("--analyzed-words requires a subject-level observed event")
    if type(done) is not bool or (done and result not in PRACTICE):
        raise StorageError("--done requires independent practice or application")
    if weakpoint is not None:
        weakpoint = checked_text(weakpoint, "weakpoint")
        if result not in ASSESSED:
            raise StorageError("--weakpoint requires an assessed attempt")
    return {
        "event_id": identifier, "target_id": target, "result": result,
        "evidence": checked_text(evidence, "evidence"), "source": checked_text(source, "source reference"),
        "weakpoint": weakpoint, "done": done, "analyzed_words": analyzed_words,
    }


def parse_log(raw, path, state):
    records = []
    event_ids = set()
    counts = set()
    identifiers = {target["id"] for target in state["targets"]}
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            record = json.loads(line.decode("utf-8"))
            if not isinstance(record, dict):
                raise StorageError("expected an event object")
            if "event_id" in record:
                event_id = record["event_id"]
                payload = event_payload(
                    event_id, record["target_id"], record["result"], record["evidence"], record["source"],
                    record["weakpoint"], record["done"], record["analyzed_words"],
                )
                previous = record["previous_state"]
                if record.keys() != payload.keys() | {"at", "previous_state", "subject_id", "checksum"}:
                    raise StorageError("invalid evidence fields")
                if record["subject_id"] != path.parent.name:
                    raise StorageError("event belongs to a different subject")
                if record["checksum"] != storage.json_checksum(record):
                    raise StorageError("invalid event checksum")
                if not isinstance(previous, str) or not storage.SHA256.fullmatch(previous):
                    raise StorageError("invalid previous state digest")
                if event_id in event_ids:
                    raise StorageError(f"duplicate event id: {event_id}")
                event_ids.add(event_id)
                if payload["result"] == "observed":
                    if payload["source"] in counts:
                        raise StorageError("source already counted")
                    counts.add(payload["source"])
                target_id, reviewed = payload["target_id"], record["at"]
            else:
                target_id, reviewed = record["item_id"], record["reviewed_at"]
                storage.validate_id(target_id, "legacy target id")
            if target_id is not None and (not isinstance(target_id, str) or target_id not in identifiers):
                raise StorageError(f"unknown target: {target_id}")
            timestamp(reviewed)
        except (KeyError, ValueError, StorageError) as error:
            raise StorageError(f"invalid log record at {path}:{number}: {error}") from error
        records.append(record)
    return records


def reduce_event(state, event, number, history):
    identifier = event["target_id"]
    if identifier is None:
        return
    target = target_for(state, identifier)
    result = event["result"]
    at = timestamp(event["at"])
    if result in ASSESSED:
        for old in reversed(history):
            if old.get("item_id") == identifier:
                previous = timestamp(old["reviewed_at"])
                break
            if old.get("target_id") == identifier and old["result"] in ASSESSED:
                previous = timestamp(old["at"])
                break
        else:
            previous = at
        if at < previous:
            raise StorageError(f"evidence is earlier than the previous assessed attempt for {identifier}")
        if result in FAILURE:
            target["last_practice_succeeded"] = False
            target["weakpoint"] = event["weakpoint"] or target["weakpoint"]
            target["next_review_at"] = review_time(at, INTERVALS[0])
            target["interval_step"] = 0
            if target["stage"] == "Mastered":
                application = any(
                    old.get("target_id") == identifier and old["result"] == "applied" for old in history
                )
                target["stage"] = "Applied" if application else "Practised"
        else:
            stage = PRACTICE.get(result, "Understood")
            target["stage"] = max((stage, target["stage"]), key=storage.STAGES.index)
            due = target["next_review_at"]
            step = target["interval_step"]
            if result in PRACTICE:
                target["last_practice_succeeded"] = True
                target["weakpoint"] = event["weakpoint"]
                if due is None or at >= timestamp(due):
                    if step == len(INTERVALS) - 1 and due is not None and event["done"]:
                        target["stage"] = "Mastered"
                    step = 0 if step is None else min(step + 1, len(INTERVALS) - 1)
                    target["interval_step"] = step
                    target["next_review_at"] = review_time(at, INTERVALS[step])
            elif event["weakpoint"] is not None:
                target["weakpoint"] = event["weakpoint"]
    target["last_event"] = number


def read_history(path, state):
    log = path / "log.jsonl"
    raw = log.read_bytes()
    cursor = state.get("log_cursor")
    size = cursor["bytes"] if cursor is not None else len(raw)
    prefix = raw[:size]
    count = len(prefix.splitlines())
    if cursor is not None and storage.log_cursor(prefix, count) != cursor:
        raise StorageError(f"committed log does not match state cursor: {log}")
    records = parse_log(raw, log, state)
    if cursor is None and any("event_id" in record for record in records):
        raise StorageError(f"missing cursor for evidence log: {log}")
    latest = {
        record.get("target_id", record.get("item_id")): number
        for number, record in enumerate(records[:count], 1)
    }
    for target in state["targets"]:
        if target["last_event"] != latest.get(target["id"]):
            raise StorageError(f"invalid event reference for {target['id']} in {log}")
    recovered = size != len(raw)
    if recovered:
        tail = records[-1] if len(records) == count + 1 else {}
        if tail.get("previous_state") != storage.json_checksum(state):
            raise StorageError(f"unexpected records after committed log cursor: {log}")
        reduce_event(state, tail, len(records), records[:-1])
        state["log_cursor"] = storage.log_cursor(raw, len(records))
    return raw, records, recovered


def record_evidence(config, subject, target, identifier, result, evidence, source,
                    *, weakpoint=None, at=None, done=False, analyzed_words=None):
    payload = event_payload(identifier, target, result, evidence, source, weakpoint, done, analyzed_words)
    at = timestamp(at) if at is not None else None
    root = storage.require_root(config, check_subjects=False)
    with storage.directory_lock(root):
        path = subject_path(root, subject, writing=True)
        state = storage.load_subject(root, subject, full=False)
        progress = progress_for_state(path, state)
        text = progress.decode("utf-8")
        check_dependencies(state["targets"], planned_dependencies(path, state, progress=text))
        definition_spans(path, state, text)
        if target is not None:
            target_for(state, target)
        raw, records, recovered = read_history(path, state)
        for old in records:
            if old.get("event_id") == identifier:
                if any(old[key] != value for key, value in payload.items()) or (
                    at is not None and timestamp(old["at"]) != at
                ):
                    raise StorageError(f"conflicting evidence for event id: {identifier}")
                finish_definition(path, state, progress)
                if recovered:
                    storage.write_subject_state(path, state)
                return {"event_id": identifier, "saved": False}
            if result == "observed" and old.get("result") == "observed" and old["source"] == payload["source"]:
                raise StorageError(f"source already counted: {payload['source']}")
        initialize = "log_cursor" not in state
        base_state = state.copy()
        base_state.pop("progress_pending", None)
        if initialize:
            base_state["log_cursor"] = storage.log_cursor(raw, len(records))
        event = {
            **payload, "subject_id": subject, "at": time_text(at or datetime.now(timezone.utc)),
            "previous_state": storage.json_checksum(base_state),
        }
        event["checksum"] = storage.json_checksum(event)
        updated_state = {**base_state, "targets": [dict(item) for item in state["targets"]]}
        reduce_event(updated_state, event, len(records) + 1, records)
        separator = b"\n" if raw and not raw.endswith((b"\n", b"\r")) else b""
        updated_log = raw + separator + (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
        updated_state["log_cursor"] = storage.log_cursor(updated_log, len(records) + 1)
        finish_definition(path, state, progress)
        if initialize or recovered:
            storage.write_subject_state(path, base_state)
        storage.write_bytes(path / "log.jsonl", updated_log)
        storage.write_subject_state(path, updated_state)
        return {"event_id": identifier, "saved": True}
