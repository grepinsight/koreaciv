"""The parts of README.md that are read off the built data: the counts, the yields, the lenses and the sources.

    uv run python -m pipeline.dev.readme_tables            # print the blocks
    uv run python -m pipeline.dev.readme_tables --write    # rewrite them in README.md

Each block sits in README.md between `<!-- built:<name> -->` and `<!-- /built:<name> -->`. A test compares the
README with these blocks, so a lens, a source or a count cannot change without the README following.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..core.paths import ROOT, WEB_DATA

README = ROOT / "README.md"


def _load(web_dir: Path, name: str):
    return json.loads((web_dir / name).read_text(encoding="utf-8"))


def short_licence(text: str) -> str:
    """The licence's name: its first sentence, without the explanation after a closing bracket and colon."""
    first = re.split(r"(?<![A-Z])\. ", text, maxsplit=1)[0]  # "U.S. Government" is not a sentence end
    return re.split(r"(?<=\)): ", first, maxsplit=1)[0].rstrip(".")


def counts(web_dir: Path) -> str:
    world, lenses = _load(web_dir, "world.json"), _load(web_dir, "lenses2.json")
    transit, flows = _load(web_dir, "transit.json"), _load(web_dir, "flows.json")
    infra, resources = _load(web_dir, "infrastructure.json"), _load(web_dir, "resources.json")
    rows = [
        ("Land hexes of South Korea (3 km radius)", sum(o >= 0 for o in world["owner"])),
        ("시도", len(world["states"])),
        ("시군구 units", len(world["counties"])),
        ("일반구 listed for search", len(world["general_gu"])),
        ("Cities", len(_load(web_dir, "cities.json"))),
        ("Named rivers of 30 km or more", len({r["name"] for r in world["rivers"]})),
        ("Lenses", len(lenses["lenses"])),
        ("Columns per 시군구 in the Explorer", len(_load(web_dir, "counties.json")["columns"])),
        ("Subway, light-rail and commuter lines", len(transit["lines"])),
        ("Stations", len(transit["stations"])),
        ("Stations with a ridership figure", sum(s["riders"] is not None for s in transit["stations"])),
        ("City pairs drawn as migration arcs", len(flows["flows"])),
        (f"People who moved in {flows['year']}", flows["totals"]["movers"]),
        ("Trade ports", len(infra["ports"])),
        ("Airports", len(infra["airports"])),
        ("Power plant sites", len(resources["items"])),
        ("Wonders", len(_load(web_dir, "wonders.json")["wonders"])),
        ("Data sources", len(_load(web_dir, "sources.json"))),
    ]
    return "\n".join(["| What | Count |", "|---|---|"] + [f"| {what} | {n:,} |" for what, n in rows])


def yields(web_dir: Path) -> str:
    nation = _load(web_dir, "nation.json")
    industries = nation["gdp_industries"]
    lines = ["| Yield | Value added by |", "|---|---|"]
    for y in nation["yields"]:
        parts = "; ".join(industries[k]["en"] for k in y["gdp_industries"]) or "every industry, plus net taxes on products: total GRDP"
        lines.append(f"| {y['label']['en']} | {parts} |")
    left = "; ".join(industries[k]["en"] for k in nation["yield_parts"]["unassigned"])
    lines.append(f"| under no yield | {left} |")
    return "\n".join(lines)


def lenses(web_dir: Path) -> str:
    doc = _load(web_dir, "lenses2.json")
    lines = [f"{len(doc['lenses'])} lenses in {len(doc['groups'])} groups:", "", "| Group | Lenses |", "|---|---|"]
    for g in doc["groups"]:
        names = ", ".join(lens["name"]["en"] for lens in doc["lenses"] if lens["group"] == g["id"])
        lines.append(f"| {g['name']['en']} | {names} |")
    return "\n".join(lines)


def sources(web_dir: Path) -> str:
    lines = ["| Used for | Dataset | Publisher | Licence |", "|---|---|---|---|"]
    for s in _load(web_dir, "sources.json"):
        used = "; ".join(u["en"] for u in s["used_for"])
        cells = (used, s["title"]["en"], s["publisher"], short_licence(s["license"]["en"]))
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    return "\n".join(lines)


BLOCKS = {"counts": counts, "yields": yields, "lenses": lenses, "sources": sources}


def blocks(web_dir: Path = WEB_DATA) -> dict[str, str]:
    return {name: make(web_dir) for name, make in BLOCKS.items()}


def _pattern(name: str) -> re.Pattern:
    return re.compile(rf"(<!-- built:{name} -->\n)(.*?)(\n<!-- /built:{name} -->)", re.S)


def in_readme(text: str) -> dict[str, str | None]:
    """Block name → what README.md holds between its markers (None when the markers are missing)."""
    return {name: (m.group(2) if (m := _pattern(name).search(text)) else None) for name in BLOCKS}


def rewrite(text: str, built: dict[str, str]) -> str:
    for name, block in built.items():
        text, n = _pattern(name).subn(lambda m, block=block: m.group(1) + block + m.group(3), text)
        if n != 1:
            raise ValueError(f"README.md needs exactly one '<!-- built:{name} -->' block, found {n}")
    return text


def main() -> None:
    built = blocks()
    if "--write" in sys.argv[1:]:
        README.write_text(rewrite(README.read_text(encoding="utf-8"), built), encoding="utf-8")
        print(f"README.md: {len(built)} blocks rewritten from {WEB_DATA}")
        return
    for name, block in built.items():
        print(f"<!-- built:{name} -->\n{block}\n<!-- /built:{name} -->\n")


if __name__ == "__main__":
    main()
