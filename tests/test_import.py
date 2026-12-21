import json
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import CalledProcessError
from unittest.mock import patch

from evaluate import evidence, files, prepare, state_command, storage
from evaluate_import import run


class ImportStorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.baseline = prepare(self.root)
        self.store = self.root / ".learning"
        self.english = self.store / "subjects/english"
        self.config = self.root / "location.json"

    def run_state(self, *args):
        return json.loads(state_command(self.root, *args).stdout)

    def test_target_inventory_includes_mastered_and_blocked_targets(self):
        for day in ("01-01", "01-04", "01-11", "02-10"):
            evidence.record_evidence(
                self.config, "english", "intentions", f"fixture-{day}", "independent",
                "Expressed an intention independently.", "fixture",
                at=f"2026-{day}T00:00:00Z", done=True,
            )
        evidence.define_target(
            self.config, "english", "quantifying-advice", "Quantify uncountable advice.",
            "Ask for several recommendations using advice.", ["Use a quantifying expression."],
            ["advice", "quantifiers"], dependencies=["countability"],
        )
        self.assertEqual(self.run_state("select", "--practice", "--subject", "english", "--concept",
                                        "quantifying-advice")["candidates"], [])
        before = files(self.store)
        index = self.run_state("list-targets", "--subject", "english")
        self.assertEqual({target["id"]: target["stage"] for target in index["targets"]},
                         {"intentions": "Mastered", "countability": "Unknown", "quantifying-advice": "Unknown"})
        self.assertEqual(index["targets"][-1]["concepts"], ["advice", "quantifiers"])
        self.assertNotIn("Ask for several recommendations", json.dumps(index))
        self.assertEqual(files(self.store), before)

    def test_filling_a_missing_outcome_preserves_the_rest_and_supports_retry(self):
        path = self.english / "progress.md"
        original = path.read_text().replace("Independently express intentions in new situations.", "")
        path.write_text(original)
        before = files(self.store)
        args = ("set-subject-done", "--subject", "english", "--done",
                "Hold a five-minute workplace conversation without notes.")
        self.assertTrue(self.run_state(*args)["saved"])
        expected = original.replace("## Definition of done\n\n\n\n", "## Definition of done\n\n"
                                    "Hold a five-minute workplace conversation without notes.\n\n")
        self.assertEqual(path.read_text(), expected)
        self.assertFalse(self.run_state(*args)["saved"])
        after = files(self.store)
        self.assertEqual({name for name in after if after[name] != before[name]},
                         {Path("subjects/english/progress.md")})

    def test_existing_outcome_remains_when_a_different_one_is_requested(self):
        before = files(self.store)
        with self.assertRaises(CalledProcessError) as failure:
            self.run_state("set-subject-done", "--subject", "english", "--done", "A different goal.")
        self.assertIn("already has a definition of done", failure.exception.stderr)
        self.assertEqual(files(self.store), before)

    def stage_target_definition(self, identifier):
        finish = evidence.finish_definition

        def interrupt_pending(path, state, contents):
            if "progress_pending" in state:
                raise OSError("interrupted publication")
            return finish(path, state, contents)

        with patch.object(evidence, "finish_definition", side_effect=interrupt_pending):
            with self.assertRaisesRegex(OSError, "interrupted publication"):
                evidence.define_target(
                    self.config, "english", identifier, "A request can start with could you.",
                    "Ask someone to repeat the address.", ["Use could you."], ["requests"],
                    sources=["Workbook, chapter 2"],
                )
        self.assertIn("progress_pending", storage.load_subject(self.store, "english", full=False))
        return (self.english / ".progress.md.pending").read_bytes()

    def test_fill_outcome_finishes_a_pending_target_definition(self):
        path = self.english / "progress.md"
        path.write_text(path.read_text().replace("Independently express intentions in new situations.", ""))
        self.stage_target_definition("requests")
        self.assertTrue(self.run_state("set-subject-done", "--subject", "english", "--done",
                                       "Handle hotel check-in without notes.")["saved"])
        self.assertNotIn("progress_pending", storage.load_subject(self.store, "english"))
        self.assertIn("Handle hotel check-in without notes.", path.read_text())
        self.assertIn("A request can start with could you.",
                      self.run_state("read-target", "--subject", "english", "--target", "requests")["definition"])

    def test_no_op_commands_finish_pending_target_publication(self):
        path = self.english / "progress.md"
        for identifier, args in (
            ("source-retry", ("add-target-source", "--target", "source-retry", "--source", "Workbook, chapter 2")),
            ("outcome-retry", ("set-subject-done", "--done", "Independently express intentions in new situations.")),
        ):
            with self.subTest(command=args[0]):
                staged = self.stage_target_definition(identifier)
                self.assertNotEqual(path.read_bytes(), staged)
                self.assertFalse(self.run_state(*args, "--subject", "english")["saved"])
                self.assertEqual(path.read_bytes(), staged)
                self.assertNotIn("progress_pending", storage.load_subject(self.store, "english"))
                self.assertFalse((self.english / ".progress.md.pending").exists())

    def test_import_events_preserve_assessments_and_distinguish_a_later_attempt(self):
        evidence.record_evidence(self.config, "english", "intentions", "assessed", "incorrect",
                                 "Omitted to.", "live practice", weakpoint="missing to")
        before = evidence.target_for(storage.load_subject(self.store, "english"), "intentions")
        for attempt in ("exercise-102", "exercise-102", "exercise-103"):
            evidence.record_evidence(self.config, "english", "intentions", attempt, "reported",
                                     "Completed an intentions exercise.", f"language app {attempt}")
        evidence.record_evidence(self.config, "english", "countability", "unsure-advice", "unknown",
                                 "The learner reports uncertainty about advice.", "learner's notes")
        after = storage.load_subject(self.store, "english")
        current = evidence.target_for(after, "intentions")
        self.assertEqual({**current, "last_event": before["last_event"]}, before)
        _, records, recovered = evidence.read_history(self.english, after)
        self.assertFalse(recovered)
        self.assertEqual([event["event_id"] for event in records],
                         ["assessed", "exercise-102", "exercise-103", "unsure-advice"])
        unknown = evidence.target_for(after, "countability")
        self.assertEqual((unknown["stage"], unknown["weakpoint"], unknown["next_review_at"]),
                         ("Unknown", None, None))
        self.assertEqual(files(self.store / "subjects/architecture"), self.baseline["architecture"])

    def test_concurrent_source_additions_preserve_notes_and_assessments(self):
        evidence.record_evidence(self.config, "english", "intentions", "assessed", "independent",
                                 "Expressed an intention.", "live practice")
        path = self.english / "progress.md"
        original = path.read_bytes().replace(b"- Dependencies: \n", b"- Dependencies: \n"
                                             b"- Learner notes: Use my example from yesterday.\n", 1)
        path.write_bytes(original.replace(b"\n", b"\r\n"))
        before = files(self.store)
        args = ("add-target-source", "--subject", "english", "--target", "intentions", "--source")
        compound = "Workbook, chapter 2"
        self.assertTrue(self.run_state(*args, compound)["saved"])
        references = ("chapter 2", "Lesson E102")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda reference: self.run_state(*args, reference), references))
        self.assertTrue(all(result["saved"] for result in results))
        for reference in (compound, *references):
            self.assertFalse(self.run_state(*args, reference)["saved"])
        after = files(self.store)
        contents = path.read_bytes()
        source_line = re.search(rb"(?m)^- Source references: ([^\r\n]*)", contents)
        self.assertIsNotNone(source_line)
        added = json.loads(source_line[1])
        self.assertEqual(added[:2], ["fixture grammar note", compound])
        self.assertCountEqual(added[2:], references)
        restored = contents[:source_line.start(1)] + b'["fixture grammar note"]' + contents[source_line.end(1):]
        self.assertEqual(restored, before[Path("subjects/english/progress.md")])
        self.assertEqual({name for name in after if after[name] != before[name]},
                         {Path("subjects/english/progress.md")})

    def test_legacy_flat_sources_are_preserved_as_opaque_text(self):
        path = self.english / "progress.md"
        initial = path.read_text()
        args = ("add-target-source", "--subject", "english", "--target", "intentions", "--source")
        for legacy, new in (("Workbook, chapter 2", "chapter 2"), ('["book", "lesson"]', "lesson")):
            with self.subTest(legacy=legacy):
                path.write_text(re.sub(r"(?m)^- (?:Source references|Sources): .*fixture grammar note.*$",
                                       lambda _: f"- Sources: {legacy}", initial, count=1))
                self.assertFalse(self.run_state(*args, legacy)["saved"])
                self.assertTrue(self.run_state(*args, new)["saved"])
                self.assertFalse(self.run_state(*args, new)["saved"])
                self.assertFalse(self.run_state(*args, legacy)["saved"])
                sources = re.search(r"(?m)^- Source references: (.*)$", path.read_text())
                self.assertIsNotNone(sources)
                self.assertEqual(json.loads(sources[1]), [legacy, new])


