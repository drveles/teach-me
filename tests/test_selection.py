import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "always-learning" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import evidence
import state
import storage


class SelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        workspace = Path(temporary.name).resolve()
        self.config = workspace / "locator.json"
        self.root = workspace / "learning data"

    def run_cli(self, *args, error=None):
        output, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", ["state.py", "--config", str(self.config), *args]):
            with redirect_stdout(output), redirect_stderr(stderr):
                try:
                    code = state.main()
                except SystemExit as failure:
                    code = failure.code
        if error is not None:
            self.assertNotEqual(code, 0)
            self.assertIn(error, stderr.getvalue())
        else:
            self.assertEqual(code, 0, stderr.getvalue())
            return json.loads(output.getvalue())

    def enroll(self):
        storage.publish_store(self.root, self.config, [])
        storage.start_subject(self.config, "english", "English", "Speak at work.",
                              "Everyday English.", "Express intentions.", ["Keep coaching brief."])
        storage.start_subject(self.config, "architecture", "Architecture", "Design resilient systems.",
                              "Distributed storage.", "Explain quorum intersection.", [])

    def define(self, identifier, *, subject="english", dependencies=()):
        evidence.define_target(
            self.config, subject, identifier, f"Explanation for {identifier}.",
            f"Practice question about {identifier}?", ["Express it independently."],
            [identifier.replace("-", " "), "intentions"], dependencies=dependencies,
        )

    def save(self, identifier, result, day, *, weakpoint=None, done=False):
        evidence.record_evidence(
            self.config, "english", identifier, f"attempt-{identifier}-{day}", result,
            "Observed the learner's attempt.", f"test-message-{day}",
            at=f"2026-{day}T00:00:00Z", weakpoint=weakpoint, done=done,
        )

    def select(self, *args, subject="english", now="2026-02-20T00:00:00Z"):
        return self.run_cli("select", "--subject", subject, "--now", now, *args)["candidates"]

    def test_missing_locator_does_not_create_storage(self):
        self.assertFalse(self.run_cli("routes")["configured"])
        self.assertEqual(self.run_cli("routes", "--check"), {"configured": False, "subjects": []})
        self.run_cli("select", "--subject", "english", error="unconfigured")
        self.assertFalse(self.config.exists())
        self.assertFalse(self.root.exists())

    def test_checked_routes_distinguish_an_empty_store_from_missing_storage(self):
        storage.publish_store(self.root, self.config, [])
        self.assertEqual(self.run_cli("routes", "--check"), {
            "configured": True, "root": str(self.root), "subjects": [],
        })
        (self.root / "registry.md").unlink()
        self.run_cli("routes", "--check", error="missing registry.md")
        self.assertFalse((self.root / "registry.md").exists())

    def test_checked_routes_report_missing_files_and_keep_paused_subjects(self):
        self.enroll()
        self.run_cli("pause", "--subject", "architecture")
        self.assertEqual(self.run_cli("routes", "--check"), self.run_cli("routes"))
        for name in storage.SUBJECT_FILES:
            with self.subTest(name=name):
                path = self.root / "subjects/english" / name
                contents = path.read_bytes()
                path.unlink()
                english, architecture = self.run_cli("routes", "--check")["subjects"]
                self.assertIn(str(path), english["storage_error"])
                self.assertNotIn("storage_error", architecture)
                self.assertFalse(architecture["enabled"])
                self.assertFalse(path.exists())
                path.write_bytes(contents)

    def test_routes_reads_only_locator_and_registry(self):
        self.enroll()
        original_stat = Path.stat
        original_open = Path.open

        def guarded_stat(path, *args, **kwargs):
            self.assertNotIn(self.root / "subjects", path.parents)
            return original_stat(path, *args, **kwargs)

        def guarded_open(path, *args, **kwargs):
            self.assertIn(path, {self.config, self.root / "registry.md"})
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "stat", guarded_stat), patch.object(Path, "open", guarded_open):
            routes = self.run_cli("routes")
        self.assertEqual(set(routes), {"configured", "root", "subjects"})
        self.assertEqual(routes["root"], str(self.root))
        self.assertEqual([entry["id"] for entry in routes["subjects"]], ["english", "architecture"])

    def test_select_touches_no_unrelated_subject_or_full_history(self):
        self.enroll()
        self.define("want-infinitive")
        self.define("quorum", subject="architecture")
        original_stat = Path.stat
        original_open = Path.open
        expected_reads = {self.config, self.root / "registry.md", self.root / "subjects/english/state.json"}
        reads = set()

        def guarded_stat(path, *args, **kwargs):
            self.assertNotIn(self.root / "subjects/architecture", (path, *path.parents))
            return original_stat(path, *args, **kwargs)

        def guarded_open(path, *args, **kwargs):
            self.assertIn(path, expected_reads)
            reads.add(path)
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "stat", guarded_stat), patch.object(Path, "open", guarded_open):
            candidates = self.select("--concept", "want INFinitive")
        self.assertEqual(reads, expected_reads)
        self.assertEqual([item["target_id"] for item in candidates], ["want-infinitive"])
        self.assertEqual(candidates[0]["reference"], "subjects/english/progress.md#target-want-infinitive")
        self.assertNotIn("Practice question", json.dumps(candidates))
        self.assertNotIn("Explanation", json.dumps(candidates))

    def test_overdue_weakness_precedes_first_practice_with_a_cap(self):
        self.enroll()
        for identifier in ("first-practice", "other-first-practice", "strong", "weaker", "early"):
            self.define(identifier)
        self.save("strong", "independent", "01-01")
        self.save("weaker", "incorrect", "02-01", weakpoint="omitted to")
        self.save("early", "independent", "02-19")
        self.assertEqual([item["target_id"] for item in self.select()], [
            "weaker", "strong", "first-practice",
        ])
        self.assertEqual(len(self.select("--limit", "1")), 1)
        self.run_cli("select", "--subject", "english", "--limit", "4", error="1")

    def test_explicit_practice_can_select_a_target_before_its_due_date(self):
        self.enroll()
        self.define("want-infinitive")
        self.save("want-infinitive", "independent", "02-19")
        self.assertEqual(self.select("--concept", "infinitive"), [])
        self.assertEqual([item["target_id"] for item in self.select("--practice", "--concept", "infinitive")],
                         ["want-infinitive"])
        self.assertEqual(self.select("--practice", "--concept", "finite"), [])

    def test_understood_with_no_due_date_is_available_for_first_practice(self):
        self.enroll()
        self.define("want-infinitive")
        self.save("want-infinitive", "understood", "02-19")
        self.assertEqual(self.select()[0]["stage"], "Understood")
        self.assertIsNone(self.select()[0]["next_review_at"])

    def test_dependency_requires_successful_practice_and_no_open_gap(self):
        self.enroll()
        self.define("base")
        self.define("advanced", dependencies=["base"])
        self.save("base", "understood", "02-01")
        self.assertEqual(self.select("--concept", "advanced"), [])
        self.save("base", "independent", "02-02")
        self.assertEqual(self.select("--concept", "advanced")[0]["target_id"], "advanced")
        self.save("base", "incorrect", "02-03", weakpoint="omitted to")
        self.assertEqual(self.select("--concept", "advanced"), [])

    def test_failure_with_no_known_gap_blocks_dependency_until_independent_recovery(self):
        self.enroll()
        self.define("base")
        self.define("advanced", dependencies=["base"])
        self.save("base", "independent", "02-01")
        self.assertEqual(self.select("--concept", "advanced")[0]["target_id"], "advanced")
        for day, result, recovery in (("02-02", "incorrect", "02-03"), ("02-04", "assisted", "02-05")):
            with self.subTest(result=result):
                self.save("base", result, day)
                self.assertEqual(self.select("--concept", "advanced"), [])
                self.save("base", "independent", recovery)
                self.assertEqual(self.select("--concept", "advanced")[0]["target_id"], "advanced")

    def test_prerequisite_without_cached_practice_result_remains_blocked(self):
        self.enroll()
        self.define("base")
        self.define("advanced", dependencies=["base"])
        self.save("base", "independent", "02-01")
        subject = self.root / "subjects/english"
        compact = storage.read_json(subject / "state.json")
        evidence.target_for(compact, "base").pop("last_practice_succeeded", None)
        storage.write_subject_state(subject, compact)
        self.assertEqual(self.select("--concept", "advanced"), [])
        self.save("base", "independent", "02-02")
        self.assertEqual(self.select("--concept", "advanced")[0]["target_id"], "advanced")

    def test_mastered_targets_are_excluded_from_implicit_selection(self):
        self.enroll()
        self.define("want-infinitive")
        for day in ("01-01", "01-04", "01-11", "02-10"):
            self.save("want-infinitive", "independent", day, done=True)
        self.assertEqual(self.select(now="2026-04-01T00:00:00Z"), [])
        self.assertEqual(self.select("--practice", "--concept", "want-infinitive")[0]["stage"], "Mastered")

    def test_pause_resume_is_subject_local_and_refreshes_for_the_next_turn(self):
        self.enroll()
        self.define("want-infinitive")
        self.define("quorum", subject="architecture")
        self.assertTrue(self.select())
        self.run_cli("pause", "--subject", "english")
        self.assertEqual(self.select(), [])
        self.assertTrue(self.select(subject="architecture"))
        self.run_cli("resume", "--subject", "english")
        self.assertTrue(self.select())
        self.save("want-infinitive", "independent", "02-19")
        self.assertEqual(self.select(), [])

    def test_pause_is_atomic_when_a_selected_state_checksum_is_corrupt(self):
        self.enroll()
        path = self.root / "subjects/architecture/state.json"
        compact = json.loads(path.read_text())
        compact["checksum"] = "0" * 64
        path.write_text(json.dumps(compact))
        self.run_cli("pause", "--subject", "english", "--subject", "architecture", error="checksum")
        self.assertTrue(all(entry["enabled"] for entry in self.run_cli("routes")["subjects"]))
        self.run_cli("select", "--subject", "architecture", error="checksum")

    def test_reads_return_only_selected_header_or_target(self):
        self.enroll()
        self.define("want-infinitive")
        self.define("other")
        header = self.run_cli("read-subject", "--subject", "english")["definition"]
        for text in ("Speak at work.", "Express intentions.", "Keep coaching brief."):
            self.assertIn(text, header)
        self.assertNotIn("### Target", header)
        definition = self.run_cli("read-target", "--subject", "english", "--target", "want-infinitive")["definition"]
        self.assertIn("Practice question about want-infinitive?", definition)
        self.assertNotIn("Explanation for other", definition)
        self.assertNotIn("Express intentions.", definition)
