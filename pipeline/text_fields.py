"""Which string fields of web/data are text and which are language-neutral.

The rule (docs/DATA_CONTRACTS.md, "Text in two languages"): every string value in a data file sits at a
path on exactly one of two lists.

* TEXT: copy the interface shows. The value is `{"en": ..., "ko": ...}`, both sides non-empty and free of
  the banned characters (core.text.BANNED), or null where the field is optional.
* NEUTRAL: a code, id, colour, URL, date, number-like label, or a name in its own language (Korean place
  and route names, a publisher's name). The value is a plain string.

A string at a path on neither list fails `pipeline check`, so a builder cannot add a field without
deciding which it is.

Paths: keys joined with `.`, `[]` for every list level, `*` for any key of an id-keyed object
(`cities.*.badge.label`). A file whose top level is a list starts with `[]`.
"""

from __future__ import annotations

import re

from .core.text import LANGS, banned_in, is_bi

TEXT: dict[str, list[str]] = {
    "build.json": ["changelog[].sections[].title", "changelog[].sections[].items[]"],
    "cities.json": ["[].speciality.label"],
    "citizens.json": ["groups.*[].label", "groups.*[].lines", "rows.*", "rule.text", "vintage.*"],
    "counties.json": ["fields[].label", "fields[].unit", "fields[].description", "vintage"],
    "districts.json": [
        "catalog[].name", "catalog[].description", "catalog[].caveat", "catalog[].sub.*", "catalog[].badge.label",
        "catalog[].badge.labels.*", "cities.*.badge.label", "cities.*.badge.text", "industries.*.title", "rule.text",
        "rule.county_note", "vintage",
    ],
    "flows.json": ["vintage.*", "rules.*"],
    "hex_counties.json": ["rule"],
    "infrastructure.json": [
        "road_classes[].name", "rail_classes[].name", "port_tiers[].name", "airport_tiers[].name", "rules.*", "vintage.*",
    ],
    "lenses2.json": [
        "groups[].name", "lenses[].name", "lenses[].unit", "lenses[].description", "lenses[].note",
        "lenses[].categories[].name", "lenses[].categories[].description", "vintage",
    ],
    "nation.json": [
        "vintage", "gdp_vintage", "jobs_vintage", "farm_vintage", "yields[].label", "yields[].description",
        "yield_parts.note", "industries.*", "gdp_industries.*", "rules.*",
    ],
    "resources.json": [
        "notes", "summary.note", "types[].name", "types[].description", "items[].name", "items[].detail",
        "items[].source_note", "vintage.*",
    ],
    "sources.json": ["[].title", "[].license", "[].description", "[].used_for[]", "[].vintage"],
    "sources_index.json": ["[].title", "[].vintage"],
    "states.json": ["[].energy.note"],
    "transit.json": ["vintage.*", "rules.*", "notes[]", "kinds[].name", "periods[].label", "ridership[].name"],
    "wonders.json": ["notes", "rules[].name", "rules[].text", "vintage.*"],
    "world.json": [
        "tables.water[].name", "tables.water[].rule", "tables.relief[].name", "tables.relief[].rule",
        "tables.cover[].name", "tables.cover[].rule", "tables.notes.*",
    ],
}

