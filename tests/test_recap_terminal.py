import sys
import unittest
from collections import Counter
from datetime import date
from pathlib import Path

from test_recap_render import report


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/once-show-my-recap/scripts"))

import terminal
import render


def recap_view():
    return render.build_view(report(), today=date(2026, 12, 21))


class TileGridTests(unittest.TestCase):
    def test_exact_grid_uses_smallest_side_and_adjacent_blocks(self):
        grid, approximate = terminal.tile_grid([4, 4, 4, 4, 0], 10)
        self.assertFalse(approximate)
        self.assertEqual(len(grid), 2)
        self.assertEqual({value for row in grid for value in row}, {0, 1, 2, 3})
        grid, approximate = terminal.tile_grid([3, 3, 3, 3, 4], 10)
        self.assertFalse(approximate)
        self.assertEqual(len(grid), 4)
        self.assertEqual(Counter(value for row in grid for value in row), {0: 3, 1: 3, 2: 3, 3: 3, 4: 4})
        self.assertTrue(all(len(row) == 4 and len(set(row)) > 1 for row in grid))

    def test_largest_remainders_use_result_order_for_ties(self):
        grid, approximate = terminal.tile_grid([143, 1, 0, 1, 1], 11)
        self.assertTrue(approximate)
        self.assertEqual(len(grid), 11)
        self.assertEqual(Counter(value for row in grid for value in row), {0: 118, 1: 1, 3: 1, 4: 1})
        grid, approximate = terminal.tile_grid([1, 1, 1, 1, 1], 2)
        self.assertTrue(approximate)
        self.assertEqual(sorted(value for row in grid for value in row), [0, 1, 2, 3])
        self.assertEqual(terminal.tile_grid([0] * 5, 10), ([], False))

    def test_rare_outcomes_stay_visible_in_a_constrained_grid(self):
        grid, approximate = terminal.tile_grid([148, 1, 0, 1, 1], 6)
        self.assertTrue(approximate)
        self.assertEqual(Counter(value for row in grid for value in row), {0: 33, 1: 1, 3: 1, 4: 1})


