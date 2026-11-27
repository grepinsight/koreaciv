"""The 21st presidential election (2025-06-03): votes by 투표구 from 중앙선거관리위원회, added up to 시군구.

The file is long: one row per (구시군, 읍면동, 투표구, line), where the line is 선거인수 (electors), 투표수
(ballots cast), a candidate ("더불어민주당 이재명"), 무효 투표수 (invalid) or 기권자수 (abstentions). Besides
its polling stations, every 구시군 has rows for postal and shipboard ballots, out-of-area early ballots
(관외사전투표) and overseas ballots (재외투표), which belong to it and are added in.

The election commission's 구시군 are not the admin table's units: a 시 with 일반구 is listed by 구
(수원시장안구) and 화성시 by constituency (화성시갑). Such a row belongs to the 시 its name starts with.

Shares are of valid votes (the ballots given to the five candidates).
"""

from __future__ import annotations

import csv
import io
import re

from ..core import datagokr, kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import NO_RESTRICTION

DATASET = "15025528"
FILE = "president_21_2025.csv"
ELECTION, DATE = "21st presidential election", "2025-06-03"
ENCODING = "utf-8-sig"
ELECTORS, CAST, INVALID, ABSTAINED = "선거인수", "투표수", "무효 투표수", "기권자수"
# Candidate line → (key, party in English, candidate in English, colour).
CANDIDATES = {
    "더불어민주당 이재명": ("lee_jm", "Democratic Party", "Lee Jae-myung", "#3b6fd4"),
    "국민의힘 김문수": ("kim_ms", "People Power Party", "Kim Moon-soo", "#d9443a"),
    "개혁신당 이준석": ("lee_js", "Reform Party", "Lee Jun-seok", "#e88a2d"),
    "민주노동당 권영국": ("kwon_yg", "Democratic Labor Party", "Kwon Young-guk", "#d9b53a"),
    "무소속 송진호": ("song_jh", "Independent", "Song Jin-ho", "#9a9aa8"),
}
# What a 시's row may carry after the 시's name: a 일반구 (장안구) or a constituency letter (갑, 을, 병, 정).
_PART = re.compile(r"^(.+구|[갑을병정무])$")


def blank() -> dict:
    return {"electors": 0, "cast": 0, "invalid": 0, "votes": {key: 0 for key, *_ in CANDIDATES.values()}}


def unit_of(name: str, units: dict[str, str], sido: str = "") -> str | None:
    """The geoid of the unit a 구시군 name belongs to, among one 시도's {squashed unit name: geoid}. A 시도 with
    one unit lists it under the 시도's own name (세종특별자치시)."""
    key = kosis.squash(name)
    if key in units:
        return units[key]
    if len(units) == 1 and key == kosis.squash(sido):
        return next(iter(units.values()))
    for unit, geoid in units.items():
        if unit.endswith("시") and key.startswith(unit) and _PART.match(key[len(unit):]):
            return geoid
    return None


def aggregate(rows, bounds: dict) -> tuple[dict[str, dict], dict, list[str], list[str]]:
    """(by geoid, national totals, 구시군 not placed, lines not understood) from (시도, 구시군, line, count) rows."""
    state_code = {s["name"]: s["fips"] for s in bounds["states"]}
    units: dict[str, dict[str, str]] = {}
    for c in bounds["counties"]:
        units.setdefault(c["state_fips"], {})[kosis.squash(c["name"])] = c["geoid"]
    by_unit: dict[str, dict] = {}
    nation = blank()
    lost: list[str] = []
    unknown: list[str] = []
    placed: dict[tuple[str, str], str | None] = {}
    for sido, gusigun, line, count in rows:
        if line == ABSTAINED:
            continue  # electors minus ballots cast; not added twice
        where = (sido, gusigun)
        if where not in placed:
            fips = state_code.get(sido)
            placed[where] = unit_of(gusigun, units.get(fips, {}), sido) if fips else None
            if placed[where] is None:
                lost.append(f"{sido} {gusigun}")
        targets = [nation] + ([by_unit.setdefault(placed[where], blank())] if placed[where] else [])
        for t in targets:
            if line == ELECTORS:
                t["electors"] += count
            elif line == CAST:
                t["cast"] += count
            elif line == INVALID:
                t["invalid"] += count
            elif line in CANDIDATES:
                t["votes"][CANDIDATES[line][0]] += count
            elif line not in unknown:
                unknown.append(line)
    return by_unit, nation, lost, unknown


