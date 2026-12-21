import json
import os
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path


RENDER = Path(__file__).resolve().parents[1] / "skills/once-show-my-recap/scripts/render.py"
sys.path.insert(0, str(RENDER.parent))

import render


def report():
    start = date(2026, 11, 21)
    dates = [(start + timedelta(days=index)).isoformat() for index in range(31)]
    empty = dict.fromkeys(("incorrect", "assisted", "understood", "independent", "applied"), 0)
    rows = [empty.copy() for _ in dates]
    for index, count in zip((23, 24, 25, 26, 27, 30), (36, 24, 30, 33, 14, 6)):
        rows[index]["incorrect"] = count
    rows[23]["independent"] = rows[25]["applied"] = rows[27]["assisted"] = 1
    totals = {key: sum(row[key] for row in rows) for key in empty}
    return {
        "period": {"from": "2026-11-21T04:36:00Z", "to": "2026-12-21T04:36:00Z"},
        "chart": {"unit": "day", "timezone": "Asia/Manila", "calendar_days": 31, "bucket_starts": dates},
        "subjects": [{
            "id": "english", "title": "Work <English>", "enabled": True,
            "activity_buckets": rows, "period_results": dict(totals, reported=1, unknown=0, observed=0),
            "period_legacy_ratings": {}, "word_coverage": {"status": "partial"},
            "current_targets": [
                {"id": "articles", "stage": "Mastered", "weakpoint": None, "next_review_at": None},
                {"id": "past-tense", "stage": "Practised", "weakpoint": "Use <did> & a base verb",
                 "next_review_at": "2026-12-20T16:30:00Z"},
                {"id": "conditionals", "stage": "Understood", "weakpoint": None, "next_review_at": None,
                 "stage_basis": "legacy_rating"},
            ],
            "target_path": {"done": "articles", "recent_practice": "past-tense", "suggested_next": "conditionals"},
        }],
    }


class RecapRenderTests(unittest.TestCase):
    def test_default_and_cli_draw_native_charts_without_capability_hints(self):
        def display(*args):
            return subprocess.run([sys.executable, str(RENDER), *args], input=json.dumps(report()),
                                  capture_output=True, text=True, check=True).stdout

        fallback = display()
        self.assertEqual(fallback, display("cli"))
        self.assertIn("40 │", fallback)
        self.assertIn("█", fallback.split("0 └")[0])
        self.assertIn("21 Nov", fallback)
        self.assertIn("21 Dec", fallback)
        self.assertIn("Target path", fallback)
        self.assertRegex(fallback, r"⢁.*─+.*▒.*─+.*□")
        self.assertIn("⢁ Applied", fallback)
        self.assertRegex(fallback, r"█ Incorrect +143")
        self.assertNotIn("| Date", fallback)
        self.assertIn("| Date", display("text"))
        self.assertTrue(display("ascii").isascii())

    def test_ascii_only_after_unicode_output_fails(self):
        data = json.dumps(report())
        output = subprocess.run([sys.executable, str(RENDER)], env={**os.environ, "PYTHONIOENCODING": "ascii"},
                                input=data, capture_output=True, text=True, check=True).stdout
        self.assertTrue(output.isascii())
        self.assertIn("40 |", output)
        self.assertIn("# Incorrect", output)
        self.assertIn("Target path", output)

    def test_narrow_ascii_keeps_grid_and_exact_details(self):
        output = subprocess.run([sys.executable, str(RENDER), "ascii", "--width", "20", "--details"],
                                input=json.dumps(report()), capture_output=True, text=True, check=True).stdout
        self.assertTrue(output.isascii())
        self.assertTrue(all(len(line) <= 20 for line in output.splitlines()))
        self.assertIn("+--+--+--+", output)
        self.assertIn("2026-12-14", output)
        self.assertIn("More details", output)

    def test_sparse_month_keeps_dates_and_all_outcomes_on_one_scale(self):
        data = report()
        view = render.build_view(data, today=date(2026, 12, 21))
        subject = view["subjects"][0]
        self.assertEqual(len(subject["buckets"]), 31)
        self.assertEqual([(day, sum(row)) for day, row in subject["buckets"] if any(row)],
                         [(f"2026-12-{day}", count) for day, count in
                          ((14, 37), (15, 24), (16, 31), (17, 33), (18, 15), (21, 6))])
        self.assertEqual(subject["counts"], [143, 1, 0, 1, 1])
        self.assertEqual(view["scale"], 40)
        self.assertEqual(subject["reviews"]["Today"][0][0], "Past tense")
        self.assertEqual([step[2] for step in subject["path"]], [4, 3, None])
        self.assertIn("4.71", " ".join(subject["details"]))
        self.assertIn("legacy", subject["targets"][2][1].lower())

    def test_explicit_focus_takes_precedence_and_legacy_is_unfilled(self):
        view = render.build_view(report(), focus={"english": "conditionals"})
        path = view["subjects"][0]["path"]
        self.assertEqual(path[1], ("Current", "Conditionals", None))
        self.assertEqual(path[2][1], "—")

    def test_sparse_multi_year_rate_stays_positive(self):
        data = report()
        data["chart"]["calendar_days"] = 731
        subject = data["subjects"][0]
        for row in subject["activity_buckets"]:
            row.update(dict.fromkeys(row, 0))
        subject["activity_buckets"][-1]["applied"] = 1
        subject["period_results"] = dict.fromkeys(subject["period_results"], 0)
        subject["period_results"]["applied"] = 1
        rate = render.build_view(data)["subjects"][0]["details"][0]
        self.assertGreater(float(rate.split()[0]), 0)

    def test_incomplete_or_disagreeing_buckets_fail_before_output(self):
        for field in ("activity_buckets", "period_results"):
            data = report()
            if field == "activity_buckets":
                data["subjects"][0][field].pop()
            else:
                data["subjects"][0][field]["assisted"] = 9
            with self.assertRaises(ValueError):
                render.build_view(data)

    def test_ui_reuses_neutral_fills_and_escapes_values(self):
        result = subprocess.run([sys.executable, str(RENDER), "ui"], input=json.dumps(report()),
                                capture_output=True, text=True, check=True)
        html = result.stdout
        self.assertIn("Work &lt;English&gt;", html)
        self.assertIn("Use &lt;did&gt; &amp; a base verb", html)
        self.assertIn("conic-gradient(", html)
        self.assertIn("More details", html)
        self.assertIn("2026-12-14", html)
        self.assertNotIn("--blue", html)
        self.assertNotIn("viz-series", html)
        self.assertNotIn("tablist", html)
        for color in ("#ffffff", "#080808", "#e7e7e7", "#2d2d2d"):
            self.assertIn(color, html)

    def test_empty_paused_subject_has_no_active_agenda_or_fake_pie(self):
        data = report()
        subject = data["subjects"][0]
        subject["enabled"] = False
        subject["activity_buckets"] = []
        subject["period_results"] = dict.fromkeys(subject["period_results"], 0)
        data["period"]["from"] = None
        data["chart"].update(unit=None, calendar_days=0, bucket_starts=[])
        view = render.build_view(data)
        self.assertFalse(view["subjects"][0]["reviews"])
        self.assertIn("2026-12-21", view["subjects"][0]["targets"][1][3])
        result = subprocess.run([sys.executable, str(RENDER), "ui"], input=json.dumps(data),
                                capture_output=True, text=True, check=True)
        self.assertIn("Paused", result.stdout)
        self.assertNotIn("conic-gradient(", result.stdout)
