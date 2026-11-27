"""Registered residents (주민등록 인구) by age and sex, from 행정안전부's monthly download form.

One POST per month returns every 시도 and 시군구 row; a second form level returns every 읍면동.
Rows carry the 10-digit 행정구역코드 inside the name ("서울특별시 종로구 (1111000000)"), so the join to
the admin table is by code: a 일반구 row (수원시 장안구) is added to its 시, and a row whose code was
replaced before the 2025-12-31 map (RECODED) counts under today's code.

MONTH is the population every panel shows. SERIES_YEARS are the Decembers of the population series;
growth compares two of them (see build/growth.py). MONTH is also fetched in five-year bands (`five_year`):
ages 65 and over, and women aged 20 to 39, do not fall on ten-year band edges. The 읍면동 level is fetched in
five-year bands too (`dong_age`), so the map can show ageing inside a 시군구.
"""

from __future__ import annotations

import csv
import io
import re
import urllib.parse

from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi, same

URL = "https://jumin.mois.go.kr/downloadCsvAge.do?searchYearMonth=month&xlsStats={level}"
REFERER = "https://jumin.mois.go.kr/ageStatMonth.do"
ENCODING = "cp949"
SGG, DONG = 2, 3  # the form's xlsStats levels: every 시군구, every 읍면동

MONTH = (2025, 12)  # the month of the boundary map the pipeline is built on
SERIES_YEARS = [2020, 2021, 2022, 2023, 2024, 2025]
AGE_BANDS = ["0-9", "10-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80-89", "90-99", "100+"]
BAND_WIDTH = 10
FINE_WIDTH = 5
FINE_BANDS = [f"{a}-{a + 4}" for a in range(0, 100, 5)] + ["100+"]

# Codes that changed before the 2025-12-31 map. A whole 시도 was renumbered twice (강원 42 → 51 in June 2023,
# 전북 45 → 52 in January 2024) and 군위군 moved from 경북 to 대구 in July 2023. Old rows count under the new code,
# so a series compares the same place across the change.
RECODED_SIDO = {"42": "51", "45": "52"}
RECODED_SGG = {"47720": "27720"}

BRANCH_OFFICE = "출장소"

_CODE = re.compile(r"^(.*?)\s*\((\d{10})\)\s*$")


def form_body(year: int, month: int, width: int = BAND_WIDTH) -> bytes:
    ym = {"searchYearStart": year, "searchMonthStart": f"{month:02d}", "searchYearEnd": year, "searchMonthEnd": f"{month:02d}"}
    return urllib.parse.urlencode({
        "sltOrgType": "1", "sltOrgLvl1": "A", "sltOrgLvl2": "", "gender": "gender", "sum": "sum", "sltUndefType": "",
        **ym, "sltOrderType": "1", "sltOrderValue": "ASC", "sltArgTypes": str(width), "sltArgTypeA": "0",
        "sltArgTypeB": "100", "category": "month",
    }).encode()


def file_name(level: int, year: int, month: int, width: int = BAND_WIDTH) -> str:
    fine = "" if width == BAND_WIDTH else f"_{width}yr"
    return f"age_{'sgg' if level == SGG else 'dong'}_{year}{month:02d}{fine}.csv"


def current_code(code5: str) -> str:
    """The 5-digit 시군구 code on the 2025-12-31 map for a code of an earlier map."""
    code5 = RECODED_SGG.get(code5, code5)
    return RECODED_SIDO.get(code5[:2], code5[:2]) + code5[2:]


def parse_rows(raw: bytes, bands: list[str] = AGE_BANDS) -> list[dict]:
    """One dict per row: code (10 digits), name, total, male, female, age, age_male, age_female (lists by `bands`)."""
    lines = list(csv.reader(io.StringIO(raw.decode(ENCODING))))
    header = lines[0]
    n = len(bands)
    if len(header) != 1 + 3 * (2 + n) or not header[1].endswith("_계_총인구수"):
        raise ValueError(f"population CSV has an unexpected header ({len(header)} columns, starts {header[:3]})")
    out = []
    for ln in lines[1:]:
        if not ln or not ln[0].strip():
            continue
        m = _CODE.match(ln[0])
        if not m:
            raise ValueError(f"population CSV row without a 10-digit code: {ln[0]!r}")
        v = [int(c.replace(",", "") or 0) for c in ln[1:]]
        blocks = [v[k * (2 + n) : (k + 1) * (2 + n)] for k in range(3)]
        out.append({
            "code": m.group(2), "name": " ".join(m.group(1).split()),
            "total": blocks[0][0], "male": blocks[1][0], "female": blocks[2][0],
            "age": blocks[0][2:], "age_male": blocks[1][2:], "age_female": blocks[2][2:],
        })
    return out


def is_sido(code: str) -> bool:
    return code[2:] == "0" * 8


