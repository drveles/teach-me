import fcntl
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from textwrap import indent


SCHEMA_VERSION = 1
STAGES = ("Unknown", "Understood", "Practised", "Applied", "Mastered")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
REGISTRY_HEADER = f"# Learning registry\n\nSchema version: {SCHEMA_VERSION}\n"
REGISTRY_FIELDS = ("Title", "Purpose", "Scope", "Enabled", "Path")
SUBJECT_FILES = ("progress.md", "state.json", "log.jsonl")
PROGRESS_SECTIONS = ("Goal", "Definition of done", "Teaching rules", "Targets")
TARGET_HEADING = re.compile(r"(?m)^### Target: `([^`\r\n]+)`\r?$")
TARGET_SOURCES = re.compile(r"(?m)^- (Sources|Source references): ?([^\r\n]*)\r?$")
TARGET_FIELDS = {
    "id", "cue", "concepts", "dependencies", "stage", "weakpoint",
    "next_review_at", "interval_step", "reference", "last_event",
}
SHA256 = re.compile(r"[a-f0-9]{64}")


class StorageError(Exception):
    pass


def resolve_path(path):
    for part in (path, *path.parents):
        if part.exists():
            break
        if part.is_symlink():
            raise StorageError(f"broken or circular symlink: {part}")
    return path.resolve()


def locator_path(config=None):
    return resolve_path(Path(config or "~/.config/always-learning/location.json").expanduser().absolute())


def suggested_root():
    return Path(__file__).absolute().parents[2] / "learning-data"


def validate_id(value, field):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise StorageError(f"invalid {field}: {value!r}")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError) as error:
        raise StorageError(f"invalid JSON in {path}: {error}") from error


def validate_version(value, label):
    if (
        not isinstance(value, dict)
        or type(value.get("schema_version")) is not int
        or value["schema_version"] != SCHEMA_VERSION
    ):
        raise StorageError(f"invalid or unsupported schema version in {label}")


def write_text(path, value):
    write_bytes(path, value.encode("utf-8"))


