"""The build stamp: web/data/build.json, written at the end of every build.

It carries what the app shows about itself and must never be typed by hand: the version (pyproject.toml), the
git tag, commit and whether the tree was dirty, the build time with its zone, and CHANGELOG.md parsed into
releases for the Almanac's Changelog page. The file is not tracked: it describes one checkout at one moment.
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from datetime import datetime
from pathlib import Path

from .core.paths import ROOT, WEB_DATA
from .core.store import atomic_write_text

FILE = "build.json"
_RELEASE = re.compile(r"^## \[(?P<version>[^\]]+)\](?::\s*(?P<date>\d{4}-\d{2}-\d{2}))?\s*$")
_SECTION = re.compile(r"^### (?P<title>.+?)\s*$")
_ITEM = re.compile(r"^[-*] (?P<text>.+)$")
KOREAN_MARK = "(한국어)"  # ends the heading of a section that renders the one before it in Korean


def _sections(text: str) -> list[dict]:
    """CHANGELOG.md → [{version, date, sections: [{title, items}]}] with plain strings, in file order."""
    releases: list[dict] = []
    items: list[str] | None = None
    for line in text.splitlines():
        if m := _RELEASE.match(line):
            releases.append({"version": m["version"], "date": m["date"], "sections": []})
            items = None
        elif not releases:
            continue
        elif m := _SECTION.match(line):
            items = []
            releases[-1]["sections"].append({"title": m["title"], "items": items})
        elif m := _ITEM.match(line):
            if items is None:
                items = []
                releases[-1]["sections"].append({"title": "", "items": items})
            items.append(m["text"].strip())
        elif line.startswith("  ") and line.strip() and items:
            items[-1] += " " + line.strip()
    return releases


def parse_changelog(text: str) -> list[dict]:
    """CHANGELOG.md → [{version, date, sections: [{title: {en, ko}, items: [{en, ko}]}]}], newest first.

    The file stays one English changelog. A section whose heading ends in `(한국어)` is the Korean rendering
    of the section just before it, bullet for bullet (`### Added` then `### 추가 (한국어)`); the two become one
    section. A section without one, or with a different number of bullets, keeps its English on both sides
    and is counted in the release's `untranslated`, so nothing is ever dropped. A bullet may run over several
    lines; lines before the first release heading are ignored.
    """
    releases = _sections(text)
    for release in releases:
        merged: list[dict] = []
        untranslated = 0
        for section in release["sections"]:
            title, items = section["title"], section["items"]
            if title.endswith(KOREAN_MARK) and merged and merged[-1]["korean"] is None:
                merged[-1]["korean"] = (title[: -len(KOREAN_MARK)].strip(), items)
            else:
                merged.append({"title": title, "items": items, "korean": None})
        release["sections"] = []
        for section in merged:
            ko_title, ko_items = section["korean"] or (None, [])
            paired = len(ko_items) == len(section["items"])
            untranslated += 0 if paired else len(section["items"])
            release["sections"].append({
                "title": {"en": section["title"], "ko": (ko_title if paired else None) or section["title"]}
                if section["title"] else None,
                "items": [{"en": en, "ko": ko_items[k] if paired else en} for k, en in enumerate(section["items"])],
            })
        release["untranslated"] = untranslated
    return releases


def _git(*args: str, root: Path = ROOT) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def git_state(root: Path = ROOT) -> dict:
    """{commit, dirty, tag}: the short SHA (None outside a git checkout), uncommitted changes to tracked or new
    files, and the tag that names this exact commit (None when it has none)."""
    commit = _git("rev-parse", "--short", "HEAD", root=root)
    status = _git("status", "--porcelain", root=root)
    tag = _git("describe", "--tags", "--exact-match", "HEAD", root=root) if commit else None
    return {"commit": commit, "dirty": bool(status), "tag": tag or None}


def label(stamp: dict) -> str:
    """One line for a footer: 'koreaciv 0.1.0, untagged, 1a2b3c4+dirty, built 2026-11-27 16:10 KST (UTC+09:00)'."""
    commit = (stamp["commit"] or "no git") + ("+dirty" if stamp["dirty"] else "")
    return f"{stamp['name']} {stamp['version']}, {stamp['tag'] or 'untagged'}, {commit}, built {stamp['built']}"


def make_stamp(now: datetime | None = None, root: Path = ROOT) -> dict:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    now = (now or datetime.now()).astimezone()
    offset = now.strftime("%z")
    stamp = {
        "name": project["name"], "version": project["version"], **git_state(root),
        "built_at": now.isoformat(timespec="seconds"),
        "built": f"{now:%Y-%m-%d %H:%M} {now.tzname()} (UTC{offset[:3]}:{offset[3:]})",
    }
    stamp["label"] = label(stamp)
    changelog = root / "CHANGELOG.md"
    stamp["changelog"] = parse_changelog(changelog.read_text(encoding="utf-8")) if changelog.exists() else []
    return stamp


def write_stamp() -> dict:
    stamp = make_stamp()
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    atomic_write_text(WEB_DATA / FILE, json.dumps(stamp, ensure_ascii=False, indent=1) + "\n")
    print(f"[stamp] {stamp['label']} ({len(stamp['changelog'])} releases in the changelog)")
    missing = sum(r["untranslated"] for r in stamp["changelog"])
    if missing:
        print(f"    ! {missing} changelog bullets have no Korean rendering: add a '### <제목> {KOREAN_MARK}' section")
    return stamp