def sum_to_units(rows: list[dict], counties: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """시군구 rows → {unit geoid: totals}, through the admin table's member codes.

    A 시 with 일반구 is published twice, as the 시 and as each 구. Its 구 rows are added; its own row is used only
    in a file that has none of its 구 (부천시 had no 구 from 2016 to 2023), so nothing is counted twice.
    Returns the totals and the names of rows that belong to no unit."""
    unit_of = {m["code"]: c["geoid"] for c in counties for m in c["sgg"]}
    split = {c["geoid"]: [m["code"] for m in c["sgg"]] for c in counties if c["geoid"] not in unit_of}
    # 시군구 출장소 (branch offices) are listed with no residents of their own: not units.
    rows = [r for r in rows if not is_sido(r["code"]) and not (r["total"] == 0 and r["name"].endswith(BRANCH_OFFICE))]
    present = {current_code(r["code"][:5]) for r in rows}
    units: dict[str, dict] = {}
    unmatched = []
    for r in rows:
        code = current_code(r["code"][:5])
        geoid = unit_of.get(code)
        if geoid is None and code in split:
            if any(m in present for m in split[code]):
                continue
            geoid = code
        if geoid is None:
            unmatched.append(f"{r['name']} ({r['code']})")
            continue
        n = len(r["age"])
        u = units.setdefault(geoid, {"total": 0, "male": 0, "female": 0, "age": [0] * n,
                                     "age_male": [0] * n, "age_female": [0] * n})
        for k in ("total", "male", "female"):
            u[k] += r[k]
        for k in ("age", "age_male", "age_female"):
            u[k] = [a + b for a, b in zip(u[k], r[k])]
    return units, unmatched


def dong_sums(rows: list[dict], known: set[str]) -> tuple[dict[str, dict], list[str]]:
    """읍면동 rows → {행정동 code: {total, age, age_female}}. The file repeats the 시도 and 시군구 rows (codes ending
    00000), which are skipped. An 읍면 출장소 has residents of its own and no polygon: they count in the 읍면 listed
    just before it. Returns the sums and the names of rows that fit nowhere."""
    out: dict[str, dict] = {}
    leftover = []
    last = None
    for r in rows:
        code = r["code"]
        if code[5:] == "00000":
            continue
        if code in known:
            target = last = code
        elif r["name"].endswith(BRANCH_OFFICE) and last and last[:5] == code[:5]:
            target = last
        else:
            if r["total"]:
                leftover.append(f"{r['name']} ({code})")
            continue
        d = out.setdefault(target, {"total": 0, "age": [0] * len(r["age"]), "age_female": [0] * len(r["age"])})
        d["total"] += r["total"]
        for k in ("age", "age_female"):
            d[k] = [a + b for a, b in zip(d[k], r[k])]
    return out, leftover


def dong_totals(rows: list[dict], known: set[str]) -> tuple[dict[str, int], list[str]]:
    """읍면동 rows → {행정동 code: residents}, by the rules of dong_sums."""
    sums, leftover = dong_sums(rows, known)
    return {code: d["total"] for code, d in sums.items()}, leftover


class MoisPopulation(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="mois_population",
        title=bi(f"주민등록 인구통계 (registered residents by age and sex), {MONTH[0]}-{MONTH[1]:02d}",
                 f"주민등록 인구통계 (연령별, 성별), {MONTH[0]}-{MONTH[1]:02d}"),
        publisher="행정안전부 (Ministry of the Interior and Safety)",
        homepage="https://jumin.mois.go.kr/",
        license=bi("No licence stated on jumin.mois.go.kr. The same statistic is published on data.go.kr (3033304) "
                   "with no use restriction (이용허락범위 제한 없음).",
                   "jumin.mois.go.kr에는 이용 조건 표시가 없습니다. 같은 통계가 data.go.kr(3033304)에 이용허락범위 "
                   "제한 없음으로 공개되어 있습니다."),
        description=bi(
            f"People registered as residents of each 시군구 and 읍면동 at the end of {MONTH[0]}-{MONTH[1]:02d}, in "
            f"{BAND_WIDTH}-year age bands by sex, and the December totals of {SERIES_YEARS[0]} to {SERIES_YEARS[-1]} for "
            "population change. Registered residents are Korean nationals at their registered address: foreign residents "
            "are not counted, and a person can live somewhere other than where they are registered.",
            f"{MONTH[0]}-{MONTH[1]:02d} 말 기준 시군구와 읍면동의 주민등록인구를 성별, {BAND_WIDTH}세 단위 연령대로 나눈 "
            f"자료와, 인구 증감 계산에 쓰는 {SERIES_YEARS[0]}년부터 {SERIES_YEARS[-1]}년까지의 12월 총인구입니다. "
            "주민등록인구는 주민등록지 기준 내국인입니다. 외국인은 포함하지 않으며 실제 사는 곳이 주민등록지와 다를 수 있습니다."),
        used_for=[bi("City, 시도 and national population", "도시, 시도, 전국 인구"), bi("Population change", "인구 증감"),
                  bi("Where a city's banner stands", "도시 이름표 위치"),
                  bi("Residents, ageing and extinction risk per hex", "육각형별 주민, 고령화, 소멸위험")],
    )

    def _files(self) -> list[tuple[int, int, int]]:
        months = sorted({(y, 12) for y in SERIES_YEARS} | {MONTH})
        return [(SGG, y, m) for y, m in months] + [(DONG, *MONTH)]

    def fetch(self, force=False):
        for level, y, m in self._files():
            self.download(
                URL.format(level=level), file_name(level, y, m), force=force, headers={"Referer": REFERER},
                data=form_body(y, m), extra={"form": form_body(y, m).decode()},
            )
        body = form_body(*MONTH, FINE_WIDTH)
        for level in (SGG, DONG):
            self.download(URL.format(level=level), file_name(level, *MONTH, FINE_WIDTH), force=force,
                          headers={"Referer": REFERER}, data=body, extra={"form": body.decode()})

    def process(self):
        bounds = load_interim("kr_boundaries")
        geoids = [c["geoid"] for c in bounds["counties"]]
        names = {c["geoid"]: c["name"] for c in bounds["counties"]}

        def units_for(y: int, m: int) -> tuple[dict, list[dict]]:
            rows = parse_rows((self.raw_dir / file_name(SGG, y, m)).read_bytes())
            units, unmatched = sum_to_units(rows, bounds["counties"])
            missing = [f"{names[g]} ({g})" for g in geoids if g not in units]
            line = f"    {y}-{m:02d}: {len(units)} of {len(geoids)} 시군구 units matched by code"
            if unmatched:
                line += f"; rows not matched: {', '.join(unmatched)}"
            if missing:
                line += f"; units without a row: {', '.join(missing)}"
            print(line)
            return units, rows

        counties, rows = units_for(*MONTH)
        states = {r["code"][:2]: {k: r[k] for k in ("total", "male", "female", "age", "age_male", "age_female")}
                  for r in rows if is_sido(r["code"])}
        for fips, s in states.items():
            parts = sum(u["total"] for g, u in counties.items() if g[:2] == fips)
            if parts != s["total"]:
                print(f"    ! 시도 {fips}: its 시군구 sum to {parts:,}, its own row says {s['total']:,}")

        series = {g: [] for g in geoids}
        for y in SERIES_YEARS:
            units, _ = units_for(y, 12)
            for g in geoids:
                series[g].append(units[g]["total"] if g in units else None)

        fine_rows = parse_rows((self.raw_dir / file_name(SGG, *MONTH, FINE_WIDTH)).read_bytes(), FINE_BANDS)
        fine, _ = sum_to_units(fine_rows, bounds["counties"])
        off = [f"{names[g]} ({g})" for g in geoids if g not in fine or fine[g]["total"] != counties.get(g, {}).get("total")]
        print(f"    five-year bands: {len(fine)} of {len(geoids)} units"
              + (f"; totals differ from the ten-year file for {', '.join(off)}" if off else ", totals equal the ten-year file"))
        five_year = {
            "bands": FINE_BANDS,
            "counties": {g: {"age": u["age"], "age_female": u["age_female"]} for g, u in fine.items()},
            "nation": {k: [sum(r[k][i] for r in fine_rows if is_sido(r["code"])) for i in range(len(FINE_BANDS))]
                       for k in ("age", "age_female")},
        }

        dong_rows = parse_rows((self.raw_dir / file_name(DONG, *MONTH)).read_bytes())
        dongs, leftover = dong_totals(dong_rows, {d["code"] for d in bounds["dongs"]})
        line = f"    행정동: {len(dongs)} of {len(bounds['dongs'])} matched by code, {sum(dongs.values()):,} residents"
        if leftover:
            line += f"; rows not matched: {', '.join(leftover)}"
        print(line)

        known = {d["code"] for d in bounds["dongs"]}
        fine_dongs, fine_left = dong_sums(parse_rows((self.raw_dir / file_name(DONG, *MONTH, FINE_WIDTH)).read_bytes(),
                                                     FINE_BANDS), known)
        differ = [code for code in known if fine_dongs.get(code, {}).get("total", 0) != dongs.get(code, 0)]
        line = f"    행정동 five-year bands: {len(fine_dongs)} of {len(known)} matched by code"
        line += f"; totals differ from the ten-year file for {len(differ)}" if differ else ", totals equal the ten-year file"
        if fine_left:
            line += f"; rows not matched: {', '.join(fine_left)}"
        print(line)

        return {
            "vintage": same(f"행정안전부 주민등록 인구통계, {MONTH[0]}-{MONTH[1]:02d}"),
            "_files": [file_name(*f) for f in self._files()]
                      + [file_name(level, *MONTH, FINE_WIDTH) for level in (SGG, DONG)],
            "month": f"{MONTH[0]}-{MONTH[1]:02d}", "year": MONTH[0],
            "age_bands": AGE_BANDS,
            "counties": counties,
            "states": states,
            "nation": sum(s["total"] for s in states.values()),
            "series": {"years": SERIES_YEARS, "month": 12, "counties": series},
            "dongs": dongs,
            "five_year": five_year,
            "dong_age": {code: {"age": d["age"], "age_female": d["age_female"]} for code, d in fine_dongs.items()},
        }
