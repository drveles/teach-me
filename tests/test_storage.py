import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "always-learning" / "scripts" / "state.py"
sys.path.insert(0, str(SCRIPT.parent))


class SharedStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.config = self.workspace / "config" / "location.json"
        self.root = self.workspace / "Obsidian Vault" / "Learning Data"

    def run_cli(self, *args, cwd=None, check=True):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--config", str(self.config), *args],
            cwd=cwd or self.workspace,
            capture_output=True,
            text=True,
        )
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stderr

    def configure(self):
        return self.run_cli("configure", "--path", str(self.root))

    def enroll(self, identifier="go", done="Build a command-line tool in Go.", check=True):
        return self.run_cli(
            "start-subject", "--id", identifier, "--title", identifier.title(),
            "--goal", "Apply the subject at work.", "--scope", "Practical fundamentals.",
            "--done", done, "--rule", "Ask one question at a time.", check=check,
        )

    def snapshot(self, directory):
        return {
            path.relative_to(directory): path.read_bytes()
            for path in directory.rglob("*")
            if path.is_file()
        }

    def legacy_store(self):
        legacy = self.workspace / "legacy"
        subject = legacy / "subjects" / "go"
        subject.mkdir(parents=True)
        (legacy / "registry.json").write_text(json.dumps({
            "schema_version": 1, "enabled": True,
            "subjects": [{
                "id": "go", "title": "Go", "mission": "Use Go at work.",
                "enabled": True, "ready": True, "cues": ["goroutine"],
            }],
        }))
        (subject / "MISSION.md").write_text(
            "# Go\n\n## Outcome\n\nUse Go at work.\n\n"
            "## Success Criteria\n\nShip a service.\n\n"
            "## Constraints\n\nUse Go docs.\n\n## Out of Scope\n\nCgo.\n"
        )
        (subject / "RESOURCES.md").write_text(
            "# Resources\n\n## Sources\n\n### `go-docs`\n\n"
            "- Link: https://go.dev/doc/\n- Purpose: Language reference.\n"
            "- Verified: 2026-10-01\n\n## Gaps\n\nA deeper source on channels.\n"
        )
        (subject / "PLAN.md").write_text(
            "# Plan\n\n## Objectives\n\n### `goroutines`\n\n"
            "- Outcome: Explain goroutine lifecycle.\n- Concepts: goroutines\n"
            "- Depends on: none\n\n### `channels`\n\n"
            "- Outcome: Close channels safely.\n- Concepts: channels\n"
            "- Depends on: goroutines\n"
        )
        event = {
            "item_id": "goroutines", "reviewed_at": "2026-10-01T10:00:00Z",
            "rating": "good", "confidence": 4,
            "evidence": "Explained goroutine lifecycle independently.",
            "next_stage": 0, "next_due_at": "2026-10-02T10:00:00Z",
        }
        items = [{
            "id": identifier, "objective": identifier.title(),
            "prompt": f"How do {identifier} work?",
            "answer_criteria": ["Explains the lifecycle."],
            "concepts": [identifier], "source_ids": ["go-docs"],
            "stage": 0 if identifier == "goroutines" else -1,
            "due_at": "2026-10-02T10:00:00Z",
            "last_reviewed_at": event["reviewed_at"] if identifier == "goroutines" else None,
            "last_rating": "good" if identifier == "goroutines" else None,
        } for identifier in ("goroutines", "channels")]
        (subject / "mastery.json").write_text(json.dumps({"schema_version": 1, "items": items}))
        (subject / "events.jsonl").write_text(json.dumps(event) + "\n")
        return legacy

    def attach_migration_fixture(self, revision):
        fixtures = json.loads((ROOT / "tests/fixtures/migrated_stores.json").read_text())
        for name, contents in fixtures[revision].items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents.encode("utf-8"))
        self.configure()
        return self.root / "subjects/go"

    def define(self, identifier="channels", *extra, question="Who closes the channel?", check=True):
        return self.run_cli(
            "define-target", "--subject", "go", "--id", identifier,
            "--explanation", "The sender closes the channel.", "--question", question,
            "--criterion", "Identify which side owns closure.", "--concept", "channel ownership",
            *extra, check=check,
        )

    def record(self, identifier, result, at=None, *extra, check=True):
        return self.run_cli(
            "record-evidence", "--subject", "go", "--target", "channels",
            "--event-id", identifier, "--result", result, "--evidence", "Identified the sender.",
            "--source", "chat:channel-review", *(["--at", at] if at else []), *extra,
            check=check,
        )

    def target(self):
        return self.run_cli("read-target", "--subject", "go", "--target", "channels")

    def setup_target(self):
        self.configure()
        self.enroll()
        self.define()
        return self.root / "subjects" / "go"

    def test_selected_writes_ignore_a_missing_unrelated_log_and_validate_selected_state(self):
        self.configure()
        self.enroll("go")
        self.enroll("english", "Make requests in English.")
        first = ("define-target", "--subject", "english", "--id", "requests",
                 "--explanation", "Could you introduces a request.", "--question", "Ask for help.",
                 "--criterion", "Use could you.", "--concept", "requests")
        self.run_cli(*first)
        define = ("define-target", "--subject", "english", "--id", "clarify",
                  "--explanation", "Use could you repeat that for clarification.",
                  "--question", "Ask for the address again.", "--criterion", "Ask for repetition.",
                  "--concept", "clarifying")
        record = ("record-evidence", "--subject", "english", "--target", "requests",
                  "--event-id", "request-attempt", "--result", "independent",
                  "--evidence", "Asked for help independently.", "--source", "practice chat")
        go = self.root / "subjects/go"
        (go / "log.jsonl").unlink()
        unrelated = self.snapshot(go)
        for operation, field, expected in ((define, "id", "clarify"), (record, "saved", True)):
            with self.subTest(operation=operation[0]):
                self.assertEqual(self.run_cli(*operation)[field], expected)
                self.assertEqual(self.snapshot(go), unrelated)
        self.assertIn("log.jsonl", self.run_cli("locate", check=False))
        self.assertIn("log.jsonl", self.enroll("spanish", check=False))
        english = self.root / "subjects/english"
        state = english / "state.json"
        compact = json.loads(state.read_text())
        compact["checksum"] = "0" * 64
        state.write_text(json.dumps(compact))
        before = self.snapshot(self.root)
        for operation in (define, record):
            with self.subTest(corrupt=operation[0]):
                self.assertIn("state checksum", self.run_cli(*operation, check=False))
                self.assertEqual(self.snapshot(self.root), before)

    def interrupt_evidence(self, result="independent"):
        import storage
        import state

        args = state.build_parser().parse_args([
            "--config", str(self.config), "record-evidence", "--subject", "go",
            "--target", "channels", "--event-id", "retry", "--result", result,
            "--evidence", "Identified the sender.", "--source", "chat:channel-review",
            "--at", "2026-01-01T10:00:00Z",
        ])
        with patch.object(storage, "write_json", side_effect=OSError("interrupted state write")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                args.handler(args)

    def test_select_does_not_return_stale_reviews_after_interrupted_save(self):
        self.setup_target()
        self.interrupt_evidence("incorrect")
        original = self.snapshot(self.root)
        self.assertIn("uncommitted evidence", self.run_cli(
            "select", "--subject", "go", "--now", "2026-01-02T10:00:00Z", check=False,
        ))
        self.assertEqual(self.snapshot(self.root), original)
        self.assertEqual(self.target()["target"]["next_review_at"], "2026-01-04T10:00:00Z")
        self.record("retry", "incorrect", "2026-01-01T10:00:00Z")
        self.assertEqual(self.run_cli("select", "--subject", "go", "--now", "2026-01-02T10:00:00Z"),
                         {"candidates": []})

    def test_defining_and_explicitly_updating_a_target_preserves_progress(self):
        subject = self.setup_target()
        first = self.target()
        self.assertIn("Who closes the channel?", first["definition"])
        self.assertEqual(first["target"]["stage"], "Unknown")
        self.assertIsNone(first["target"]["next_review_at"])
        self.assertNotIn("The sender closes", (subject / "state.json").read_text())
        self.record("first-attempt", "independent")
        original = self.snapshot(self.root)
        self.define()
        self.assertEqual(self.snapshot(self.root), original)
        self.assertIn("--update", self.define(question="When does the sender close it?", check=False))
        self.assertEqual(self.snapshot(self.root), original)
        self.define("channels", "--update", question="When does the sender close it?")
        updated = self.target()
        self.assertIn("When does the sender close it?", updated["definition"])
        self.assertIn("Ask one question at a time.", (subject / "progress.md").read_text())
        self.assertEqual(updated["target"]["stage"], "Practised")
        self.assertEqual((subject / "log.jsonl").read_bytes(), original[Path("subjects/go/log.jsonl")])

    def test_invalid_definition_and_dependencies_leave_store_unchanged(self):
        self.setup_target()
        self.define("closures", "--dependency", "channels")
        original = self.snapshot(self.root)
        for error, identifier, extra, question in (
            ("invalid target id", "../channels", [], "Question?"),
            ("unknown dependency", "sends", ["--dependency", "unknown"], "Question?"),
            ("dependency cycle", "channels", ["--update", "--dependency", "closures"], "Question?"),
            ("question", "sends", [], "  ?"),
            ("duplicate concept", "sends", ["--concept", "channel ownership"], "Question?"),
        ):
            with self.subTest(error=error):
                self.assertIn(error, self.define(identifier, *extra, question=question, check=False))
                self.assertEqual(self.snapshot(self.root), original)

    def test_interrupted_definition_state_write_leaves_store_unchanged(self):
        import storage
        import state

        self.setup_target()
        original = self.snapshot(self.root)
        args = state.build_parser().parse_args([
            "--config", str(self.config), "define-target", "--subject", "go", "--id", "closures",
            "--explanation", "Senders close channels.", "--question", "Who closes?",
            "--criterion", "Identify the sender.", "--concept", "ownership",
        ])
        with patch.object(storage, "write_json", side_effect=OSError("interrupted definition state write")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                args.handler(args)
        self.assertEqual(self.snapshot(self.root), original)
        self.define("closures")

    def test_crlf_progress_can_be_read_and_updated_without_rewriting_other_sections(self):
        subject = self.setup_target()
        self.define("closures")
        file = subject / "progress.md"
        original = file.read_bytes().replace(b"\n", b"\r\n")
        file.write_bytes(original)
        self.assertIn("Who closes the channel?", self.target()["definition"])
        self.define("channels", "--update", question="When is it safe to close?")
        changed = file.read_bytes()
        self.assertEqual(changed.split(b"### Target: `channels`")[0], original.split(b"### Target: `channels`")[0])
        self.assertEqual(changed.split(b"### Target: `closures`")[1], original.split(b"### Target: `closures`")[1])

    def test_identical_event_retry_ignores_implicit_time_and_rejects_conflict(self):
        subject = self.setup_target()
        self.record("attempt", "independent")
        original = self.snapshot(self.root)
        self.record("attempt", "independent")
        self.assertEqual(self.snapshot(self.root), original)
        self.assertIn("conflict", self.record("attempt", "assisted", check=False))
        self.assertEqual(self.snapshot(self.root), original)
        self.assertEqual(len((subject / "log.jsonl").read_text().splitlines()), 1)

    def test_report_and_accurate_explanation_do_not_schedule_practice(self):
        self.setup_target()
        self.record("reported-use", "reported", "2026-01-01T10:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["stage"], "Unknown")
        self.assertIsNone(target["next_review_at"])
        self.record("accurate-explanation", "understood", "2026-01-01T11:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["stage"], "Understood")
        self.assertIsNone(target["next_review_at"])

    def test_analysis_coverage_records_one_count_per_source_without_a_target(self):
        subject = self.setup_target()
        original = self.target()["target"]
        args = (
            "record-evidence", "--subject", "go", "--result", "observed",
            "--evidence", "Analyzed the learner's prose.", "--source", "chat:message-42",
            "--analyzed-words", "42",
        )
        self.run_cli(*args, "--event-id", "analysis")
        committed = (subject / "log.jsonl").read_bytes()
        self.run_cli(*args, "--event-id", "analysis")
        self.assertIn("already counted", self.run_cli(*args, "--event-id", "duplicate", check=False))
        self.assertEqual((subject / "log.jsonl").read_bytes(), committed)
        event = json.loads(committed)
        self.assertIsNone(event["target_id"])
        self.assertEqual(event["analyzed_words"], 42)
        self.assertEqual(self.target()["target"], original)

    def test_review_intervals_use_actual_due_attempts_and_gate_mastery(self):
        self.setup_target()
        for identifier, result, at, interval, due, stage, flags in (
            ("initial", "independent", "2026-01-01", 0, "2026-01-04", "Practised", []),
            ("early", "applied", "2026-01-02", 0, "2026-01-04", "Applied", []),
            ("late-three", "independent", "2026-01-06", 1, "2026-01-13", "Applied", []),
            ("due-seven", "independent", "2026-01-13", 2, "2026-02-12", "Applied", ["--done"]),
            ("early-thirty", "independent", "2026-02-11", 2, "2026-02-12", "Applied", ["--done"]),
            ("due-thirty", "independent", "2026-02-12", 2, "2026-03-14", "Applied", []),
            ("done-thirty", "independent", "2026-03-14", 2, "2026-04-13", "Mastered", ["--done"]),
            ("reopen", "incorrect", "2026-03-15", 0, "2026-03-18", "Applied", ["--weakpoint", "Receive-only channels"]),
        ):
            with self.subTest(identifier=identifier):
                self.record(identifier, result, at + "T10:00:00Z", *flags)
                target = self.target()["target"]
                self.assertEqual(target["interval_step"], interval)
                self.assertEqual(target["next_review_at"], due + "T10:00:00Z")
                self.assertEqual(target["stage"], stage)
        self.assertEqual(self.target()["target"]["weakpoint"], "Receive-only channels")

    def test_assisted_attempt_resets_interval_and_early_success_preserves_due_date(self):
        self.setup_target()
        self.record("assisted", "assisted", "2026-01-01T10:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["stage"], "Unknown")
        self.assertEqual(target["next_review_at"], "2026-01-04T10:00:00Z")
        self.record("early", "independent", "2026-01-03T10:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["stage"], "Practised")
        self.assertEqual(target["next_review_at"], "2026-01-04T10:00:00Z")
        self.record("due", "independent", "2026-01-04T10:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["next_review_at"], "2026-01-11T10:00:00Z")
        self.assertEqual(target["interval_step"], 1)

    def test_incorrect_attempt_resets_advanced_checkpoint_to_three_days(self):
        self.setup_target()
        self.record("initial", "independent", "2026-01-01T10:00:00Z")
        self.record("due-three", "independent", "2026-01-04T10:00:00Z")
        self.record("incorrect", "incorrect", "2026-01-05T10:00:00Z")
        self.assertEqual(self.target()["target"]["next_review_at"], "2026-01-08T10:00:00Z")
        self.record("due-after-error", "independent", "2026-01-08T10:00:00Z")
        target = self.target()["target"]
        self.assertEqual(target["next_review_at"], "2026-01-15T10:00:00Z")
        self.assertEqual(target["interval_step"], 1)

    def test_invalid_or_stale_observation_leaves_store_unchanged(self):
        self.setup_target()
        self.record("later", "independent", "2026-01-05T10:00:00Z")
        original = self.snapshot(self.root)
        for args, message in (
            (("earlier", "incorrect", "2026-01-04T10:00:00Z"), "earlier"),
            (("../invalid", "independent", None), "invalid event id"),
            (("invalid-date", "independent", "2026-01-06"), "timezone"),
            (("done-claim", "reported", None, "--done"), "--done"),
            (("word-count", "reported", None, "--analyzed-words", "-1"), "analyzed-words"),
        ):
            with self.subTest(identifier=args[0]):
                self.assertIn(message, self.record(*args, check=False))
                self.assertEqual(self.snapshot(self.root), original)

    def test_concurrent_evidence_saves_keep_both_attempts(self):
        subject = self.setup_target()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda identifier: self.record(identifier, "independent"), ("one", "two")))
        events = [json.loads(line) for line in (subject / "log.jsonl").read_text().splitlines()]
        self.assertEqual({event["event_id"] for event in events}, {"one", "two"})
        self.assertEqual(self.target()["target"]["last_event"], 2)

    def test_retries_after_log_commit_recover_current_view_once(self):
        subject = self.setup_target()
        before = (subject / "state.json").read_bytes()
        self.interrupt_evidence()
        self.assertEqual((subject / "state.json").read_bytes(), before)
        committed = (subject / "log.jsonl").read_bytes()
        self.assertEqual(len(committed.splitlines()), 1)
        self.assertEqual(self.target()["target"]["last_event"], 1)
        self.assertEqual((subject / "state.json").read_bytes(), before)
        self.record("retry", "independent", "2026-01-01T10:00:00Z")
        self.assertEqual((subject / "log.jsonl").read_bytes(), committed)
        self.assertEqual(self.target()["target"]["next_review_at"], "2026-01-04T10:00:00Z")
        self.assertEqual(self.target()["target"]["last_event"], 1)

    def test_interrupted_evidence_rejects_modified_result_before_replay(self):
        subject = self.setup_target()
        self.interrupt_evidence("assisted")
        log = subject / "log.jsonl"
        log.write_bytes(log.read_bytes().replace(b'"assisted"', b'"independent"'))
        original = self.snapshot(self.root)
        self.assertIn("checksum", self.run_cli(
            "read-target", "--subject", "go", "--target", "channels", check=False,
        ))
        self.assertIn("checksum", self.record("next", "independent", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_interrupted_evidence_rejects_another_subjects_event(self):
        subject = self.setup_target()
        self.enroll("sql")
        self.run_cli(
            "define-target", "--subject", "sql", "--id", "channels",
            "--explanation", "The sender closes the channel.", "--question", "Who closes the channel?",
            "--criterion", "Identify which side owns closure.", "--concept", "channel ownership",
        )
        self.interrupt_evidence("independent")
        other = self.root / "subjects" / "sql"
        (other / "log.jsonl").write_bytes((subject / "log.jsonl").read_bytes())
        original = self.snapshot(self.root)
        self.assertIn("subject", self.run_cli(
            "read-target", "--subject", "sql", "--target", "channels", check=False,
        ))
        self.assertEqual(self.snapshot(self.root), original)

    def test_schema_valid_cache_edits_cannot_skip_mastery_checkpoints(self):
        subject = self.setup_target()
        self.record("initial", "independent", "2026-01-01T10:00:00Z")
        state_file = subject / "state.json"
        state = json.loads(state_file.read_text())
        state["targets"][0]["interval_step"] = 2
        state_file.write_text(json.dumps(state))
        original = self.snapshot(self.root)
        self.assertIn("checksum", self.record(
            "due-three", "independent", "2026-01-04T10:00:00Z", "--done", check=False,
        ))
        self.assertEqual(self.snapshot(self.root), original)

    def test_evidence_rejects_invalid_dependencies_in_old_compact_state(self):
        subject = self.setup_target()
        self.define("closures", "--dependency", "channels")
        state_file = subject / "state.json"
        baseline = state_file.read_bytes()
        for dependency, message in (("missing", "unknown dependency"), ("closures", "dependency cycle")):
            with self.subTest(dependency=dependency):
                (subject / "log.jsonl").write_bytes(b"")
                state = json.loads(baseline)
                state.pop("log_cursor", None)
                state.pop("checksum", None)
                state["targets"][0]["dependencies"] = [dependency]
                state_file.write_text(json.dumps(state))
                corrupted = self.snapshot(self.root)
                self.assertIn(message, self.record("attempt", "independent", check=False))
                self.assertEqual(self.snapshot(self.root), corrupted)

    def test_invalid_evidence_does_not_finish_pending_definition(self):
        import storage
        import state

        subject = self.setup_target()
        self.record("initial", "independent", "2026-01-01T10:00:00Z")
        real_write = storage.write_json

        def interrupt_after_marking(path, value):
            if "progress_pending" not in value:
                raise OSError("interrupted final definition state write")
            return real_write(path, value)

        args = state.build_parser().parse_args([
            "--config", str(self.config), "define-target", "--subject", "go", "--id", "closures",
            "--explanation", "Senders close channels.", "--question", "Who closes?",
            "--criterion", "Identify the sender.", "--concept", "ownership",
        ])
        with patch.object(storage, "write_json", side_effect=interrupt_after_marking):
            with self.assertRaisesRegex(OSError, "interrupted"):
                args.handler(args)
        original = self.snapshot(self.root)
        for record_args, message in (
            (("invalid-target", "independent", None, "--target", "missing"), "unknown target"),
            (("initial", "assisted"), "conflict"),
            (("out-of-order", "assisted", "2025-12-31T10:00:00Z"), "earlier"),
        ):
            with self.subTest(message=message):
                (subject / "state.json").write_bytes(original[Path("subjects/go/state.json")])
                self.assertIn(message, self.record(*record_args, check=False))
                self.assertEqual(self.snapshot(self.root), original)
        self.record("due-three", "independent", "2026-01-04T10:00:00Z")
        self.assertNotIn("progress_pending", json.loads((subject / "state.json").read_text()))
        self.assertEqual(self.target()["target"]["next_review_at"], "2026-01-11T10:00:00Z")

    def test_committed_log_corruption_is_reported_without_repair(self):
        subject = self.setup_target()
        self.record("attempt", "independent")
        log = subject / "log.jsonl"
        log.write_bytes(log.read_bytes().replace(b"the sender", b"the closer"))
        original = self.snapshot(self.root)
        self.assertIn("log", self.record("next", "independent", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_stale_event_reference_is_reported_without_repair(self):
        import storage

        subject = self.setup_target()
        self.record("first", "independent")
        self.record("second", "independent")
        state_file = subject / "state.json"
        state = json.loads(state_file.read_text())
        state["targets"][0]["last_event"] = 1
        storage.write_subject_state(subject, state)
        original = self.snapshot(self.root)
        self.assertIn("event reference", self.record("third", "independent", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_paused_subject_refuses_new_definitions_and_evidence(self):
        self.setup_target()
        registry = self.root / "registry.md"
        registry.write_text(registry.read_text().replace("Enabled: true", "Enabled: false"))
        original = self.snapshot(self.root)
        self.assertIn("paused", self.record("attempt", "independent", check=False))
        self.assertIn("paused", self.define("closures", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_writing_migrated_store_preserves_legacy_bytes(self):
        legacy = self.legacy_store()
        old_log = legacy / "subjects" / "go" / "events.jsonl"
        old_log.write_bytes(old_log.read_bytes().rstrip(b"\n"))
        original = self.snapshot(legacy)
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        subject = self.root / "subjects" / "go"
        self.define("sends", "--dependency", "channels")
        self.record("new-attempt", "independent", "2026-10-05T10:00:00Z")
        self.assertTrue((subject / "log.jsonl").read_bytes().startswith(old_log.read_bytes() + b"\n"))
        self.assertIn("- Link: https://go.dev/doc/", (subject / "progress.md").read_text())
        self.assertEqual(self.target()["target"]["next_review_at"], "2026-10-08T10:00:00Z")
        self.assertEqual(self.snapshot(legacy), original)

    def test_location_is_read_only_until_configured_and_reused_across_directories(self):
        self.assertEqual(self.run_cli("locate"), {
            "configured": False, "suggested_root": str((ROOT / "skills" / "learning-data").resolve()),
        })
        self.assertFalse(self.config.exists())
        self.assertFalse(self.root.exists())
        self.run_cli("configure", "--path", "Obsidian Vault/Learning Data")
        another_directory = self.workspace / "elsewhere"
        another_directory.mkdir()
        self.assertEqual(self.run_cli("locate", cwd=another_directory), {
            "configured": True, "root": str(self.root),
        })

    def test_missing_configured_store_is_not_recreated(self):
        self.configure()
        shutil.rmtree(self.root)
        self.assertIn("configured learning store", self.run_cli("locate", check=False))
        self.assertIn("configured learning store", self.enroll(check=False))
        self.assertFalse(self.root.exists())

    def test_import_practice_and_recap_follow_the_selected_symlink_across_commands(self):
        self.root.mkdir(parents=True)
        link = self.workspace / "shared skills"
        link.symlink_to(self.root.parent.name, target_is_directory=True)
        selected = link / self.root.name
        self.run_cli("configure", "--path", str(selected.relative_to(self.workspace)))
        self.enroll()
        self.define()
        self.record("import", "reported", "2026-03-01T10:00:00Z")
        original = self.snapshot(self.root)
        moved = self.workspace / "moved"
        shutil.copytree(self.root.parent, moved)
        link.unlink()
        link.symlink_to(moved, target_is_directory=True)
        self.assertEqual(self.run_cli("routes", "--check", cwd=moved)["root"], str(moved / self.root.name))
        self.assertEqual(self.run_cli("select", "--subject", "go")["candidates"][0]["target_id"], "channels")
        self.record("practice", "independent", "2026-03-02T10:00:00Z")
        recap = self.run_cli("recap", "--subject", "go", "--from", "2026-03-01T00:00:00Z",
                             "--to", "2026-03-03T00:00:00Z")
        counts = recap["subjects"][0]["period_results"]
        self.assertEqual((counts["reported"], counts["independent"]), (1, 1))
        self.assertEqual(self.snapshot(self.root), original)

    def test_broken_store_link_neither_falls_back_nor_creates_its_target(self):
        self.root.mkdir(parents=True)
        link = self.workspace / "study"
        link.symlink_to(self.root, target_is_directory=True)
        self.run_cli("configure", "--path", str(link))
        self.enroll()
        original = self.snapshot(self.root)
        link.unlink()
        missing = self.workspace / "missing"
        link.symlink_to(missing, target_is_directory=True)
        self.assertIn(str(link), self.run_cli("routes", "--check", check=False))
        self.enroll("sql", check=False)
        self.assertEqual(self.snapshot(self.root), original)
        self.config = self.workspace / "unused.json"
        self.run_cli("configure", "--path", str(link / "study"), check=False)
        self.assertFalse(self.config.exists())
        self.assertFalse(missing.exists())

    def test_broken_default_locator_link_blocks_shared_and_legacy_commands(self):
        locator = self.workspace / ".config/always-learning/location.json"
        locator.parent.mkdir(parents=True)
        missing = self.workspace / "missing.json"
        locator.symlink_to(missing)
        for args in (["status"], ["configure", "--path", str(self.root)]):
            with self.subTest(command=args[0]):
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), *args], env=dict(os.environ, HOME=str(self.workspace)),
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn(str(locator), result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(locator.is_symlink())
        self.assertFalse(missing.exists())
        self.assertFalse(self.root.exists())

    def test_only_explicit_switch_changes_the_shared_location(self):
        self.setup_target()
        original = self.snapshot(self.root)
        other = self.workspace / "other store"
        self.assertIn("already configured", self.run_cli("configure", "--path", str(other), check=False))
        self.assertFalse(other.exists())
        self.run_cli("configure", "--path", str(other), "--switch")
        self.enroll("sql")
        self.assertEqual([item["id"] for item in self.run_cli("routes")["subjects"]], ["sql"])
        self.assertEqual(self.snapshot(self.root), original)
        self.run_cli("configure", "--path", str(self.root), "--switch")
        self.assertEqual(self.target()["target"]["id"], "channels")

    def test_failed_switch_preserves_the_saved_location(self):
        self.setup_target()
        locator = self.config.read_bytes()
        other = self.workspace / "unrelated"
        other.mkdir()
        (other / "notes.md").write_text("Notes")
        self.assertIn("destination exists", self.run_cli("configure", "--path", str(other), "--switch", check=False))
        self.assertEqual(self.config.read_bytes(), locator)
        self.assertEqual(self.target()["target"]["id"], "channels")

    def test_missing_enrolled_log_stops_location_and_enrollment(self):
        self.configure()
        self.enroll()
        log = self.root / "subjects" / "go" / "log.jsonl"
        log.unlink()
        original = self.snapshot(self.root)
        self.assertIn("log.jsonl", self.run_cli("locate", check=False))
        self.assertIn("log.jsonl", self.enroll("sql", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_locate_checks_log_presence_without_parsing_its_content(self):
        self.configure()
        self.enroll()
        log = self.root / "subjects" / "go" / "log.jsonl"
        log.write_text("invalid history\n")
        self.assertTrue(self.run_cli("locate")["configured"])
        self.assertIn("invalid log record", self.run_cli(
            "configure", "--path", str(self.root), check=False,
        ))

    def test_invalid_existing_compact_state_blocks_enrollment(self):
        self.configure()
        self.enroll()
        state = self.root / "subjects" / "go" / "state.json"
        state.write_text("{")
        original = self.snapshot(self.root)
        self.assertTrue(self.run_cli("locate")["configured"])
        self.assertEqual(self.snapshot(self.root), original)
        error = self.enroll("sql", check=False)
        self.assertIn("invalid JSON", error)
        self.assertIn("subjects/go/state.json", error)
        self.assertEqual(self.snapshot(self.root), original)
        self.assertEqual({path.name for path in (self.root / "subjects").iterdir()}, {"go"})

    def test_invalid_metadata_leaves_no_subject_or_registry_entry(self):
        self.configure()
        original = self.snapshot(self.root)
        for identifier, done in [("go", " "), ("go", "???"), ("../go", "Ship a tool.")]:
            with self.subTest(identifier=identifier, done=done):
                self.enroll(identifier, done, check=False)
                self.assertEqual(self.snapshot(self.root), original)
                self.assertEqual(list((self.root / "subjects").iterdir()), [])

    def test_enrollment_creates_independent_subjects_and_refuses_a_duplicate(self):
        self.configure()
        self.enroll()
        self.enroll("sql", "Write a correct query with a window function.")
        subjects_folder = self.root / "subjects"
        self.assertEqual({path.name for path in subjects_folder.iterdir()}, {"go", "sql"})
        for path in subjects_folder.iterdir():
            self.assertEqual({file.name for file in path.iterdir()}, {
                "progress.md", "state.json", "log.jsonl",
            })
            state = json.loads((path / "state.json").read_text())
            self.assertRegex(state.pop("checksum"), r"^[a-f0-9]{64}$")
            self.assertEqual(state, {
                "schema_version": 1, "targets": [], "planned_dependencies": {},
                "log_cursor": {
                    "bytes": 0, "records": 0,
                    "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                },
            })
            self.assertEqual((path / "log.jsonl").read_text(), "")
        self.assertIn("Build a command-line tool in Go.", (subjects_folder / "go" / "progress.md").read_text())
        self.assertIn("Ask one question at a time.", (subjects_folder / "go" / "progress.md").read_text())
        original = self.snapshot(self.root)
        self.assertIn("already exists", self.enroll(done="Rewrite the goal.", check=False))
        self.assertEqual(self.snapshot(self.root), original)

    def test_configure_refuses_an_unrelated_directory(self):
        self.root.mkdir(parents=True)
        notice = self.root / "notes.md"
        notice.write_text("Personal notes")
        self.assertIn("destination exists", self.run_cli("configure", "--path", str(self.root), check=False))
        self.assertEqual(list(self.root.iterdir()), [notice])
        self.assertFalse(self.config.exists())

    def test_concurrent_enrollments_preserve_both_registry_entries(self):
        self.configure()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(self.enroll, ("sql", "go")))
        registry = (self.root / "registry.md").read_text()
        for identifier in ("sql", "go"):
            self.assertIn(f"subjects/{identifier}", registry)
            self.assertTrue((self.root / "subjects" / identifier / "state.json").is_file())

    def test_locate_rejects_malformed_locator(self):
        self.config.parent.mkdir()
        self.config.write_text(json.dumps({"schema_version": 2, "root": "relative"}))
        self.assertIn("locator", self.run_cli("locate", check=False))

    def test_configure_refuses_a_store_with_malformed_progress(self):
        self.configure()
        self.enroll()
        self.config = self.workspace / "alternate" / "location.json"
        progress = self.root / "subjects" / "go" / "progress.md"
        progress.write_text("# Unrelated content\n")
        self.assertIn("invalid progress sections", self.run_cli(
            "configure", "--path", str(self.root), check=False,
        ))
        self.assertFalse(self.config.exists())

    def test_configure_refuses_a_store_with_invalid_log_records(self):
        self.configure()
        self.enroll()
        log = self.root / "subjects" / "go" / "log.jsonl"
        for index, record in enumerate(("broken\n", "[]\n")):
            with self.subTest(record=record):
                self.config = self.workspace / f"alternate-{index}" / "location.json"
                log.write_text(record)
                self.assertIn("invalid log record", self.run_cli(
                    "configure", "--path", str(self.root), check=False,
                ))
                self.assertFalse(self.config.exists())

    def test_configure_rejects_path_intersections_before_mutation(self):
        for config, root in (
            (self.config, self.config / "notes"),
            (self.root / "location.json", self.root),
        ):
            with self.subTest(config=config, root=root):
                self.config = config
                self.assertIn("locator must be outside", self.run_cli(
                    "configure", "--path", str(root), check=False,
                ))
                self.assertFalse(config.exists())
                self.assertFalse(root.exists())

    def test_migration_preserves_sources_due_dates_and_observed_events(self):
        legacy = self.legacy_store()
        original = self.snapshot(legacy)
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        self.assertEqual(self.run_cli("locate")["root"], str(self.root))
        new = self.root / "subjects" / "go"
        self.assertEqual((new / "log.jsonl").read_bytes(), original[Path("subjects/go/events.jsonl")])
        progress = (new / "progress.md").read_text()
        self.assertIn("https://go.dev/doc/", progress)
        self.assertIn("A deeper source on channels.", progress)
        self.assertIn("### Target: `goroutines`", progress)
        self.assertIn("Ship a service.", progress)
        targets = {target["id"]: target for target in json.loads((new / "state.json").read_text())["targets"]}
        self.assertEqual(targets["goroutines"]["stage"], "Understood")
        self.assertEqual(targets["goroutines"]["reference"], "progress.md#target-goroutines")
        self.assertEqual(targets["goroutines"]["last_event"], 1)
        self.assertEqual(targets["goroutines"]["next_review_at"], "2026-10-02T10:00:00Z")
        self.assertEqual(targets["channels"]["stage"], "Unknown")
        self.assertIsNone(targets["channels"]["last_event"])
        self.assertEqual(targets["channels"]["dependencies"], ["goroutines"])
        self.assertEqual(self.snapshot(legacy), original)

    def test_select_indexes_cursorless_migration_without_changing_evidence(self):
        import selection

        subject = self.attach_migration_fixture("fdbe2cc")
        original = self.snapshot(subject)
        candidates = self.run_cli("select", "--subject", "go", "--concept", "goroutines",
                                  "--now", "2026-10-10T00:00:00Z")["candidates"]
        self.assertEqual([(target["target_id"], target["next_review_at"]) for target in candidates],
                         [("goroutines", "2026-10-02T10:00:00Z")])
        current = self.snapshot(subject)
        old_state = json.loads(original.pop(Path("state.json")))
        new_state = json.loads(current.pop(Path("state.json")))
        self.assertEqual(current, original)
        self.assertEqual(new_state["targets"], old_state["targets"])
        self.assertEqual(new_state["log_cursor"]["bytes"], len(original[Path("log.jsonl")]))
        self.assertEqual(new_state["log_cursor"]["records"], 1)
        open_file = Path.open

        def compact_only(path, *args, **kwargs):
            if path.parent == subject:
                self.assertEqual(path.name, "state.json")
            return open_file(path, *args, **kwargs)

        with patch.object(Path, "open", compact_only):
            self.assertEqual(selection.select(self.config, ["go"], ["goroutines"], now="2026-10-10T00:00:00Z"),
                             {"candidates": candidates})

    def test_explicit_config_cannot_fall_through_to_legacy_storage(self):
        self.setup_target()
        legacy = self.legacy_store()
        before_legacy, before_current = self.snapshot(legacy), self.snapshot(self.root)
        with patch.dict(os.environ, {"ALWAYS_LEARNING_HOME": str(legacy)}):
            self.assertIn("--config", self.run_cli("set-enabled", "--disabled", check=False))
        self.assertIn("--home", self.run_cli("--home", str(legacy), "pause", "--subject", "go", check=False))
        self.assertEqual(self.snapshot(legacy), before_legacy)
        self.assertEqual(self.snapshot(self.root), before_current)

    def test_active_shared_locator_blocks_implicit_legacy_commands(self):
        import state
        import storage

        self.setup_target()
        legacy = self.legacy_store()
        original = self.snapshot(legacy)
        with patch.dict(os.environ, {"ALWAYS_LEARNING_HOME": str(legacy)}), \
                patch.object(storage, "locator_path", return_value=self.config), \
                patch.object(sys, "argv", ["state.py", "set-enabled", "--disabled"]):
            with self.assertRaises(SystemExit) as failure:
                state.main()
        self.assertEqual(failure.exception.code, 2)
        self.assertEqual(self.snapshot(legacy), original)

    def test_select_does_not_index_modern_events_with_a_missing_cursor(self):
        import storage

        subject = self.setup_target()
        self.record("initial", "independent", "2026-01-01T10:00:00Z")
        compact = json.loads((subject / "state.json").read_text())
        del compact["log_cursor"]
        storage.write_subject_state(subject, compact)
        original = self.snapshot(subject)
        self.assertIn("missing cursor for evidence log", self.run_cli("select", "--subject", "go", check=False))
        self.assertEqual(self.snapshot(subject), original)

    def test_read_target_indexes_planned_dependencies_from_older_migration(self):
        subject = self.attach_migration_fixture("9da2588")
        result = self.run_cli("read-target", "--subject", "go", "--target", "goroutines")
        self.assertIn("How do goroutines work?", result["definition"])
        compact = json.loads((subject / "state.json").read_text())
        self.assertEqual(compact["planned_dependencies"], {"buffers": ["messages"], "messages": []})

    def test_select_keeps_older_planned_dependencies_blocked(self):
        self.attach_migration_fixture("9da2588")
        args = ("select", "--subject", "go", "--now", "2026-10-10T00:00:00Z")
        self.assertEqual([item["target_id"] for item in self.run_cli(*args)["candidates"]], ["goroutines"])
        self.assertEqual(self.run_cli(*args, "--concept", "channels"), {"candidates": []})

    def test_archived_plan_cannot_validate_an_unrelated_missing_edge(self):
        import storage

        subject = self.attach_migration_fixture("9da2588")
        compact = json.loads((subject / "state.json").read_text())
        next(target for target in compact["targets"] if target["id"] == "channels")["dependencies"] = ["messages"]
        storage.write_subject_state(subject, compact)
        original = self.snapshot(subject)
        self.assertIn("unknown dependency messages", self.run_cli("select", "--subject", "go", check=False))
        self.assertEqual(self.snapshot(subject), original)

    def test_migration_accepts_unreviewed_item_without_optional_rating(self):
        legacy = self.legacy_store()
        mastery = legacy / "subjects" / "go" / "mastery.json"
        old = json.loads(mastery.read_text())
        del old["items"][1]["last_rating"]
        mastery.write_text(json.dumps(old))
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        state = self.root / "subjects" / "go" / "state.json"
        self.assertEqual(json.loads(state.read_text())["targets"][1]["stage"], "Unknown")

    def test_migration_keeps_a_planned_prerequisite_blocked_without_hiding_other_targets(self):
        legacy = self.legacy_store()
        plan = legacy / "subjects" / "go" / "PLAN.md"
        plan.write_text(plan.read_text().replace("Depends on: goroutines", "Depends on: buffers")
                        + "\n### `buffers`\n\n- Outcome: Explain channel buffering.\n"
                          "- Concepts: buffers\n- Depends on: none\n")
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        candidates = self.run_cli("select", "--subject", "go", "--concept", "goroutines",
                                  "--now", "2026-10-10T00:00:00Z")["candidates"]
        self.assertEqual([candidate["target_id"] for candidate in candidates], ["goroutines"])
        self.assertIn("How do goroutines work?", self.run_cli(
            "read-target", "--subject", "go", "--target", "goroutines",
        )["definition"])
        self.assertEqual(self.run_cli("select", "--subject", "go", "--concept", "channels",
                                      "--now", "2026-10-10T00:00:00Z"), {"candidates": []})
        self.assertIn("dependency cycle", self.define("buffers", "--dependency", "channels", check=False))
        self.define("buffers")
        self.run_cli("record-evidence", "--subject", "go", "--target", "buffers",
                     "--event-id", "buffer-practice", "--source", "fixture-review", "--result", "independent",
                     "--evidence", "Explained buffering.", "--at", "2026-10-08T10:00:00Z")
        candidates = self.run_cli("select", "--subject", "go", "--concept", "channels",
                                  "--now", "2026-10-10T00:00:00Z")["candidates"]
        self.assertEqual([candidate["target_id"] for candidate in candidates], ["channels"])

    def test_materializing_planned_target_preserves_its_inherited_dependencies(self):
        legacy = self.legacy_store()
        plan = legacy / "subjects/go/PLAN.md"
        plan.write_text(plan.read_text().replace("Depends on: goroutines", "Depends on: buffers")
                        + "\n### `buffers`\n\n- Outcome: Explain channel buffering.\n"
                          "- Concepts: buffers\n- Depends on: messages\n"
                          "\n### `messages`\n\n- Outcome: Explain message delivery.\n"
                          "- Concepts: messages\n- Depends on: none\n")
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        self.assertEqual(self.define("buffers")["dependencies"], ["messages"])
        target = self.run_cli("read-target", "--subject", "go", "--target", "buffers")
        self.assertIn("- Dependencies: messages\n", target["definition"])
        self.assertEqual(self.run_cli("select", "--subject", "go", "--concept", "buffers"), {"candidates": []})

    def test_updating_definition_keeps_dependencies_unless_cleared_explicitly(self):
        self.setup_target()
        self.define("closures", "--dependency", "channels")
        self.assertEqual(self.define("closures", "--update", question="Who owns closure?")["dependencies"],
                         ["channels"])
        target = self.run_cli("read-target", "--subject", "go", "--target", "closures")
        self.assertIn("- Dependencies: channels\n", target["definition"])
        self.assertEqual(self.define("closures", "--update", "--clear-dependencies")["dependencies"], [])

    def test_migration_preserves_raw_markdown_and_ignores_legacy_target_headings(self):
        legacy = self.legacy_store()
        resources = legacy / "subjects" / "go" / "RESOURCES.md"
        raw = resources.read_bytes() + b"\n```\r\nquote\r\n```\r\n\r\n### Target: `channels`\r\n"
        resources.write_bytes(raw)
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        progress = self.root / "subjects" / "go" / "progress.md"
        self.assertIn(raw, progress.read_bytes())
        self.assertTrue(self.run_cli("locate")["configured"])

    def test_migration_target_id_can_match_the_targets_section(self):
        legacy = self.legacy_store()
        for path in (legacy / "subjects" / "go").iterdir():
            path.write_bytes(path.read_bytes().replace(b"goroutines", b"targets"))
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        new = self.root / "subjects" / "go"
        progress = (new / "progress.md").read_text()
        reference = json.loads((new / "state.json").read_text())["targets"][0]["reference"]
        self.assertIn("### Target: `targets`", progress)
        self.assertEqual(reference, "progress.md#target-targets")

    def test_invalid_migration_leaves_source_and_destination_untouched(self):
        legacy = self.legacy_store()
        (legacy / "subjects" / "go" / "events.jsonl").write_text("{invalid}\n")
        original = self.snapshot(legacy)
        self.assertIn("invalid event JSON", self.run_cli(
            "migrate", "--from", str(legacy), "--to", str(self.root), check=False,
        ))
        self.assertEqual(self.snapshot(legacy), original)
        self.assertFalse(self.root.exists())
        self.assertFalse(self.config.exists())

    def test_migration_keeps_an_unfinished_subject_disabled_without_fake_targets(self):
        legacy = self.workspace / "legacy"
        subprocess.run(
            [sys.executable, str(SCRIPT), "--home", str(legacy), "init-subject",
             "--id", "go", "--title", "Go", "--mission", "Use Go at work."],
            check=True, capture_output=True, text=True,
        )
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        self.assertIn("- Enabled: false", (self.root / "registry.md").read_text())
        self.assertEqual(
            json.loads((self.root / "subjects" / "go" / "state.json").read_text())["targets"], []
        )
        self.assertEqual((self.root / "subjects" / "go" / "log.jsonl").read_text(), "")
