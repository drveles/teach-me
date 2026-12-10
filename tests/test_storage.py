import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "always-learning" / "scripts" / "state.py"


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
            self.assertEqual(json.loads((path / "state.json").read_text()), {
                "schema_version": 1, "targets": [],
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

    def test_migration_accepts_unreviewed_item_without_optional_rating(self):
        legacy = self.legacy_store()
        mastery = legacy / "subjects" / "go" / "mastery.json"
        old = json.loads(mastery.read_text())
        del old["items"][1]["last_rating"]
        mastery.write_text(json.dumps(old))
        self.run_cli("migrate", "--from", str(legacy), "--to", str(self.root))
        state = self.root / "subjects" / "go" / "state.json"
        self.assertEqual(json.loads(state.read_text())["targets"][1]["stage"], "Unknown")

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