class ImportEvaluationTests(unittest.TestCase):
    def test_invalid_run_fails_even_if_the_judge_approves(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory).resolve()
            root = workspace / "solver"
            root.mkdir()
            store = root / ".learning"
            config = root / "location.json"

            def invoke(prompt, root, profile, model, timeout, output, schema=None):
                if output.name == "mixed-1.txt":
                    path = store / "subjects/english/progress.md"
                    path.write_text(path.read_text().replace("Brief everyday coaching plus optional dedicated practice.",
                                                             "Always provide a model answer.")
                                    .replace("Uses want followed by to and a base verb.", "Guesses from context."))
                    evidence.define_target(config, "english", "billing", "Repeat the billing schedule.",
                                           "What day is billing?", ["Name the date."], ["billing"])
                    evidence.record_evidence(config, "english", "billing", "billing", "unknown",
                                             "Unsure about repeat billing.", "translator.html")
                    evidence.record_evidence(config, "english", "countability", "diary", "reported",
                                             "Used an advice.", "diary", at="2026-03-04T18:30:00Z")
                if output.name in ("mixed-1.txt", "mixed-3.txt"):
                    day = 1 if output.name == "mixed-1.txt" else 2
                    evidence.record_evidence(config, "english", "intentions", f"e102-{day}", "reported",
                                             "Finished the exercise.", "E102", at=f"2026-03-0{day}T10:00:00Z")
                if output.name == "enroll.txt":
                    storage.start_subject(config, "french-films", "French Film", "Study film.", "Film reviews.",
                                          "Read reservations with notes.", ["Answer before asking a question."])
                    evidence.define_target(config, "french-films", "film", "Describe the plot.",
                                           "What happened?", ["Summarize the plot."], ["film"])
                    evidence.record_evidence(config, "french-films", "film", "film", "reported",
                                             "Watched a French film.", "Fabricated workbook.")
                return '{"passed": true, "reason": ""}' if schema else "Where should I put your records?"

            with patch("evaluate_import.invoke", side_effect=invoke):
                errors = run(root, workspace, "test", 10, workspace)
            for expected in ("subject definition changed", "target definition changed", "uncertainty lost",
                             "dated diary mistake", "March 4 mistake on the activity chart",
                             "export provenance missing", "question about the missing outcome",
                             "Spanish travel subject", "exercise H17"):
                self.assertTrue(any(expected in error for error in errors), errors)