class TerminalRecapTests(unittest.TestCase):
    def test_activity_columns_are_continuous_for_every_outcome_and_mixed_days(self):
        counts = [[5 if i == outcome else 0 for i in range(5)] for outcome in range(5)]
        counts.append([1, 1, 1, 1, 1])
        days = [(f"2026-01-{i:02}", row) for i, row in enumerate(counts, 1)]
        rows = list(terminal.history(days, 8, "day", 27))
        for line, fill in zip(rows[-7:-2], reversed("█▓░▒⢁")):
            self.assertEqual(line.split("│")[1], "███ ▓▓▓ ░░░ ▒▒▒ ⢁⢁⢁ " + fill * 3)

    def test_history_distinguishes_small_differences_on_the_same_scale(self):
        days = [(f"2026-01-{i:02}", [count, 0, 0, 0, 0])
                for i, count in enumerate((0, 1, 2, 8, 9, 64), 1)]
        rows = list(terminal.history(days, 64, "day", 28))
        self.assertEqual(rows[-3].split("│")[1], "    ▁▁▁ ▂▂▂ ███ ███ ███")
        self.assertEqual(rows[-4].split("│")[1], "                ▁▁▁ ███")

    def test_approved_week_has_all_dates_bordered_tiles_and_horizontal_target_path(self):
        view = recap_view()
        subject = view["subjects"][0]
        rows = [[1, 1, 0, 1, 1], [3, 0, 1, 2, 1], [1, 1, 0, 0, 1], [2, 2, 1, 2, 1],
                [2, 1, 1, 1, 1], [1, 1, 0, 1, 2], [2, 1, 1, 2, 1]]
        subject["buckets"] = [(f"2026-12-{day}", row) for day, row in enumerate(rows, 14)]
        subject["counts"] = [sum(counts) for counts in zip(*rows)]
        view.update(scale=8, period="2026-12-14 – 2026-12-20 · UTC")
        for width in (61, 72, 100):
            with self.subTest(width=width):
                chart = terminal.render(view, width)
                self.assertTrue(all(terminal.display_width(line) <= width for line in chart.splitlines()))
                history, rest = chart.split("Activity mix")
                mix, path = rest.split("Target path")
                self.assertEqual(history.strip().splitlines()[-1].split(), list(map(str, range(14, 21))))
                self.assertNotIn("approx", mix)
                grid = [line for line in mix.splitlines() if line.startswith("│")]
                self.assertEqual(len(grid), 20)
                cells = [cell for line in grid for cell in line.split("│")[1:21]]
                self.assertTrue(all(len(set(cell)) == 1 for cell in cells))
                self.assertEqual(Counter(cell[0] for cell in cells), dict(zip("█▓░▒⢁", [120, 70, 40, 90, 80])))
                self.assertEqual(mix.count("┼"), 19 * 19)
                self.assertRegex(path, r"⢁.*─+.*▒.*─+.*□")
                self.assertRegex(path, "Articles +Past tense +Conditionals")

    def test_axis_uses_bucket_dates_across_years(self):
        for unit, dates, labels in (
            ("week", ["2026-12-21", "2026-12-28", "2027-01-04"], ["21 Dec", "28 Dec", "04 Jan"]),
            ("month", ["2026-12-01", "2027-01-01", "2027-02-01"], ["Dec 26", "Jan 27", "Feb 27"]),
        ):
            buckets = [(day, [1, 0, 0, 0, 0]) for day in dates]
            row = list(terminal.history(buckets, 1, unit, 72))[-1]
            for label in labels:
                self.assertIn(label, row)

    def test_terminal_uses_all_calendar_columns_and_reuses_outcome_fills(self):
        view = recap_view()
        output = terminal.render(view, 74)
        self.assertIn("21 Nov", output)
        self.assertIn("21 Dec", output)
        self.assertIn("146", output)
        self.assertIn("143", output)
        self.assertIn("approx", output.lower())
        self.assertIn("Today", output)
        self.assertNotIn("Use <did>", output)
        self.assertNotIn("4.71", output)
        self.assertNotIn("```", output)
        lines = output.splitlines()
        baseline = next(line for line in lines if "└" in line)
        self.assertEqual(len(baseline.split("└")[1]), 31 * 2)
        grid = [line for line in lines if line.startswith("│")]
        self.assertEqual(len(grid[0].split("│")) - 2, len(grid))
        self.assertIn("█ Incorrect", output)
        self.assertIn("█", output.split("└")[0])
        self.assertRegex(output, r"Done +Recent practice +Suggested next")
        self.assertRegex(output, r"⢁.*─+.*▒.*─+.*□")

    def test_text_rows_preserve_exact_dates_and_include_current_path(self):
        output = terminal.render_text(recap_view())
        self.assertRegex(output, r"2026-12-14\s*\|\s*36\s*\|\s*0\s*\|\s*0\s*\|\s*1\s*\|\s*0")
        self.assertNotIn("2026-12-11", output)
        self.assertIn("Conditionals", output)
        self.assertIn("Today", output)
        self.assertIn("4.71", terminal.render_text(recap_view(), details=True))

    def test_narrow_output_wraps_months_without_dropping_data_or_changing_scale(self):
        view = recap_view()
        view["unit"] = "month"
        item = view["subjects"][0]
        item["title"] = "日本語" * 22
        item["buckets"] = [(f"{2023 + i // 12}-{i % 12 + 1:02d}-01", [1, 0, 0, 0, 0]) for i in range(37)]
        item["counts"] = [37, 0, 0, 0, 0]
        view["subjects"].append({**item, "title": "French", "enabled": False, "reviews": {}})
        output = terminal.render(view, 34, details=True)
        self.assertTrue(all(terminal.display_width(line) <= 34 for line in output.splitlines()))
        self.assertIn("Use <did>", output)
        self.assertIn("paused", output.lower())
        self.assertIn("2026-01-01", output)
        self.assertIn("2023-01-01", output)
        self.assertGreaterEqual(output.count("40 │"), 6)
        self.assertEqual(output.count("Asia/Manila"), 1)

    def test_terminal_escapes_control_sequences_and_reports_exact_active_day_totals(self):
        view = recap_view()
        view["subjects"][0]["title"] = "\x1b[31m```\n[link](fake)"
        terminal_output = terminal.render(view, 74, details=True)
        self.assertNotIn("\x1b", terminal_output)
        self.assertNotIn("```", terminal_output)
        self.assertIn("2026-12-14 · 37", terminal_output)
        self.assertEqual(terminal_output.count("2026-12-21 00:30"), 1)
        self.assertNotIn("[link](fake)", terminal.render_text(view))
        with self.assertRaises(ValueError):
            terminal.render(view, 0)

    def test_empty_history_shows_reason_and_current_path(self):
        view = recap_view()
        view["unit"] = None
        view["subjects"][0].update(buckets=[], counts=[0] * 5, empty="Only ungraded observations")
        output = terminal.render(view, 40)
        self.assertIn("Only ungraded observations", output)
        self.assertIn("Past tense", output)
        self.assertLess(output.index("Recorded activity"), output.index("Activity mix"))
        self.assertLess(output.index("Activity mix"), output.index("Target path"))
        self.assertNotIn("approx", output.lower())


if __name__ == "__main__":
    unittest.main()
