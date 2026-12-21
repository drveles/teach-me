import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "always-learning" / "scripts" / "state.py"
sys.path.insert(0, str(SCRIPT.parent))

import evidence
import storage


class RecapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.config = self.workspace / "config" / "location.json"
        self.store = self.workspace / "Learning Data"

    def enroll(self, subject):
        if not self.config.exists():
            storage.publish_store(self.store, self.config, [], attach=True)
        storage.start_subject(self.config, subject, subject.title(), "Use the subject.",
                              "Everyday practice.", "Apply it independently.", [])
        evidence.define_target(self.config, subject, "pattern", "Reusable pattern.",
                               "How is it used?", ["Apply it accurately."], ["usage"], [], None, None)
        return self.store / "subjects" / subject

    def record(self, identifier, result, at, source, **details):
        target = None if result == "observed" else "pattern"
        return evidence.record_evidence(self.config, "english", target, identifier, result,
                                        "Recorded evidence.", source, at=at, **details)

    def snapshot(self):
        return {path.relative_to(self.workspace): path.read_bytes()
                for path in self.workspace.rglob("*") if path.is_file()}

    def run_recap(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--config", str(self.config), "recap", *args],
            cwd=self.workspace, capture_output=True, text=True,
            env={**os.environ, "ALWAYS_LEARNING_HOME": str(self.store)},
        )
        if error is not None:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(result.stdout, "")
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def recap(self, *args, **kwargs):
        return self.run_recap("--subject", "english", *args, **kwargs)

    def test_counts_actual_results_with_utc_bounds_and_reports_current_target(self):
        self.enroll("english")
        self.record("before", "incorrect", "2026-01-01T23:59:59Z", "chat:before")
        self.record("wrong", "incorrect", "2026-01-02T00:00:00Z", "chat:wrong")
        self.record("hint", "assisted", "2026-01-02T10:00:00Z", "chat:hint")
        self.record("explanation", "understood", "2026-01-03T08:00:00Z", "chat:explanation")
        self.record("claim", "reported", "2026-01-03T12:00:00Z", "chat:claim")
        self.record("unclear", "unknown", "2026-01-03T13:00:00Z", "chat:unclear")
        self.record("recall", "independent", "2026-01-04T10:00:00Z", "chat:recall")
        self.record("at-end", "applied", "2026-01-05T00:00:00Z", "chat:end")
        self.record("after-end", "incorrect", "2026-01-06T00:00:00Z", "chat:after",
                    weakpoint="Article choice.")

        report = self.recap("--from", "2026-01-02T08:00:00+08:00", "--to", "2026-01-05T00:00:00Z")
        self.assertEqual(report["period"], {"from": "2026-01-02T00:00:00Z", "to": "2026-01-05T00:00:00Z"})
        subject = report["subjects"][0]
        self.assertEqual(subject["period_results"], {
            "unknown": 1, "reported": 1, "observed": 0, "understood": 1, "incorrect": 1,
            "assisted": 1, "independent": 1, "applied": 0,
        })
        self.assertEqual(subject["current_targets"], [{
            "id": "pattern", "stage": "Applied", "weakpoint": "Article choice.",
            "next_review_at": "2026-01-09T00:00:00Z",
        }])

    def test_default_period_is_one_calendar_month_and_requires_valid_bounds(self):
        self.enroll("english")
        self.record("early", "reported", "2026-02-28T15:59:59Z", "chat:early")
        self.record("recent", "reported", "2026-02-28T16:00:00Z", "chat:recent")
        before = datetime.now().astimezone()
        default = self.recap()["period"]
        until = datetime.fromisoformat(default["to"].replace("Z", "+00:00"))
        self.assertLessEqual(before, until)
        self.assertLessEqual(until, datetime.now().astimezone())
        report = self.recap("--visual", "--timezone", "Asia/Manila", "--to", "2026-03-31T23:59:59+08:00")
        self.assertEqual(report["period"]["from"], "2026-02-28T15:59:59Z")
        self.assertEqual(report["chart"]["unit"], "day")
        self.assertEqual(report["subjects"][0]["period_results"]["reported"], 2)
        report = self.recap("--timezone", "Asia/Manila", "--to", "2026-04-01T00:00:00+08:00")
        self.assertEqual(report["period"]["from"], "2026-02-28T16:00:00Z")
        self.assertEqual(report["subjects"][0]["period_results"]["reported"], 1)
        self.recap("--from", "2026-01-01", error="timezone")
        self.recap("--from", "2026-02-01T00:00:00Z", "--to", "2026-01-01T00:00:00Z",
                   error="--from must be earlier than --to")

    def test_default_starts_at_first_shared_record_when_history_is_shorter(self):
        self.enroll("english")
        self.enroll("french")
        self.record("recent", "incorrect", "2026-06-05T00:00:00Z", "chat:recent")
        evidence.record_evidence(self.config, "french", "pattern", "older", "reported",
                                 "Imported observation.", "old:one", at="2026-06-03T00:00:00Z")

        report = self.recap("--visual", "--subject", "french", "--to", "2026-06-08T00:00:00Z")
        self.assertEqual(report["period"]["from"], "2026-06-03T00:00:00Z")
        self.assertEqual(len(report["chart"]["bucket_starts"]), 5)
        explicit = self.recap("--last", "1m", "--to", "2026-06-08T00:00:00Z")
        self.assertEqual(explicit["period"]["from"], "2026-05-08T00:00:00Z")

    def test_visual_buckets_share_a_calendar_and_include_empty_days(self):
        self.enroll("english")
        self.enroll("french")
        self.record("before", "incorrect", "2026-01-01T15:59:59Z", "chat:before")
        self.record("start", "incorrect", "2026-01-01T16:00:00Z", "chat:start")
        self.record("last", "applied", "2026-01-04T15:59:59Z", "chat:last")
        self.record("end", "assisted", "2026-01-04T16:00:00Z", "chat:end")
        before = self.snapshot()

        report = self.recap("--visual", "--timezone", "Asia/Manila", "--subject", "french",
                            "--from", "2026-01-02T00:00:00+08:00", "--to", "2026-01-05T00:00:00+08:00")
        self.assertEqual(report["chart"], {"unit": "day", "timezone": "Asia/Manila", "calendar_days": 3,
                                           "bucket_starts": ["2026-01-02", "2026-01-03", "2026-01-04"]})
        empty = dict.fromkeys(evidence.ASSESSED, 0)
        english, french = report["subjects"]
        self.assertEqual(english["activity_buckets"], [{**empty, "incorrect": 1}, empty, {**empty, "applied": 1}])
        self.assertEqual(french["activity_buckets"], [empty] * 3)
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn("chart", self.recap())
        self.recap("--visual", "--timezone", "Mars/Olympus", error="unknown timezone")

    def test_visual_uses_week_and_month_boundaries_for_long_periods(self):
        self.enroll("english")
        self.record("recall", "independent", "2026-01-05T00:00:00Z", "chat:one")

        for end, unit, first, last, assessed in (
            ("2026-03-01T23:59:59Z", "day", "2026-01-02", "2026-03-01", "2026-01-05"),
            ("2026-03-02T00:00:00Z", "week", "2025-12-29", "2026-02-23", "2026-01-05"),
            ("2027-01-01T23:59:59Z", "week", "2025-12-29", "2026-12-28", "2026-01-05"),
            ("2027-01-02T00:00:00Z", "month", "2026-01-01", "2027-01-01", "2026-01-01"),
        ):
            with self.subTest(end=end):
                report = self.recap("--visual", "--from", "2026-01-02T00:00:00Z", "--to", end)
                self.assertEqual(report["chart"]["unit"], unit)
                starts = report["chart"]["bucket_starts"]
                self.assertEqual((starts[0], starts[-1]), (first, last))
                buckets = report["subjects"][0]["activity_buckets"]
                self.assertEqual([bucket["independent"] for bucket in buckets], [int(day == assessed) for day in starts])

    def test_relative_periods_include_the_full_requested_range(self):
        self.enroll("english")
        for period, since, unit, bucket_count in (
            ("3m", "2026-02-28T00:00:00Z", "week", 14),
            ("6m", "2025-11-30T00:00:00Z", "week", 27),
            ("2y", "2024-05-31T00:00:00Z", "month", 25),
            ("3y", "2023-05-31T00:00:00Z", "month", 37),
        ):
            with self.subTest(period=period):
                report = self.recap("--visual", "--last", period, "--to", "2026-05-31T00:00:00Z")
                self.assertEqual(report["period"]["from"], since)
                self.assertEqual(report["chart"]["unit"], unit)
                self.assertEqual(len(report["chart"]["bucket_starts"]), bucket_count)
        self.recap("--last", "0m", error="positive")
        self.recap("--last", "1m", "--all-time", error="not allowed")
        self.recap("--last", "9999y", error="outside")

    def test_visual_keeps_activity_when_clock_falls_back_across_midnight(self):
        self.enroll("english")
        self.record("midnight", "independent", "1988-10-30T02:00:00Z", "chat:one")

        report = self.recap("--visual", "--timezone", "America/Goose_Bay",
                            "--from", "1988-10-30T01:58:00Z", "--to", "1988-10-30T02:03:00Z")
        self.assertEqual(report["chart"]["bucket_starts"], ["1988-10-29", "1988-10-30"])
        self.assertEqual([bucket["independent"] for bucket in report["subjects"][0]["activity_buckets"]], [0, 1])

    def test_all_time_uses_first_record_before_cutoff_across_selected_subjects(self):
        self.enroll("english")
        self.enroll("french")
        self.record("after-end", "reported", "2026-01-07T00:00:00Z", "chat:later")
        evidence.record_evidence(self.config, "french", "pattern", "old", "reported",
                                 "Imported observation.", "old:one", at="2025-09-10T00:00:00Z")
        report = self.recap("--all-time", "--visual", "--to", "2026-01-05T00:00:00Z", "--subject", "french")
        self.assertEqual(report["period"]["from"], "2025-09-10T00:00:00Z")
        self.assertEqual(report["chart"]["unit"], "week")
        self.assertEqual(report["subjects"][1]["period_results"]["reported"], 1)
        empty = self.recap("--all-time", "--visual", "--to", "2026-01-05T00:00:00Z")
        self.assertIsNone(empty["period"]["from"])
        self.assertEqual(empty["chart"]["bucket_starts"], [])
        self.recap("--all-time", "--from", "2025-09-10T00:00:00Z", error="not allowed")

    def test_visual_path_keeps_current_evidence_separate_from_historical_period(self):
        self.enroll("english")
        for target in ("current", "next"):
            evidence.define_target(self.config, "english", target, "Reusable pattern.",
                                   "How is it used?", ["Apply it accurately."], [target], [], None, None)
        for i, date in enumerate(("01-01", "01-04", "01-11", "02-10")):
            self.record(f"mastery-{i}", "applied", f"2026-{date}T00:00:00Z", f"chat:mastery-{i}", done=i == 3)
        evidence.record_evidence(self.config, "english", "current", "recent", "incorrect",
                                 "Recorded practice.", "chat:current", at="2026-03-01T00:00:00Z")
        evidence.record_evidence(self.config, "english", "next", "imported", "reported",
                                 "Imported observation.", "old:next", at="2026-03-02T00:00:00Z")

        report = self.recap("--visual", "--to", "2026-01-03T00:00:00Z")["subjects"][0]
        self.assertEqual(report["target_path"], {"done": "pattern", "recent_practice": "current", "suggested_next": "next"})
        self.assertEqual(report["period_results"]["incorrect"], 0)

    def test_word_counts_require_complete_source_coverage_in_period(self):
        self.enroll("english")
        self.record("wrong", "incorrect", "2026-01-02T12:00:00Z", "chat:one")
        self.record("hint", "assisted", "2026-01-02T12:00:01Z", "chat:one")
        self.record("recall", "independent", "2026-01-03T12:00:00Z", "chat:two")
        self.record("claim", "reported", "2026-01-03T12:00:01Z", "chat:claim")
        self.record("words-one", "observed", "2026-01-02T12:00:00Z", "chat:one", analyzed_words=136)
        self.record("words-two", "observed", "2026-01-04T00:00:00Z", "chat:two", analyzed_words=64)
        self.record("words-only", "observed", "2026-01-04T00:00:01Z", "chat:other", analyzed_words=10)

        for start, end, expected in (
            ("2026-01-01T00:00:00Z", "2026-01-05T00:00:00Z",
             {"status": "complete", "analyzed_words": 210, "source_count": 3}),
            ("2026-01-01T00:00:00Z", "2026-01-04T00:00:00Z", {"status": "partial"}),
            ("2026-01-03T00:00:00Z", "2026-01-04T00:00:00Z", {"status": "unavailable"}),
        ):
            with self.subTest(start=start, end=end):
                report = self.recap("--from", start, "--to", end)
                self.assertEqual(report["subjects"][0]["word_coverage"], expected)

    def test_paused_subject_includes_valid_pending_evidence_without_writes(self):
        path = self.enroll("english") / "log.jsonl"
        with patch.object(storage, "write_json", side_effect=OSError("interrupted state write")):
            with self.assertRaisesRegex(OSError, "interrupted state write"):
                self.record("pending", "incorrect", "2026-01-02T00:00:00Z", "chat:one",
                            weakpoint="Article choice.")
        subjects = storage.load_registry(self.store)
        subjects[0]["enabled"] = False
        storage.write_registry(self.store, subjects)
        before = self.snapshot()

        report = self.recap("--to", "2026-01-05T00:00:00Z")["subjects"][0]
        self.assertFalse(report["enabled"])
        self.assertEqual(report["period_results"]["incorrect"], 1)
        self.assertEqual(report["current_targets"][0]["weakpoint"], "Article choice.")
        self.assertEqual(report["current_targets"][0]["next_review_at"], "2026-01-05T00:00:00Z")
        self.assertEqual(self.snapshot(), before)

        path.write_bytes(path.read_bytes().removesuffix(b"\n"))
        before = self.snapshot()
        self.recap(error="unterminated pending evidence")
        self.assertEqual(self.snapshot(), before)

    def test_recap_reads_only_selected_subject_state_and_log(self):
        english = self.enroll("english")
        french = self.enroll("french")
        unrelated = self.enroll("music")
        (unrelated / "state.json").unlink()
        (unrelated / "log.jsonl").write_bytes(b"corrupt")
        for subject in (english, french):
            (subject / "progress.md").write_bytes(b"\xff")
        before = self.snapshot()

        report = self.run_recap("--subject", "french", "--subject", "english", "--subject", "french")
        self.assertEqual([subject["id"] for subject in report["subjects"]], ["french", "english"])
        self.assertEqual(self.snapshot(), before)
        self.recap("--subject", "missing", error="unknown subject: missing")
        self.run_recap(error="--subject")

    def test_requires_persistent_locator_even_with_legacy_environment(self):
        self.enroll("english")
        self.config.unlink()
        before = self.snapshot()
        self.recap(error="learning storage is unconfigured")
        self.assertEqual(self.snapshot(), before)

    def test_rejects_truncated_tampered_and_invalid_records_without_writes(self):
        subject = self.enroll("english")
        self.record("wrong", "incorrect", "2026-01-02T00:00:00Z", "chat:wrong")
        path = subject / "log.jsonl"
        original_log = path.read_bytes()
        original_state = (subject / "state.json").read_bytes()
        record = json.loads(original_log)
        tampered = {**record, "result": "independent"}
        malformed = {**record, "analyzed_words": 10}
        malformed["checksum"] = storage.json_checksum(malformed)
        cases = (
            (original_log[:-5], False, "committed log does not match"),
            (original_log.replace(b"incorrect", b"described"), False, "committed log does not match"),
            (original_log + b'{"event_id":', False, "invalid log record"),
            (json.dumps(tampered).encode() + b"\n", True, "invalid event checksum"),
            (json.dumps(malformed).encode() + b"\n", True, "requires a subject-level observed event"),
        )
        for raw, update_cursor, error in cases:
            with self.subTest(error=error):
                path.write_bytes(raw)
                (subject / "state.json").write_bytes(original_state)
                if update_cursor:
                    state = json.loads(original_state)
                    state["log_cursor"] = storage.log_cursor(raw, 1)
                    storage.write_subject_state(subject, state)
                before = self.snapshot()
                self.recap("--from", "2026-01-03T00:00:00Z", error=error)
                self.assertEqual(self.snapshot(), before)

    def test_reads_migrated_ratings_as_legacy_and_never_normalizes(self):
        fixtures = json.loads((ROOT / "tests/fixtures/migrated_stores.json").read_text())
        for revision, files in fixtures.items():
            with self.subTest(revision=revision):
                for name, contents in files.items():
                    path = self.store / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(contents.encode())
                if not self.config.exists():
                    storage.publish_store(self.store, self.config, [], attach=True)
                before = self.snapshot()
                report = self.run_recap("--subject", "go", "--to", "2026-10-04T00:00:00Z")["subjects"][0]
                self.assertEqual(report["period_results"]["independent"], 0)
                self.assertEqual(report["period_legacy_ratings"], {"good": 1})
                self.assertEqual(report["current_targets"][0]["stage"], "Understood")
                self.assertEqual(report["current_targets"][0]["stage_basis"], "legacy_rating")
                self.assertEqual(self.snapshot(), before)

                path = self.store / "subjects/go/log.jsonl"
                original = path.read_bytes()
                state_path = path.parent / "state.json"
                original_state = state_path.read_bytes()
                state = json.loads(original_state)
                if "checksum" not in state:
                    state_path.write_bytes(original_state.replace(b'"Understood"', b'"Mastered"'))
                    before = self.snapshot()
                    self.run_recap("--subject", "go", "--to", "2026-10-04T00:00:00Z",
                                   error="legacy stage does not match the latest rating for goroutines")
                    self.assertEqual(self.snapshot(), before)
                    state_path.write_bytes(original_state)
                for raw, error in (
                    (original.replace(b'"rating": "good"', b'"rating": "maybe"'), "invalid rating"),
                    (original.replace(b'"next_stage": 0', b'"next_stage": 2'), "invalid transition"),
                ):
                    path.write_bytes(raw)
                    if "log_cursor" in state:
                        state["log_cursor"] = storage.log_cursor(raw, 1)
                        storage.write_subject_state(path.parent, state)
                    before = self.snapshot()
                    self.run_recap("--subject", "go", "--to", "2026-10-04T00:00:00Z", error=error)
                    self.assertEqual(self.snapshot(), before)

    def test_keeps_mixed_legacy_ratings_and_observed_practice_distinct(self):
        fixtures = json.loads((ROOT / "tests/fixtures/migrated_stores.json").read_text())
        for name, contents in fixtures["9da2588"].items():
            path = self.store / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(contents.encode())
        storage.publish_store(self.store, self.config, [], attach=True)
        at = "2026-10-02T10:00:00Z"
        evidence.record_evidence(self.config, "go", "goroutines", "practice", "independent",
                                 "Explained cancellation.", "chat:go", at=at)
        evidence.record_evidence(self.config, "go", None, "words", "observed",
                                 "Analyzed explanation.", "chat:go", at=at, analyzed_words=35)
        before = self.snapshot()

        report = self.run_recap("--subject", "go", "--to", "2026-10-04T00:00:00Z")["subjects"][0]
        self.assertEqual(report["period_results"]["independent"], 1)
        self.assertEqual(report["period_legacy_ratings"], {"good": 1})
        self.assertEqual(report["word_coverage"], {"status": "partial"})
        self.assertEqual(report["current_targets"][0]["stage"], "Practised")
        self.assertNotIn("stage_basis", report["current_targets"][0])
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
