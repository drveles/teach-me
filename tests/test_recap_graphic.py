import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/once-show-my-recap/scripts"))

import graphic
from palette import DARK, LIGHT


def subject(counts):
    return {
        "title": "Listening & grammar <practice>", "enabled": True, "reviews": {},
        "buckets": [("2026-12-14", counts)], "counts": counts, "empty": "",
        "path": [("Done", "Articles", 4), ("Current", "Past tense", 3), ("Next", "Conditionals", None)],
    }


class GraphicTests(unittest.TestCase):
    def test_graphical_chat_pie_includes_only_nonzero_sectors(self):
        for counts, sectors in (([42, 0, 0, 0, 0], 1), ([40, 0, 1, 0, 1], 3)):
            with self.subTest(counts=counts):
                view = {"period": "Dec 14 · UTC", "unit": "day", "scale": 45, "subjects": [subject(counts)]}
                svg = ElementTree.fromstring(graphic.render(view, "light", round_mix=True))
                pie = svg.find(".//{*}g[@class='pie']")
                self.assertEqual(len(pie), sectors)
                self.assertTrue(pie[0].tag.endswith("circle" if sectors == 1 else "path"))
                self.assertIsNone(svg.find(".//{*}g[@class='tiles']"))

    def test_graphic_uses_the_same_palette_for_counts_tiles_and_targets(self):
        view = {"period": "Dec 14 · UTC", "unit": "day", "scale": 40,
                "subjects": [subject([12, 7, 4, 9, 8])]}
        for theme, colors in (("dark", DARK), ("light", LIGHT)):
            with self.subTest(theme=theme):
                svg = ElementTree.fromstring(graphic.render(view, theme))
                style = svg.find("{*}style").text
                self.assertIn(colors["paper"], style)
                for fill in colors["fills"]:
                    self.assertIn(fill, style)
                tiles = svg.findall(".//{*}g[@class='tiles']/{*}rect")
                self.assertEqual(len(tiles), 400)
                self.assertEqual(len({tile.get("x") for tile in tiles}), 20)
                self.assertEqual(len({tile.get("y") for tile in tiles}), 20)
                self.assertTrue(all(tile.get("width") == tile.get("height") for tile in tiles))
                self.assertGreaterEqual(int(tiles[0].get("width")), 8)
                legend = svg.findall(".//{*}g[@class='legend']/{*}rect")
                markers = svg.findall(".//{*}g[@class='timeline']/{*}rect")
                self.assertEqual([marker.get("class") for marker in markers[:2]],
                                 [legend[4].get("class"), legend[3].get("class")])
                self.assertEqual([sum(tile.get("class") == swatch.get("class") for tile in tiles)
                                  for swatch in legend], [120, 70, 40, 90, 80])

    def test_long_ranges_keep_empty_months_and_wrap_targets(self):
        active = subject([143, 1, 0, 1, 1])
        active["buckets"] = [(f"{2023 + i // 12}-{i % 12 + 1:02d}-01", [0] * 5) for i in range(49)]
        active["buckets"][-1] = ("2027-01-01", active["counts"])
        active["path"][1] = ("Recent practice", "A long target " * 12, 3)
        paused = subject([0] * 5)
        paused.update(title="Music", buckets=[], enabled=False, empty="No assessed activity")
        view = {"period": "2023–2027 · UTC", "unit": "month", "scale": 150, "subjects": [active, paused]}
        svg = ElementTree.fromstring(graphic.render(view, "auto"))
        self.assertIn("prefers-color-scheme", svg.find("{*}style").text)
        text = list(svg.itertext())
        self.assertIn(active["title"], text)
        self.assertEqual(text.count(view["period"]), 1)
        self.assertIn(paused["empty"], text)
        self.assertTrue(any("approx" in line.lower() for line in text))
        titles = [item.text for item in svg.findall(".//{*}title")]
        self.assertTrue(all(any(date in title for title in titles) for date, _ in active["buckets"]))
        self.assertEqual(len(svg.findall(".//{*}g[@class='tiles']")), 1)
        self.assertTrue(all(0 < float(line.get("y")) < int(svg.get("height")) for line in svg.findall(".//{*}text")))
