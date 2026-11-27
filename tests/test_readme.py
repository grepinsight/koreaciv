"""README.md against the built data."""

import unittest

from pipeline.core.paths import WEB_DATA
from pipeline.dev import readme_tables


class ReadmeTest(unittest.TestCase):
    def test_the_counts_yields_lenses_and_sources_are_the_built_ones(self):
        if not (WEB_DATA / "sources.json").exists():
            self.skipTest("web/data is not built")
        held = readme_tables.in_readme(readme_tables.README.read_text(encoding="utf-8"))
        for name, block in readme_tables.blocks().items():
            self.assertEqual(held[name], block, f"README.md block '{name}' is stale: run `just readme`")

    def test_a_licence_is_shortened_to_its_name(self):
        short = readme_tables.short_licence
        self.assertEqual(short("Public domain (U.S. Government work)"), "Public domain (U.S. Government work)")
        self.assertEqual(short("ODbL 1.0. © OpenStreetMap contributors"), "ODbL 1.0")
        self.assertEqual(short("KOSIS terms of use (통계정보 이용지침, https://kosis.kr/x.do): free to use. More."),
                         "KOSIS terms of use (통계정보 이용지침, https://kosis.kr/x.do)")

    def test_rewriting_replaces_only_what_is_between_the_markers(self):
        text = "a\n<!-- built:counts -->\nold\n<!-- /built:counts -->\nb\n"
        self.assertEqual(readme_tables.rewrite(text, {"counts": "new"}),
                         "a\n<!-- built:counts -->\nnew\n<!-- /built:counts -->\nb\n")
        with self.assertRaisesRegex(ValueError, "built:counts"):
            readme_tables.rewrite("no markers", {"counts": "new"})


if __name__ == "__main__":
    unittest.main()