NEUTRAL: dict[str, list[str]] = {
    "build.json": ["name", "version", "commit", "tag", "built", "built_at", "label", "changelog[].version",
                   "changelog[].date"],
    "cities.json": ["[].id", "[].name", "[].name_en", "[].full", "[].states[]", "[].counties[]", "[].peers[]"],
    "citizens.json": [
        "sources[]", "row_sources.*", "groups.*[].key", "groups.*[].icon", "cities.*.specialists[].row",
        "cities.*.specialists[].key",
    ],
    "counties.json": ["columns[]", "fields[].key", "fields[].format", "fields[].higher_is", "fields[].source", "rows[][]"],
    "districts.json": [
        "sources[]", "catalog[].id", "catalog[].icon", "catalog[].color", "catalog[].ksic[]", "catalog[].basis",
        "catalog[].badge.id", "cities.*.badge.id", "cities.*.badge.district", "cities.*.badge.basis",
        "cities.*.districts[].id", "cities.*.districts[].sub", "cities.*.districts[].via", "cities.*.top[].ksic",
        "counties.*.districts[][]",
    ],
    "flows.json": ["sources[]", "flows[].from", "flows[].to", "cities.*.to[][]", "cities.*.from[][]", "states.order[]"],
    "infrastructure.json": [
        "sources[]", "names[]", "road_classes[].id", "rail_classes[].id", "port_tiers[].id", "airport_tiers[].id",
        "ports[].id", "ports[].name", "ports[].located_by", "ports[].ref", "ports[].county", "ports[].cbsa",
        "ports[].state", "ports[].place", "airports[].id", "airports[].name", "airports[].short", "airports[].ref",
        "airports[].county", "airports[].cbsa", "airports[].state", "airports[].place", "unplaced.ports[].name",
        "unplaced.airports[].name",
    ],
    "lenses2.json": [
        "groups[].id", "lenses[].id", "lenses[].group", "lenses[].icon", "lenses[].emoji", "lenses[].format",
        "lenses[].scale", "lenses[].higher_is", "lenses[].source", "lenses[].basis", "lenses[].file", "lenses[].ramp[]",
        "lenses[].categories[].id", "lenses[].categories[].color",
    ],
    "nation.json": [
        "yields[].key", "yields[].icon", "yields[].emoji", "yields[].color", "yields[].unit",
        "yields[].gdp_industries[]", "yield_parts.unassigned[]",
    ],
    "resources.json": [
        "sources[]", "types[].id", "types[].category", "types[].emoji", "types[].icon", "types[].color", "types[].unit",
        "types[].source", "items[].type", "items[].county", "items[].cbsa", "items[].state", "items[].place",
        "summary.national.*.unit", "summary.states.*.*.unit",
    ],
    "sources.json": ["[].id", "[].publisher", "[].homepage", "[].files[].file", "[].files[].url", "[].files[].retrieved",
                     "[].files[].sha256", "[].files[].partial"],
    "sources_index.json": ["[].id", "[].publisher"],
    "states.json": ["[].fips", "[].abbr", "[].name", "[].name_en", "[].energy.unit"],
    "transit.json": [
        "sources[]", "kinds[].id", "periods[].from", "periods[].to", "systems[].id", "systems[].name", "systems[].name_en",
        "lines[].id", "lines[].name", "lines[].name_en", "lines[].full", "lines[].color", "lines[].kind", "lines[].operator", "lines[].operator_en",
        "lines[].yearly_rows[]", "stations[].id", "stations[].name", "stations[].name_en", "stations[].county", "stations[].cbsa",
        "stations[].state", "stations[].place", "ridership[].source", "ridership[].cite", "ridership[].unmatched[].line",
        "ridership[].unmatched[].station", "missing_stations[].line", "missing_stations[].name",
    ],
    "wonders.json": [
        "sources[]", "rules[].id", "rules[].kind", "wonders[].id", "wonders[].name", "wonders[].short",
        "wonders[].name_en", "wonders[].kind", "wonders[].rule", "wonders[].ref", "wonders[].county", "wonders[].cbsa",
        "wonders[].state", "wonders[].place", "wonders[].metrics.school_kind", "unplaced.*[].name", "capped.*[]",
    ],
    "world.json": [
        "states[].fips", "states[].abbr", "states[].name", "states[].name_en", "counties[].geoid", "counties[].name",
        "counties[].name_en", "counties[].state_fips", "general_gu[].code", "general_gu[].name", "general_gu[].name_en",
        "general_gu[].geoid", "general_gu[].cbsa", "rivers[].name", "tables.water[].color", "tables.cover[].key",
        "tables.cover[].color",
    ],
}


def _compile(patterns: list[str]) -> list[re.Pattern]:
    return [re.compile(re.escape(p).replace(r"\*", r"[^.\[\]]+") + r"\Z") for p in patterns]


def _leaves(value, path: str = ""):
    """(path, value) for every string and every {en, ko} object under `value`."""
    if is_bi(value):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for item in value:
            yield from _leaves(item, path + "[]")
    elif isinstance(value, str):
        yield path, value


def audit(name: str, doc) -> tuple[int, int, list[str]]:
    """(text fields, neutral strings, problems) of one data file against the two lists."""
    text, neutral = _compile(TEXT.get(name, [])), _compile(NEUTRAL.get(name, []))
    n_text = n_neutral = 0
    problems: dict[str, int] = {}

    def bad(message: str) -> None:
        problems[message] = problems.get(message, 0) + 1

    for path, value in _leaves(doc):
        is_text = any(p.match(path) for p in text)
        is_neutral = any(p.match(path) for p in neutral)
        if not is_text and not is_neutral:
            bad(f"{path}: a {'bilingual text' if is_bi(value) else 'string'} on neither the text nor the neutral list")
        elif is_text and not is_bi(value):
            bad(f"{path}: a plain string where {{en, ko}} is required ({value[:40]!r})")
        elif is_neutral and is_bi(value):
            bad(f"{path}: {{en, ko}} at a path listed as a neutral string")
        elif is_text:
            n_text += 1
            for lang in LANGS:
                side = value[lang]
                if not isinstance(side, str) or not side.strip():
                    bad(f"{path}: the {lang} side is empty")
                elif found := banned_in(side):
                    bad(f"{path}: {', '.join(found)} in the {lang} side")
        else:
            n_neutral += 1
    return n_text, n_neutral, [f"{m} (x{n})" if n > 1 else m for m, n in problems.items()]


def markdown() -> str:
    """The two lists as the table docs/DATA_CONTRACTS.md carries (a test keeps the document in step)."""
    lines = ["| file | text: `{en, ko}` | neutral: plain string |", "|---|---|---|"]
    for name in sorted(set(TEXT) | set(NEUTRAL)):
        cells = [", ".join(f"`{p}`" for p in table.get(name, [])) or "none" for table in (TEXT, NEUTRAL)]
        lines.append(f"| `{name}` | {cells[0]} | {cells[1]} |")
    return "\n".join(lines)
