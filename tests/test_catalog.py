"""The sources index: the catalogue's own rows, cut down to what the first screen reads."""

import json
import tempfile
import unittest
from pathlib import Path

from pipeline.build import catalog
from pipeline.core.paths import WEB_DATA

ROW = {"id": "a", "title": {"en": "A", "ko": "가"}, "publisher": "P", "homepage": "https://example.org", "license": {"en": "L", "ko": "L"},
       "description": {"en": "D", "ko": "설명"}, "used_for": [], "vintage": {"en": "2025", "ko": "2025년"}, "files": []}


class SourcesIndexTest(unittest.TestCase):
    def test_a_row_keeps_what_a_source_line_reads_and_nothing_else(self):
        self.assertEqual(catalog.index_of([ROW, {**ROW, "id": "b", "vintage": None}]),
                         [{"id": "a", "title": ROW["title"], "publisher": "P", "vintage": ROW["vintage"]},
                          {"id": "b", "title": ROW["title"], "publisher": "P", "vintage": None}])

    def test_check_fails_an_index_that_differs_from_the_catalogue(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            self.assertEqual(catalog.check(web)[0][0], "NOTE")
            (web / catalog.CATALOGUE).write_text(json.dumps([ROW]))
            (web / catalog.INDEX).write_text(json.dumps(catalog.index_of([ROW])))
            self.assertEqual(catalog.check(web)[0][0], "PASS")
            (web / catalog.INDEX).write_text(json.dumps(catalog.index_of([{**ROW, "publisher": "someone else"}])))
            self.assertEqual(catalog.check(web)[0][0], "FAIL")

    def test_the_built_index_is_a_fraction_of_the_catalogue(self):
        if not (WEB_DATA / catalog.INDEX).exists():
            self.skipTest("web/data is not built")
        self.assertEqual(catalog.check(WEB_DATA)[0][0], "PASS")
        self.assertLess((WEB_DATA / catalog.INDEX).stat().st_size * 4, (WEB_DATA / catalog.CATALOGUE).stat().st_size)


if __name__ == "__main__":
    unittest.main()