def write_bytes(path, value):
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def json_checksum(value):
    fields = {key: member for key, member in value.items() if key != "checksum"}
    return sha256(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def write_subject_state(path, state):
    state["checksum"] = json_checksum(state)
    write_json(path / "state.json", state)


def log_cursor(contents, records):
    return {"bytes": len(contents), "sha256": sha256(contents).hexdigest(), "records": records}


@contextmanager
def directory_lock(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def clean_metadata(value, label):
    if not isinstance(value, str) or not any(character.isalnum() for character in value):
        raise StorageError(f"{label} must contain meaningful text")
    if any(ord(character) < 32 and character not in "\r\n\t" for character in value):
        raise StorageError(f"invalid control character in {label}")
    return " ".join(value.split())


def route(subject_id, title, purpose, scope, enabled=True):
    validate_id(subject_id, "subject id")
    return {
        "id": subject_id,
        "title": clean_metadata(title, "title"),
        "purpose": clean_metadata(purpose, "purpose"),
        "scope": clean_metadata(scope, "scope"),
        "enabled": enabled,
        "path": f"subjects/{subject_id}",
    }


def load_registry(root):
    path = root / "registry.md"
    if not path.is_file() or not (root / "subjects").is_dir():
        raise StorageError(f"configured learning store is missing registry.md or subjects: {root}")
    text = path.read_text(encoding="utf-8")
    if not text.startswith(REGISTRY_HEADER):
        raise StorageError(f"invalid registry header in {path}")
    subjects = []
    seen = set()
    blocks = text[len(REGISTRY_HEADER):].strip()
    for block in re.split(r"\n{2,}(?=## )", blocks) if blocks else []:
        heading, separator, body = block.partition("\n\n")
        match = re.fullmatch(r"## `([a-z0-9-]+)`", heading)
        lines = body.splitlines()
        if not match or not separator or len(lines) != len(REGISTRY_FIELDS):
            raise StorageError(f"invalid registry subject block in {path}: {heading!r}")
        values = []
        for field, line in zip(REGISTRY_FIELDS, lines):
            prefix = f"- {field}: "
            if not line.startswith(prefix):
                raise StorageError(f"missing registry field {field} in {path}")
            values.append(line[len(prefix):])
        title, purpose, scope, enabled, subject_path = values
        subject_id = match[1]
        if subject_id in seen:
            raise StorageError(f"duplicate subject id: {subject_id}")
        if enabled not in ("true", "false") or subject_path != f"subjects/{subject_id}":
            raise StorageError(f"invalid routing metadata for {subject_id} in {path}")
        seen.add(subject_id)
        subjects.append(route(subject_id, title, purpose, scope, enabled == "true"))
    return subjects


def write_registry(root, subjects):
    blocks = []
    for subject in subjects:
        enabled = "true" if subject["enabled"] else "false"
        values = [subject["title"], subject["purpose"], subject["scope"], enabled, subject["path"]]
        fields = "\n".join(f"- {label}: {value}" for label, value in zip(REGISTRY_FIELDS, values))
        blocks.append(f"## `{subject['id']}`\n\n{fields}")
    body = "\n\n".join(blocks)
    write_text(root / "registry.md", f"{REGISTRY_HEADER}\n{body}\n" if body else REGISTRY_HEADER)


def saved_root(path):
    if not path.exists():
        return None
    value = read_json(path)
    validate_version(value, f"locator {path}")
    root = value.get("root")
    if not isinstance(root, str) or not Path(root).is_absolute():
        raise StorageError(f"expected an absolute root in locator {path}")
    return Path(root)


def store_path(selected, config):
    root = resolve_path(selected)
    if root == config or root in config.parents or config in root.parents:
        raise StorageError("the locator must be outside the learning store")
    return root


def resolve_root(config=None, *, check_subjects=True):
    path = locator_path(config)
    root = saved_root(path)
    if root is None:
        return None
    if not root.is_dir():
        raise StorageError(f"configured learning store is missing or invalid: {root}")
    root = store_path(root, path)
    if check_subjects:
        validate_store(root)
    return root


def require_root(config=None, *, check_subjects=True):
    root = resolve_root(config, check_subjects=check_subjects)
    if root is None:
        raise StorageError("learning storage is unconfigured; run configure first")
    return root


def locate(config=None):
    root = resolve_root(config)
    if root is None:
        return {"configured": False, "suggested_root": str(suggested_root())}
    return {"configured": True, "root": str(root)}


def publish_store(root, config, subjects, *, attach=False, switch=False):
    config = locator_path(config)
    selected = Path(root).expanduser().absolute()
    root = store_path(selected, config)
    config.parent.mkdir(parents=True, exist_ok=True)
    with directory_lock(config.parent):
        existing = saved_root(config)
        same_store = existing == selected or (
            existing is not None and existing.is_dir() and existing.resolve() == root
        )
        if existing is not None and not (attach and (same_store or switch)):
            raise StorageError(f"learning storage is already configured at {existing}")
        created = False
        if attach and (same_store or (root / "registry.md").is_file()):
            validate_store(root, full=True)
            if same_store and not switch:
                return {"configured": True, "root": str(root)}
        else:
            if root.exists() and (not attach or not root.is_dir() or any(root.iterdir())):
                raise StorageError(f"destination exists and is not an empty directory: {root}")
            root.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".learning-data-", dir=root.parent) as temp:
                staged = Path(temp) / "store"
                (staged / "subjects").mkdir(parents=True)
                for subject, progress, state, log in subjects:
                    write_subject(staged / subject["path"], progress, state, log)
                    load_subject(staged, subject["id"])
                write_registry(staged, [subject for subject, *_ in subjects])
                staged.rename(root)
                created = True
        try:
            write_json(config, {"schema_version": SCHEMA_VERSION, "root": str(selected)})
        except OSError:
            if created:
                shutil.rmtree(root)
            raise
    return {"configured": True, "root": str(root)}


def subject_progress(title, goal, done, rules):
    rule_lines = "\n".join(f"- {indent(rule.strip(), '  ').lstrip()}" for rule in rules)
    return (
        f"# {title}\n\n"
        f"## Goal\n\n{goal}\n\n"
        f"## Definition of done\n\n{done}\n\n"
        f"## Teaching rules\n\n{rule_lines}\n\n"
        "## Targets\n"
    )


def source_references(field):
    label, contents = field.groups()
    if label == "Sources":
        return [contents] if contents.strip() else []
    try:
        references = json.loads(contents)
    except ValueError as error:
        raise StorageError("expected a JSON array in Source references") from error
    if not isinstance(references, list) or not all(isinstance(item, str) and item.strip() for item in references):
        raise StorageError("expected a JSON array of nonempty strings in Source references")
    return references


def source_references_line(references):
    return "- Source references: " + json.dumps(references, ensure_ascii=False)


def target_section(identifier, explanation, question, criteria, concepts, sources, dependencies):
    validate_id(identifier, "target id")
    explanation = indent(explanation.strip(), "  ").lstrip()
    question = indent(question.strip(), "  ").lstrip()
    answers = "\n".join(f"  - {indent(value.strip(), '    ').lstrip()}" for value in criteria)
    concepts_text = ", ".join(" ".join(concept.split()) for concept in concepts)
    return (
        f"### Target: `{identifier}`\n\n"
        f"- Explanation: {explanation}\n"
        f"- Question: {question}\n"
        f"- Acceptance criteria:\n{answers}\n"
        f"- Concepts: {concepts_text}\n"
        f"{source_references_line(sources)}\n"
        f"- Dependencies: {', '.join(dependencies)}\n"
    )


def target_reference(identifier):
    return f"progress.md#target-{identifier}"


def write_subject(path, progress, state, log):
    path.mkdir()
    (path / "progress.md").write_text(progress, encoding="utf-8")
    write_subject_state(path, state)
    (path / "log.jsonl").write_bytes(log)


def subject_directory(root, subject_id):
    validate_id(subject_id, "subject id")
    path = root / "subjects" / subject_id
    if path.resolve() != path:
        raise StorageError(f"subject directory must be inside the learning store: {path}")
    return path


def validate_store(root, *, full=False):
    validate_subject = load_subject if full else checked_subject_directory
    for subject in load_registry(root):
        validate_subject(root, subject["id"])


def validate_log(path):
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise StorageError(f"invalid log record at {path}:{number}") from error
            if not isinstance(record, dict):
                raise StorageError(f"invalid log record at {path}:{number}: expected an object")


def checked_subject_directory(root, subject_id):
    path = subject_directory(root, subject_id)
    for name in SUBJECT_FILES:
        if not (path / name).is_file() or (path / name).is_symlink():
            raise StorageError(f"missing or invalid subject file: {path / name}")
    return path


def load_subject(root, subject_id, *, full=True):
    path = checked_subject_directory(root, subject_id)
    state = read_json(path / "state.json")
    validate_version(state, path / "state.json")
    targets = state.get("targets")
    if not isinstance(targets, list):
        raise StorageError(f"expected a targets list in {path / 'state.json'}")
    if "log_cursor" in state:
        cursor = state["log_cursor"]
        if (
            not isinstance(cursor, dict)
            or any(type(cursor.get(field)) is not int or cursor[field] < 0 for field in ("bytes", "records"))
            or not isinstance(cursor.get("sha256"), str)
            or not SHA256.fullmatch(cursor["sha256"])
        ):
            raise StorageError(f"invalid log cursor in {path / 'state.json'}")
    if "checksum" in state or "log_cursor" in state:
        if state.get("checksum") != json_checksum(state):
            raise StorageError(f"invalid state checksum in {path / 'state.json'}")
    identifiers = set()
    for target in targets:
        validate_target(target, path)
        identifier = target["id"]
        if identifier in identifiers:
            raise StorageError(f"duplicate target {identifier} in {path}")
        identifiers.add(identifier)
    planned = state.get("planned_dependencies", {})
    if not isinstance(planned, dict):
        raise StorageError(f"invalid planned dependencies in {path}")
    for identifier, dependencies in planned.items():
        validate_id(identifier, "planned target id")
        if identifier in identifiers or not isinstance(dependencies, list):
            raise StorageError(f"invalid planned target {identifier} in {path}")
        for dependency in dependencies:
            validate_id(dependency, "planned target dependency")
    if full:
        validate_progress(path / "progress.md", identifiers)
        validate_log(path / "log.jsonl")
    return state


def validate_progress(path, identifiers):
    progress = path.read_bytes().decode("utf-8")
    sections, _ = progress_target_spans(progress, path)
    if sections.keys() != identifiers:
        raise StorageError(f"target references do not match progress sections in {path}")


def progress_target_spans(progress, path):
    sections = list(re.finditer(r"(?m)^## ([^\r\n]+)\r?$", progress))
    count = len(PROGRESS_SECTIONS)
    if tuple(section[1] for section in sections[:count]) != PROGRESS_SECTIONS:
        raise StorageError(f"invalid progress sections in {path}")
    target_start = sections[count - 1].end()
    target_end = sections[count].start() if len(sections) > count else len(progress)
    headings = list(TARGET_HEADING.finditer(progress, target_start, target_end))
    spans = {}
    for index, heading in enumerate(headings):
        identifier = heading[1]
        validate_id(identifier, "progress target id")
        if identifier in spans:
            raise StorageError(f"duplicate target {identifier} in {path}")
        end = headings[index + 1].start() if index + 1 < len(headings) else target_end
        spans[identifier] = (heading.start(), end)
    return spans, target_end


def validate_target(target, path):
    if not isinstance(target, dict) or TARGET_FIELDS - target.keys():
        raise StorageError(f"invalid target fields in {path}")
    identifier = target["id"]
    validate_id(identifier, "target id")
    if target["reference"] != target_reference(identifier) or target["stage"] not in STAGES:
        raise StorageError(f"invalid reference or stage for target {identifier} in {path}")
    if "last_practice_succeeded" in target and type(target["last_practice_succeeded"]) is not bool:
        raise StorageError(f"invalid latest practice outcome for target {identifier} in {path}")
    for field in ("concepts", "dependencies"):
        values = target[field]
        if not isinstance(values, list) or not all(isinstance(value, str) and value.strip() for value in values):
            raise StorageError(f"invalid {field} for target {identifier} in {path}")
    for dependency in target["dependencies"]:
        validate_id(dependency, "target dependency")
    for field in ("cue", "weakpoint"):
        value = target[field]
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise StorageError(f"invalid {field} for target {identifier} in {path}")
    for field, minimum in (("interval_step", 0), ("last_event", 1)):
        value = target[field]
        if value is not None and (type(value) is not int or value < minimum):
            raise StorageError(f"invalid {field} for target {identifier} in {path}")
    if target["interval_step"] is not None and target["interval_step"] > 2:
        raise StorageError(f"invalid interval_step for target {identifier} in {path}")
    due = target["next_review_at"]
    if due is not None:
        try:
            if not isinstance(due, str) or datetime.fromisoformat(due.replace("Z", "+00:00")).tzinfo is None:
                raise ValueError(due)
        except ValueError as error:
            raise StorageError(f"invalid next_review_at for target {identifier} in {path}") from error


def start_subject(config, subject_id, title, goal, scope, done, rules):
    subject = route(subject_id, title, goal, scope)
    done = clean_metadata(done, "definition of done")
    rules = [clean_metadata(rule, "teaching rule") for rule in rules]
    root = require_root(config)
    path = subject_directory(root, subject_id)
    with directory_lock(root):
        subjects = load_registry(root)
        if path.exists() or any(entry["id"] == subject_id for entry in subjects):
            raise StorageError(f"subject already exists: {subject_id}")
        for entry in subjects:
            load_subject(root, entry["id"], full=False)
        progress = subject_progress(subject["title"], subject["purpose"], done, rules)
        state = {"schema_version": SCHEMA_VERSION, "targets": [], "planned_dependencies": {},
                 "log_cursor": log_cursor(b"", 0)}
        with tempfile.TemporaryDirectory(prefix=f".{subject_id}-", dir=path.parent) as temp:
            staged = Path(temp) / "subject"
            write_subject(staged, progress, state, b"")
            staged.rename(path)
            try:
                write_registry(root, [*subjects, subject])
            except OSError:
                shutil.rmtree(path)
                raise
    return subject
