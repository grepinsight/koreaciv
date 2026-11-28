"""Gross regional domestic product (지역내총생산) by 시군구 and industry, 2023, current prices.

Statistics Korea publishes GRDP for the 17 시도 (KOSIS 101/DT_1C91). The 시군구 figures are compiled by each
province and published as 16 separate KOSIS tables that share a layout but not their ids, labels or column
order; PROVINCE_TABLES holds what differs. 세종 has no 시군구 and no table: it takes its 시도 figure.

Every table is joined to the admin table by name inside its own 시도 (중구 exists in six of them), and each
join prints its match rate and any row it could not place. The figures are then put on the 2025-12-31 map:
a unit that has changed 시도 since (군위군) is taken out of its old 시도's total and added to the new one. Each provincial table's units are also added up
and compared with the 시도 total in the same table and in DT_1C91.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2023
WON_PER_UNIT = 1_000_000  # the tables are in 백만원
NATIONAL = ("101", "DT_1C91")
NATIONAL_FILE = f"grdp_sido_{YEAR}.csv"
NATION_ROW = "전국"

# Row label (spaces and commas removed, because provinces punctuate differently) → key.
TOTAL, TAXES, VALUE_ADDED = "total", "taxes", "value_added"
ROW_KEYS = {
    "지역내총생산(시장가격)": TOTAL,
    "순생산물세": TAXES,
    "총부가가치(기초가격)": VALUE_ADDED,
    "농업임업및어업": "agriculture",
    "광업": "mining",
    "제조업": "manufacturing",
    "전기가스증기및공기조절공급업": "utilities",
    "건설업": "construction",
    "도매및소매업": "trade",
    "운수및창고업": "transportation",
    "숙박및음식점업": "accommodation",
    "정보통신업": "information",
    "금융및보험업": "finance",
    "금융보험업": "finance",  # 전북's table drops the 및
    "부동산업": "real_estate",
    "사업서비스업": "business",
    "공공행정국방및사회보장행정": "government",
    "교육서비스업": "education",
    "보건업및사회복지서비스업": "health",
    "문화및기타서비스업": "culture_other",
}
# DT_1C91 also lists sums of the rows above; they are skipped, not mistaken for industries.
AGGREGATE_ROWS = {"광제조업", "서비스업"}
# The 16 industries of the regional accounts, with the KSIC sections each one covers. The Korean names are
# the labels of 101/DT_1C91.
INDUSTRIES = {
    "agriculture": bi("Agriculture, forestry & fishing (KSIC A)", "농업, 임업 및 어업 (KSIC A)"),
    "mining": bi("Mining & quarrying (B)", "광업 (B)"),
    "manufacturing": bi("Manufacturing (C)", "제조업 (C)"),
    "utilities": bi("Electricity, gas & steam (D)", "전기, 가스, 증기 및 공기 조절 공급업 (D)"),
    "construction": bi("Construction (F)", "건설업 (F)"),
    "trade": bi("Wholesale & retail trade (G)", "도매 및 소매업 (G)"),
    "transportation": bi("Transportation & storage (H)", "운수 및 창고업 (H)"),
    "accommodation": bi("Accommodation & food services (I)", "숙박 및 음식점업 (I)"),
    "information": bi("Information & communications (J)", "정보통신업 (J)"),
    "finance": bi("Finance & insurance (K)", "금융 및 보험업 (K)"),
    "real_estate": bi("Real estate (L)", "부동산업 (L)"),
    "business": bi("Business services: professional, scientific, technical & support (M, N)",
                   "사업서비스업: 전문, 과학 및 기술, 사업시설 관리 및 사업 지원 (M, N)"),
    "government": bi("Public administration, defence & social security (O)", "공공 행정, 국방 및 사회보장 행정 (O)"),
    "education": bi("Education (P)", "교육 서비스업 (P)"),
    "health": bi("Health & social work (Q)", "보건업 및 사회복지 서비스업 (Q)"),
    "culture_other": bi("Culture & other services: arts, sports, personal services, water & waste (E, R, S)",
                        "문화 및 기타서비스업: 예술, 스포츠, 개인 서비스, 수도 및 폐기물 (E, R, S)"),
}
# Member ids of DT_1C91's industry classification below its top level (the page lists the top level only).
NATIONAL_INDUSTRY_CLASS = "B"
NATIONAL_INDUSTRY_IDS = ("A00", "B00", "C00", "D00", "F00", "G00", "H00", "I00", "J00", "K00", "L00", "MN0", "O00",
                         "P00", "Q00", "ERS")


@dataclass(frozen=True)
class ProvinceTable:
    """One province's 시군구 GRDP table, and how it differs from the others."""

    fips: str                 # 행정안전부 시도 code
    org: str
    tbl: str
    nominal: str = "명목"     # label of the current-price item
    total_row: str = ""       # name of the 시도's own row when it is not the 시도's official name
    # (row name, unit geoid) of rows whose unit is in another 시도 on the 2025-12-31 map.
    moved_out: tuple[tuple[str, str], ...] = ()

    @property
    def file(self) -> str:
        return f"grdp_{self.fips}_{YEAR}.csv"


