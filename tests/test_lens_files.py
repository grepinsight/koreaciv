"""The built lens files as the interface reads them: what each lens says about itself."""

import json
import re
import unittest

from pipeline.build import lenses
from pipeline.core.paths import ROOT, WEB_DATA

# Lenses whose value is counted or measured on the hex itself; every other lens spreads 시군구 figures.
HEX_LENSES = {"density", "elderly", "extinction_risk", "forest", "farmland", "developed", "subway_distance",
              "academies", "cafes", "chicken", "convenience", "clinics"}
# The Korean rate unit is a phrase the starting-points strip puts before a place name (web/js/i18n/start.js
# `shops`), so it stays until that sentence stops reading the unit.
PHRASE_UNITS_KO = {"주민 1,000명당"}
EXPLAINS_KO = re.compile("까지|대비|가운데|[(]|뺀|마다")


class BuiltLensFilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.problems = lenses.load(WEB_DATA)
        if cls.doc is None:
            raise unittest.SkipTest("web/data is not built")
        cls.by_id = {l["id"]: l for l in cls.doc["lenses"]}

    def test_the_index_and_every_part_read_back_without_a_problem(self):
        self.assertEqual(self.problems, [])
        index = json.loads((WEB_DATA / lenses.INDEX).read_text())
        self.assertEqual([l["file"] for l in index["lenses"]], [f"lenses/{l['id']}.json" for l in index["lenses"]])
        self.assertFalse(any("values" in l for l in index["lenses"]))
        self.assertFalse((WEB_DATA / "lenses.json").exists(), "the one-file form is no longer written")

    def test_basis_says_whose_figure_a_hex_shows(self):
        self.assertEqual({i for i, l in self.by_id.items() if l["basis"] == "hex"}, HEX_LENSES & set(self.by_id))
        for lens in self.by_id.values():
            if lens["basis"] == "county":
                self.assertLessEqual(lens["coverage"]["units"], lens["coverage"]["of"], lens["id"])

    def test_a_lens_names_its_own_drawing_where_the_front_end_has_one(self):
        drawn = set(re.findall(r"^\s*'(l-[a-z0-9_-]+)':", (ROOT / "web" / "js" / "icons.js").read_text(encoding="utf-8"), re.M))
        for lens in self.by_id.values():
            self.assertIn(lens["icon"], drawn, f"{lens['id']}: no drawing called {lens['icon']}")
            if f"l-{lens['id']}" in drawn:
                self.assertEqual(lens["icon"], f"l-{lens['id']}", "a lens with its own drawing borrows no other")

    def test_a_unit_printed_after_a_number_is_a_unit_not_an_explanation(self):
        """The interface writes "<number> <unit>" for int and float values. A share's unit ("of residents") is a
        line of its own in the legend and is not held to this."""
        fields = json.loads((WEB_DATA / "counties.json").read_text())["fields"]
        after_number = [("lens " + l["id"], l["unit"]) for l in self.by_id.values() if l["format"] in ("int", "float")]
        after_number += [("column " + f["key"], f["unit"]) for f in fields if f["format"] in ("int", "float") and f["unit"]]
        self.assertGreater(len(after_number), 20)
        for what, unit in after_number:
            self.assertLessEqual(len(unit["en"]), 30, f"{what}: {unit['en']}")
            self.assertNotRegex(unit["en"], r"\b(to|in) the\b", what)
            if unit["ko"] in PHRASE_UNITS_KO:
                continue
            self.assertLessEqual(len(unit["ko"]), 8, f"{what}: {unit['ko']}")
            self.assertNotRegex(unit["ko"], EXPLAINS_KO, what)


if __name__ == "__main__":
    unittest.main()