def read_rows(raw: bytes):
    lines = csv.reader(io.StringIO(raw.decode(ENCODING)))
    header = next(lines)
    if header[:2] != ["시도명", "구시군명"] or header[-2:] != ["후보자", "득표수"]:
        raise ValueError(f"election CSV has an unexpected header: {header}")
    for ln in lines:
        if ln:
            yield ln[0], ln[1], ln[4], int(ln[5] or 0)


def valid(rec: dict) -> int:
    return sum(rec["votes"].values())


class NecElection(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="nec_election",
        title=bi(f"제21대 대통령선거 개표결과 ({ELECTION}, {DATE}), by 투표구", f"제21대 대통령선거 투표구별 개표결과 ({DATE})"),
        publisher=f"중앙선거관리위원회 (National Election Commission); data.go.kr file dataset {DATASET}",
        homepage=datagokr.page_url(DATASET),
        license=NO_RESTRICTION,
        description=bi(
            f"Electors, ballots cast and votes per candidate at every polling station of the {DATE} presidential "
            "election, with each 구시군's postal, out-of-area early and overseas ballots, added up to 시군구. Shares are "
            "of valid votes.",
            f"{DATE} 대통령선거의 투표구별 선거인수, 투표수, 후보자별 득표수입니다. 구시군별 거소, 관외사전, 재외 투표를 "
            "포함해 koreaciv가 시군구 단위로 합산했습니다. 득표율은 유효투표 대비로 계산했습니다."),
        used_for=[bi("Politics lenses: vote shares, margin and turnout", "정치 렌즈: 득표율, 득표율 차, 투표율"),
                  bi("Explorer columns", "탐색기 열")],
    )

    def fetch(self, force=False):
        datagokr.download(self.id, DATASET, FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        by_unit, nation, lost, unknown = aggregate(read_rows((self.raw_dir / FILE).read_bytes()), bounds)
        missing = [c["name"] for c in bounds["counties"] if c["geoid"] not in by_unit]
        print(f"    {len(by_unit)} of {len(bounds['counties'])} 시군구 units have votes"
              + (f"; 구시군 not placed: {', '.join(lost)}" if lost else "")
              + (f"; units without votes: {', '.join(missing)}" if missing else "")
              + (f"; lines not understood: {', '.join(unknown)}" if unknown else ""))
        v = valid(nation)
        print(f"    nation: {nation['electors']:,} electors, {nation['cast']:,} ballots ({nation['cast'] / nation['electors']:.2%}), "
              + ", ".join(f"{key} {n:,} ({n / v:.2%})" for key, n in nation["votes"].items()))
        placed_votes = sum(valid(u) for u in by_unit.values())
        print(f"    Σ units {placed_votes:,} valid votes of {v:,} ({placed_votes / v:.4%})")
        return {
            "vintage": bi(f"중앙선거관리위원회, {ELECTION} {DATE} (data.go.kr {DATASET})",
                          f"중앙선거관리위원회, 제21대 대통령선거 {DATE} (data.go.kr {DATASET})"),
            "_files": [FILE],
            "election": ELECTION, "date": DATE,
            "candidates": [{"key": key, "party": party, "name": name, "color": color}
                           for key, party, name, color in CANDIDATES.values()],
            "counties": by_unit,
            "nation": nation,
        }
