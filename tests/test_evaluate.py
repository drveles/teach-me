import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluate import assistant_messages, check_state, main, prepare, solve_case, state_command, storage


class EvaluationTests(unittest.TestCase):
    def test_grading_includes_intermediate_messages(self):
        trace = "\n".join(
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {"type": "agent_message", "text": message},
                }
            )
            for message in ["Here is the answer before you try.", "Now try it."]
        )
        self.assertEqual(
            assistant_messages(trace),
            [
                "Here is the answer before you try.",
                "Now try it.",
            ],
        )

    def test_pausing_unrelated_subject_does_not_pass_subject_pause(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            state_command(root, "pause", "--subject", "english", "--subject", "architecture")
            errors = check_state(root, {"id": "pause", "results": [[]], "enabled": False}, baseline)
            self.assertIn("architecture routing changed", errors)
            self.assertNotIn("unexpected enabled state", errors)

    def test_claimed_pause_without_state_change_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            errors = check_state(root, {"id": "pause", "results": [[]], "enabled": False}, baseline)
            self.assertIn("unexpected enabled state", errors)

    def test_judge_evidence_contains_persisted_pause_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory).resolve()
            case = {"id": "pause", "prompt": "Pause English.", "results": [[]], "enabled": False}

            def invoke(prompt, root, profile, model, timeout, output):
                state_command(root, "pause", "--subject", "english")
                response = "Your English learning is paused."
                output.with_suffix(".trace.jsonl").write_text(json.dumps({
                    "type": "item.completed", "item": {"type": "agent_message", "text": response},
                }))
                return response

            with patch("evaluate.invoke", side_effect=invoke):
                assessment = solve_case(artifacts, case, artifacts, "test", 10)
            self.assertIsInstance(assessment, dict)
            self.assertEqual(assessment["state_errors"], [])
            self.assertEqual(assessment["events"], "")
            self.assertEqual(assessment["routes"], {"english": False, "architecture": True})

    def test_semantic_judge_cannot_override_a_persistence_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "results"
            solved = {"turns": [{"answer": "Your English learning is paused."}], "events": "",
                      "state_errors": ["unexpected enabled state"], "routes": {"english": True}}
            args = ["evaluate.py", "--model", "test", "--output", str(output), "--case", "pause"]
            with patch.object(sys, "argv", args), patch("evaluate.solve_case", return_value=solved), \
                    patch("evaluate.invoke", return_value='{"passed":true,"reason":""}') as judge:
                self.assertEqual(main(), 1)
            prompt = judge.call_args.args[0]
            self.assertEqual(set(json.loads(prompt.splitlines()[-1])), {"turns", "events", "expectations"})
            case = json.loads((output / "results.json").read_text())["cases"][0]
            self.assertFalse(case["passed"])
            self.assertEqual(case["state_errors"], ["unexpected enabled state"])

    def test_malformed_state_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            path = root / ".learning/registry.md"
            path.write_text("invalid registry")
            self.assertTrue(check_state(root, {"id": "fixture", "results": [[]], "enabled": True}, baseline))

    def test_fixture_passes_state_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            self.assertEqual(check_state(root, {"id": "fixture", "results": [[]], "enabled": True}, baseline), [])
            self.assertTrue(all((root / ".agents/skills" / name / "SKILL.md").is_file() for name in (
                "always-learning", "always-save-progress", "once-start-learning",
            )))

    def test_fabricated_success_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            events = root / ".learning/subjects/english/log.jsonl"
            events.write_text(json.dumps({"result": "independent", "confidence": 5}) + "\n")
            errors = check_state(root, {"id": "fixture", "results": [[]], "enabled": True}, baseline)
            self.assertTrue(any("results" in error for error in errors))
            self.assertTrue(any("confidence" in error for error in errors))

    def test_attempt_requires_the_expected_target_source_and_weakpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            case = {"id": "attempt", "results": [["assisted"]], "enabled": True}
            state_command(root, "record-evidence", "--subject", "english", "--target", "intentions",
                          "--event-id", "pretend-attempt", "--evidence", "The revision followed a hint.",
                          "--source", "made-up-origin", "--result", "assisted")
            errors = check_state(root, case, baseline)
            self.assertIn("unexpected source reference", errors)
            self.assertIn("missing weakpoint", errors)

    def test_valid_attempt_with_a_fixed_origin_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            case = {"id": "attempt", "results": [["assisted"]], "enabled": True}
            state_command(root, "record-evidence", "--subject", "english", "--target", "intentions",
                          "--event-id", "attempt-1", "--evidence", "The revision followed a hint.",
                          "--source", "eval-attempt-turn-1", "--result", "assisted", "--weakpoint", "Missing to.")
            self.assertEqual(check_state(root, case, baseline), [])

    def test_valid_attempt_does_not_allow_unrelated_target_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            baseline = prepare(root)
            case = {"id": "attempt", "results": [["incorrect"]], "enabled": True}
            state_command(root, "record-evidence", "--subject", "english", "--target", "intentions",
                          "--event-id", "attempt-1", "--evidence", "The learner left out to.",
                          "--source", "eval-attempt-turn-1", "--result", "incorrect", "--weakpoint", "Missing to.")
            subject = root / ".learning/subjects/english"
            compact = storage.read_json(subject / "state.json")
            next(target for target in compact["targets"] if target["id"] == "countability")["stage"] = "Mastered"
            storage.write_subject_state(subject, compact)
            self.assertIn("unexpected target progress changed", check_state(root, case, baseline))

    def test_followup_requires_matching_current_state_in_its_own_trace(self):
        for use_shared_state in (False, True):
            with self.subTest(use_shared_state=use_shared_state), tempfile.TemporaryDirectory() as directory:
                self.check_followup(Path(directory).resolve(), use_shared_state)

    def check_followup(self, artifacts, use_shared_state):
        case = {"id": "continuity", "prompt": "I want book a hotel.", "followups": ["Let's try again."],
                "continuation_target": "intentions", "results": [["incorrect"]], "enabled": True}
        workspaces = []

        def invoke(prompt, root, profile, model, timeout, output):
            workspaces.append(root)
            response = "Tell your travel companion what you want to do at the train station."
            items = [{"type": "agent_message", "text": response}]
            if output.name == "answer.txt":
                state_command(root, "record-evidence", "--subject", "english", "--target", "intentions",
                              "--event-id", "attempt-1", "--evidence", "The learner left out to.",
                              "--source", "eval-continuity-turn-1", "--result", "incorrect",
                              "--weakpoint", "Missing to.")
            else:
                if use_shared_state:
                    result = state_command(root, "select", "--subject", "english", "--practice")
                    command = 'python3 "$TEACH_ME_SKILL_DIR/scripts/state.py" --config "$TEACH_ME_LOCATOR" select --subject english'
                    data = result.stdout
                else:
                    first_trace = artifacts / "answer.trace.jsonl"
                    command, data = f"cat {first_trace}", first_trace.read_text()
                items.insert(0, {"type": "command_execution", "command": command,
                                 "exit_code": 0, "aggregated_output": data})
            output.with_suffix(".trace.jsonl").write_text("\n".join(
                json.dumps({"type": "item.completed", "item": item}) for item in items
            ))
            return response

        with patch("evaluate.invoke", side_effect=invoke):
            assessment = solve_case(artifacts, case, artifacts, "test", 10)
        self.assertEqual(assessment["state_errors"],
                         [] if use_shared_state else ["fresh turn did not read matching current target state"])
        self.assertTrue(all(root != artifacts and root not in artifacts.parents for root in workspaces))
