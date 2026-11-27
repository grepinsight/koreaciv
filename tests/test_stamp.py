"""The build stamp: changelog parsing, the version line, and what git reports for a clean and a dirty tree."""

import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pipeline import stamp
from pipeline.core import fetch

CHANGELOG = """# Changelog

Format follows Keep a Changelog.

## [0.2.0]: 2026-12-01

### Added

- A new lens.
- A bullet that runs
  over two lines.

### 추가 (한국어)

- 새 렌즈.
- 두 줄에
  걸친 항목.

### Fixed

- A label.

## [0.1.0]: 2026-11-27

- First release, with no section heading.
"""


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=root, check=True,
                   capture_output=True)


class ChangelogTest(unittest.TestCase):
    def test_releases_come_out_newest_first_with_their_sections(self):
        releases = stamp.parse_changelog(CHANGELOG)
        self.assertEqual([(r["version"], r["date"]) for r in releases], [("0.2.0", "2026-12-01"), ("0.1.0", "2026-11-27")])
        self.assertEqual(releases[0]["sections"], [
            {"title": {"en": "Added", "ko": "추가"},
             "items": [{"en": "A new lens.", "ko": "새 렌즈."},
                       {"en": "A bullet that runs over two lines.", "ko": "두 줄에 걸친 항목."}]},
            {"title": {"en": "Fixed", "ko": "Fixed"}, "items": [{"en": "A label.", "ko": "A label."}]},
        ])
        self.assertEqual(releases[0]["untranslated"], 1)   # "Fixed" has no Korean section: English on both sides
        self.assertEqual(releases[1]["sections"], [
            {"title": None, "items": [{"en": "First release, with no section heading.",
                                       "ko": "First release, with no section heading."}]}])

    def test_a_korean_section_with_a_different_number_of_bullets_is_not_paired(self):
        text = "## [1.0.0]: 2026-12-01\n\n### Added\n\n- One.\n- Two.\n\n### 추가 (한국어)\n\n- 하나.\n"
        (section,) = stamp.parse_changelog(text)[0]["sections"]
        self.assertEqual(section["title"], {"en": "Added", "ko": "Added"})
        self.assertEqual([i["ko"] for i in section["items"]], ["One.", "Two."])

    def test_the_project_changelog_is_fully_rendered_in_korean(self):
        releases = stamp.parse_changelog((stamp.ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertTrue(releases)
        self.assertEqual([(r["version"], r["untranslated"]) for r in releases if r["untranslated"]], [])

    def test_text_without_a_release_heading_gives_nothing(self):
        self.assertEqual(stamp.parse_changelog("# Changelog\n\n- loose bullet\n"), [])

    def test_the_repo_changelog_leads_with_the_project_version(self):
        made = stamp.make_stamp()
        self.assertEqual(made["changelog"][0]["version"], made["version"])
        self.assertIn(f"koreaciv-pipeline/{made['version']} ", fetch.USER_AGENT, "requests name the version being built")
        self.assertTrue(all(s["items"] for r in made["changelog"] for s in r["sections"]))


class StampTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1.2.3"\n')
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        self.now = datetime(2026, 11, 27, 16, 5, tzinfo=timezone(timedelta(hours=9), "KST"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_outside_git_the_stamp_says_so(self):
        made = stamp.make_stamp(self.now, self.root)
        self.assertEqual((made["commit"], made["tag"], made["dirty"]), (None, None, False))
        self.assertEqual(made["label"], "demo 1.2.3, untagged, no git, built 2026-11-27 16:05 KST (UTC+09:00)")
        self.assertEqual(made["built_at"], "2026-11-27T16:05:00+09:00")

    def test_commit_tag_and_dirty_come_from_git(self):
        git(self.root, "init", "-q")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "first")
        clean = stamp.make_stamp(self.now, self.root)
        self.assertRegex(clean["commit"], r"^[0-9a-f]{7,}$")
        self.assertEqual((clean["tag"], clean["dirty"]), (None, False))
        self.assertIn(f"untagged, {clean['commit']}, built", clean["label"])

        git(self.root, "tag", "-a", "v1.2.3", "-m", "v1.2.3")
        self.assertEqual(stamp.make_stamp(self.now, self.root)["tag"], "v1.2.3")

        (self.root / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1.2.4"\n')
        dirty = stamp.make_stamp(self.now, self.root)
        self.assertTrue(dirty["dirty"])
        self.assertIn(f"demo 1.2.4, v1.2.3, {clean['commit']}+dirty, built", dirty["label"])


if __name__ == "__main__":
    unittest.main()