PROVINCE_TABLES = [
    ProvinceTable("11", "201", "DT_201012_D040027", nominal="당해년가격", total_row="서울시"),
    ProvinceTable("26", "202", "DT_F10107"),
    ProvinceTable("27", "203", "DT_2020Y22GRDP1"),
    ProvinceTable("28", "204", "DT_2020Y23GRDP1"),
    ProvinceTable("29", "205", "DT_2020Y24GRDP1"),
    ProvinceTable("30", "206", "DT_2020Y25GRDP1"),
    ProvinceTable("31", "207", "DT_GRDP_2020_01"),
    ProvinceTable("41", "210", "DT_GRDP004_2020"),
    ProvinceTable("51", "211", "DT_2020Y32GRDP1"),
    ProvinceTable("43", "212", "DT_2020Y33GRDP1"),
    ProvinceTable("44", "213", "DT_2020Y34GRDP1"),
    ProvinceTable("52", "214", "DT_2020Y35GRDP1"),
    ProvinceTable("46", "215", "DT_2020Y36GRDP1"),
    # 군위군 moved from 경북 to 대구 in July 2023; the 2023 accounts still count it in 경북.
    ProvinceTable("47", "216", "DT_GRDP202037_01", moved_out=(("군위군", "27720"),)),
    ProvinceTable("48", "217", "DT_2020Y38GRDP1"),
    ProvinceTable("50", "218", "DT_2020GRDP39_01", nominal="당해년가격"),
]


def row_key(label: str) -> str | None:
    return ROW_KEYS.get(label.replace(",", "").replace(" ", ""))


def read_table(grid: kosis.Grid, nominal: str) -> tuple[dict[str, dict[str, float]], list[str]]:
    """{region name: {key: won}} from a GRDP grid, whichever of its two label columns holds the regions.
    Returns the regions (in file order) and the row labels that are neither a known row nor a known aggregate."""
    col = grid.column(str(YEAR), nominal)
    activity = next((k for k in range(len(grid.classes)) if any(row_key(r[0][k]) for r in grid.rows)), None)
    if activity is None or len(grid.classes) != 2:
        raise ValueError(f"GRDP grid has no 경제활동별 column among {grid.classes}")
    out: dict[str, dict[str, float]] = {}
    unknown: list[str] = []
    for labels, values in grid.rows:
        key = row_key(labels[activity])
        if key is None:
            if labels[activity] not in AGGREGATE_ROWS and labels[activity] not in unknown:
                unknown.append(labels[activity])
            continue
        region = out.setdefault(labels[1 - activity], {})
        if values[col] is not None:
            region[key] = values[col] * WON_PER_UNIT
    return out, unknown


