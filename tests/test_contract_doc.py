"""docs/DATA_CONTRACTS.md against the built files: a key the document never mentions is a contract nobody wrote."""

import json
import re
import unittest

from pipeline.core.paths import ROOT, WEB_DATA

DOC = ROOT / "docs" / "DATA_CONTRACTS.md"
ALSO = {"lenses2.json": ("lenses.json",)}  # a file's keys may be described in another file's section as well
UNDOCUMENTED = {"build.json"}  # written by the stamp for one checkout; described in "Text in two languages"


def sections(text: str) -> dict[str, str]:
    """File name → the text under every heading that names it, up to the next heading of the same or a higher level."""
    out: dict[str, str] = {}
    lines = text.splitlines()
    for k, line in enumerate(lines):
        m = re.match(r"^(#{2,4}) .*?(\w+\.json)", line)
        if not m:
            continue
        level = len(m.group(1))
        end = next((j for j in range(k + 1, len(lines))
                    if re.match(r"^#{2,4} ", lines[j]) and len(lines[j].split()[0]) <= level), len(lines))
        out[m.group(2)] = out.get(m.group(2), "") + "\n".join(lines[k:end])
    return out


def top_keys(doc) -> set[str]:
    """Top-level keys of an object, or the keys of the rows of a list of objects."""
    if isinstance(doc, dict):
        return set(doc)
    return {key for row in doc if isinstance(row, dict) for key in row}


def mentioned(key: str, text: str) -> bool:
    return re.search(rf'["`]{re.escape(key)}["`*]|\b{re.escape(key)}\b', text) is not None


class ContractDocTest(unittest.TestCase):
    def test_every_top_level_key_of_every_data_file_is_in_its_section(self):
        files = sorted(p for p in WEB_DATA.glob("*.json") if p.name not in UNDOCUMENTED)
        if not files:
            self.skipTest("web/data is not built")
        by_file = sections(DOC.read_text(encoding="utf-8"))
        missing = []
        for path in files:
            self.assertIn(path.name, by_file, f"{path.name} has no section in docs/DATA_CONTRACTS.md")
            text = by_file[path.name] + "".join(by_file[name] for name in ALSO.get(path.name, ()))
            missing += [f"{path.name}: {key}" for key in sorted(top_keys(json.loads(path.read_text())))
                        if not mentioned(key, text)]
        self.assertEqual(missing, [], "keys in web/data that docs/DATA_CONTRACTS.md does not describe")

    def test_a_key_is_found_in_code_spans_and_json_examples_only_as_a_whole_word(self):
        self.assertTrue(mentioned("cell", 'the `cell` of a city'))
        self.assertTrue(mentioned("cell", '"cell": 5522,'))
        self.assertFalse(mentioned("cell", "cells and excellent"))
        self.assertEqual(set(sections("## a.json\nx\n### b.json (lazy)\ny\n## c\nz")), {"a.json", "b.json"})
        self.assertIn("y", sections("## a.json\nx\n### b.json (lazy)\ny\n## c\nz")["a.json"])


if __name__ == "__main__":
    unittest.main()