def profile(rows: dict[str, float]) -> dict:
    """{total, taxes, by_industry} in won; an industry the table leaves blank is null."""
    return {"total": rows.get(TOTAL), "taxes": rows.get(TAXES), "by_industry": {k: rows.get(k) for k in INDUSTRIES}}


def shift(target: dict, unit: dict, sign: int) -> dict:
    """`target` plus or minus `unit`, line by line; a line either side leaves blank stays as it was."""
    def add(a, b):
        return a if a is None or b is None else a + sign * b
    return {"total": add(target["total"], unit["total"]), "taxes": add(target["taxes"], unit["taxes"]),
            "by_industry": {k: add(v, unit["by_industry"][k]) for k, v in target["by_industry"].items()}}


def gap(parts: float, whole: float) -> str:
    return f"{(parts / whole - 1) * 100:+.2f}%"


class KosisGrdp(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_grdp",
        title=bi(f"지역내총생산 (GRDP) by 시군구 and industry, {YEAR}", f"시군구별, 경제활동별 지역내총생산, {YEAR}년"),
        publisher="통계청 (Statistics Korea) 지역소득 (KOSIS 101/DT_1C91) and the 16 provincial 시군구 GRDP tables on KOSIS",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Gross regional domestic product in {YEAR} at current prices (2020 base), for the 17 시도 and, from "
            "the tables each province compiles, for every 시군구, split into 16 industries plus net taxes on products. "
            "Counted where the work is done. Sejong has no 시군구 table and takes its 시도 figure.",
            f"{YEAR}년 지역내총생산(당해년가격, 2020년 기준)입니다. 17개 시도 값과, 각 시도가 작성한 표의 시군구 값을 "
            "16개 경제활동과 순생산물세로 나누어 담고 있습니다. 생산이 이루어진 곳 기준입니다. 세종은 시군구 표가 없어 "
            "시도 값을 씁니다."),
        used_for=[bi("The five yields of cities, 시도 and the nation: Gold is total GRDP; Food, Production, Science "
                     "and Culture are the value added by groups of industries",
                     "도시, 시도, 전국의 다섯 산출량: 금은 지역내총생산 전체, 식량, 생산력, 과학, 문화는 경제활동 묶음의 "
                     "부가가치"),
                  bi("GDP by industry", "경제활동별 지역내총생산")],
    )

    def fetch(self, force=False):
        kosis.download(
            self.id,
            kosis.TableRequest(*NATIONAL, periods=(str(YEAR),), add={NATIONAL_INDUSTRY_CLASS: NATIONAL_INDUSTRY_IDS}),
            NATIONAL_FILE, force=force,
        )
        for t in PROVINCE_TABLES:
            # Most provinces key their units by KOSTAT code, and the page lists only some of them by default.
            add = {kosis.ANY_CLASS: kosis.unit_code_candidates(t.fips)}
            kosis.download(self.id, kosis.TableRequest(t.org, t.tbl, periods=(str(YEAR),), add=add), t.file, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        state_name = {s["fips"]: s["name"] for s in bounds["states"]}
        files = [NATIONAL_FILE]

        national, unknown = read_table(kosis.parse_csv((self.raw_dir / NATIONAL_FILE).read_bytes()), "명목")
        if unknown:
            print(f"    ! {'/'.join(NATIONAL)}: rows not understood: {', '.join(unknown)}")
        m = kosis.match_names(f"{'/'.join(NATIONAL)} 시도", list(national), {n: f for f, n in state_name.items()}, ignore=(NATION_ROW,))
        print(f"    {m.report()}")
        states = {m.codes[name]: profile(rows) for name, rows in national.items() if name in m.codes}
        nation = profile(national[NATION_ROW])

        counties: dict[str, dict] = {}
        provinces: dict[str, dict] = {}
        moved: list[dict] = []
        for t in PROVINCE_TABLES:
            files.append(t.file)
            regions, unknown = read_table(kosis.parse_csv((self.raw_dir / t.file).read_bytes()), t.nominal)
            if unknown:
                print(f"    ! {t.org}/{t.tbl}: rows not understood: {', '.join(unknown)}")
            total_row = t.total_row or state_name[t.fips]
            units = {c["name"]: c["geoid"] for c in bounds["counties"] if c["state_fips"] == t.fips}
            moved_out = dict(t.moved_out)
            m = kosis.match_names(f"{t.org}/{t.tbl} {state_name[t.fips]}", list(regions), units,
                                  ignore=(total_row, *moved_out))
            print(f"    {m.report()}")
            for name, geoid in m.codes.items():
                counties[geoid] = profile(regions[name])
            for name, geoid in moved_out.items():
                counties[geoid] = profile(regions[name])
                moved.append({"geoid": geoid, "name": name, "from": t.fips, "to": geoid[:2]})
            if total_row not in regions:
                print(f"    ! {t.org}/{t.tbl}: no row named {total_row!r} for the 시도 total")
                continue
            provinces[t.fips] = profile(regions[total_row])
            parts = sum(counties[g]["total"] or 0 for g in [*m.codes.values(), *moved_out.values()])
            own, official = provinces[t.fips]["total"], states[t.fips]["total"]
            print(f"      Σ units {parts / 1e12:,.1f}조 vs its own 시도 row {own / 1e12:,.1f}조 ({gap(parts, own)}), "
                  f"vs DT_1C91 {official / 1e12:,.1f}조 ({gap(parts, official)})")

        # 시도 figures on the 2025-12-31 map: a unit that changed 시도 leaves one total and joins the other.
        for mv in moved:
            states[mv["from"]] = shift(states[mv["from"]], counties[mv["geoid"]], -1)
            states[mv["to"]] = shift(states[mv["to"]], counties[mv["geoid"]], +1)
            print(f"    {mv['name']} ({mv['geoid']}): {counties[mv['geoid']]['total'] / 1e12:.2f}조 moved from "
                  f"{state_name[mv['from']]} to {state_name[mv['to']]} in the 시도 figures")

        covered = {c["state_fips"] for c in bounds["counties"] if c["geoid"] in counties}
        no_table = sorted(f for f in state_name if f not in covered)
        whole_sido = [c["geoid"] for c in bounds["counties"] if c["geoid"] not in counties]
        for c in bounds["counties"]:
            if c["geoid"] not in counties and c["state_fips"] in no_table and \
                    sum(x["state_fips"] == c["state_fips"] for x in bounds["counties"]) == 1:
                counties[c["geoid"]] = states[c["state_fips"]]
        still = [f"{state_name[c['state_fips']]} {c['name']}" for c in bounds["counties"] if c["geoid"] not in counties]
        took = [f"{state_name[g[:2]]}" for g in whole_sido if g in counties]
        print(f"    {len(counties)} of {len(bounds['counties'])} 시군구 units have GRDP; took the 시도 figure: {', '.join(took) or 'none'}"
              + (f"; without GRDP: {', '.join(still)}" if still else ""))
        all_states = sum(s["total"] for s in states.values())
        print(f"    nation {nation['total'] / 1e12:,.1f}조; Σ 17 시도 {all_states / 1e12:,.1f}조 ({gap(all_states, nation['total'])}); "
              f"Σ 시군구 units {sum(c['total'] or 0 for c in counties.values()) / 1e12:,.1f}조")

        return {
            "vintage": bi(f"KOSIS 지역소득 {YEAR}, current prices (101/DT_1C91 and 16 provincial 시군구 tables)",
                          f"KOSIS 지역소득 {YEAR}년, 당해년가격 (101/DT_1C91, 시도별 시군구 표 16개)"),
            "_files": files,
            "year": YEAR,
            "industries": INDUSTRIES,
            "counties": counties,
            "provinces": provinces,
            "states": states,
            "nation": nation,
            "from_sido": [g for g in whole_sido if g in counties],
            "moved": moved,
            "tables": {t.fips: f"{t.org}/{t.tbl}" for t in PROVINCE_TABLES} | {"": "/".join(NATIONAL)},
        }
