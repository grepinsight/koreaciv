"""Workers by industry (KSIC sections), 2024, from 사업체노동실태현황 (고용노동부), which is built on 전국사업체조사.

Two tables with one layout: the 153 시 and 군 of the nine 도 (with a row per 도), and the eight 특별시, 광역시 and
세종 as wholes. Together they give every city and every 시도 the same 18 sections. The 구 and 군 inside the
metropolitan cities are in the second table too, but their member ids are not listed by the page and follow
no pattern that could be guessed, so they are not fetched.

The survey counts people working at establishments, where the establishment is. It leaves out public
administration (section O), households as employers (T), and most farming: a family farm is not an
establishment, so section A here is farm companies and cooperatives only.

It is narrower than the census it is built on. In 2024 it counts 19.2 million workers; 전국사업체조사 itself
(KOSIS 101/DT_1K52F01, 시도 only) counts 25.6 million. Besides the 0.9 million of section O, the gap is in
education (0.9 of 1.7 million), wholesale and retail (2.3 of 3.6), transport (0.8 of 1.5) and utilities (66
of 213 thousand). The census table has no 시군 level reachable without a key, so the survey is used for
every city and 시도 alike: one definition everywhere, at three quarters of the census's coverage.
"""

from __future__ import annotations

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE

YEAR = 2024
ORG = "118"
PROVINCES_TABLE, PROVINCES_FILE = "DT_118N_SAUPM78", f"jobs_sigun_{YEAR}.csv"
METROS_TABLE, METROS_FILE = "DT_118N_SAUPM75", f"jobs_metro_{YEAR}.csv"
WORKERS_ITEM = "16118ED_9A"       # 총종사자수_계
ALL_SIZES = {"15118SIZES_07": ("15118SIZES_0700",)}  # 전규모
PROVINCE_ROW = "소계"             # the 도's own row in the 시군 table
ALL_INDUSTRIES = "전체"
# The page lists the nine 도 only. A 시 or 군 is "2017zone_" + the 도's two digits + a serial; unknown ids are
# ignored by the server, so every serial up to SERIALS is offered.
PROVINCE_CLASS = "2017ZONE_1"
PROVINCE_PREFIXES = range(31, 40)
SERIALS = 70

# KSIC section letter → (key, English label).
SECTIONS = {
    "A": ("agriculture", bi("Agriculture, forestry & fishing (KSIC A; companies and cooperatives only)",
                            "농업, 임업 및 어업 (KSIC A, 법인과 조합만)")),
    "B": ("mining", bi("Mining & quarrying (B)", "광업 (B)")),
    "C": ("manufacturing", bi("Manufacturing (C)", "제조업 (C)")),
    "D": ("utilities", bi("Electricity, gas & steam (D)", "전기, 가스, 증기 및 공기 조절 공급업 (D)")),
    "E": ("water_waste", bi("Water, sewage, waste & recycling (E)", "수도, 하수 및 폐기물 처리, 원료 재생업 (E)")),
    "F": ("construction", bi("Construction (F)", "건설업 (F)")),
    "G": ("trade", bi("Wholesale & retail trade (G)", "도매 및 소매업 (G)")),
    "H": ("transportation", bi("Transportation & storage (H)", "운수 및 창고업 (H)")),
    "I": ("accommodation", bi("Accommodation & food services (I)", "숙박 및 음식점업 (I)")),
    "J": ("information", bi("Information & communications (J)", "정보통신업 (J)")),
    "K": ("finance", bi("Finance & insurance (K)", "금융 및 보험업 (K)")),
    "L": ("real_estate", bi("Real estate (L)", "부동산업 (L)")),
    "M": ("professional", bi("Professional, scientific & technical services (M)", "전문, 과학 및 기술 서비스업 (M)")),
    "N": ("admin", bi("Business facilities management & support services (N)",
                      "사업시설 관리, 사업 지원 및 임대 서비스업 (N)")),
    "P": ("education", bi("Education (P)", "교육 서비스업 (P)")),
    "Q": ("health", bi("Health & social work (Q)", "보건업 및 사회복지 서비스업 (Q)")),
    "R": ("arts", bi("Arts, sports & recreation (R)", "예술, 스포츠 및 여가관련 서비스업 (R)")),
    "S": ("other", bi("Associations, repair & other personal services (S)", "협회 및 단체, 수리 및 기타 개인 서비스업 (S)")),
}
TOTAL = "total"


def section_key(label: str) -> str | None:
    """'C.제조업(10~34)' → 'manufacturing'; '전체' → 'total'."""
    if label == ALL_INDUSTRIES:
        return TOTAL
    letter, dot, _ = label.partition(".")
    return SECTIONS[letter][0] if dot and letter in SECTIONS else None


def profile(rows: dict[str, float]) -> dict:
    return {"total": round(rows[TOTAL]) if TOTAL in rows else None,
            "by_section": {key: (round(rows[key]) if key in rows else None) for key, _ in SECTIONS.values()}}


def read_table(grid: kosis.Grid, region_columns: int) -> tuple[dict[tuple[str, ...], dict[str, float]], list[str]]:
    """{region labels: {key: workers}}; the industry label follows the region columns. Returns the regions and
    the industry labels that are not a known section."""
    col = grid.column(str(YEAR), "총종사자수_계")
    out: dict[tuple[str, ...], dict[str, float]] = {}
    unknown: list[str] = []
    for labels, values in grid.rows:
        key = section_key(labels[region_columns])
        if key is None:
            if labels[region_columns] not in unknown:
                unknown.append(labels[region_columns])
            continue
        if values[col] is not None:
            out.setdefault(labels[:region_columns], {})[key] = values[col]
    return out, unknown


class KosisJobs(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_jobs",
        title=bi(f"사업체노동실태현황 (workers at establishments by industry), {YEAR}", f"사업체노동실태현황, {YEAR}년"),
        publisher="고용노동부 (Ministry of Employment and Labor), from Statistics Korea's 전국사업체조사; KOSIS "
        f"{ORG}/{PROVINCES_TABLE} and {ORG}/{METROS_TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"People working at establishments in {YEAR}, by KSIC section (18 sections), counted where the "
            "establishment is: for the 153 시 and 군 of the nine 도, and for each 특별시, 광역시 and 세종 as a whole. Public "
            "administration (section O) and households as employers are outside the survey, and family farms are not "
            "establishments, so farming is almost absent from it. The survey counts about three quarters of the workers "
            "in the full 전국사업체조사 (19.2 million of 25.6 million in 2024); education, trade and transport are counted well "
            "below the census.",
            f"{YEAR}년 사업체 종사자 수를 KSIC 대분류(18개)별로 나눈 표이며 사업체 소재지 기준입니다. 아홉 개 도의 "
            "153개 시와 군, 그리고 특별시, 광역시, 세종 각각의 전체 값을 담고 있습니다. 공공 행정(대분류 O)과 가구 내 "
            "고용은 조사 대상이 아니고 가족농은 사업체가 아니어서 농업은 거의 잡히지 않습니다. 이 조사는 전국사업체조사 "
            "종사자의 약 4분의 3을 집계합니다(2024년 2,560만 명 가운데 1,920만 명). 교육, "
            "도소매, 운수 분야는 전국사업체조사보다 훨씬 적게 잡힙니다."),
        used_for=[bi("Production, Science and Culture yields", "생산력, 과학, 문화 산출량"),
                  bi("Workers by industry in city and 시도 panels", "도시와 시도 패널의 산업별 종사자 수")],
    )

    def fetch(self, force=False):
        guesses = tuple(f"2017zone_{p}{n:02d}" for p in PROVINCE_PREFIXES for n in range(SERIALS))
        common = {"periods": (str(YEAR),), "items": (WORKERS_ITEM,), "keep": ALL_SIZES}
        kosis.download(self.id, kosis.TableRequest(ORG, PROVINCES_TABLE, add={PROVINCE_CLASS: guesses}, **common),
                       PROVINCES_FILE, force=force)
        kosis.download(self.id, kosis.TableRequest(ORG, METROS_TABLE, **common), METROS_FILE, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        state_code = {s["name"]: s["fips"] for s in bounds["states"]}

        metros, unknown = read_table(kosis.parse_csv((self.raw_dir / METROS_FILE).read_bytes()), 1)
        provinces, unknown2 = read_table(kosis.parse_csv((self.raw_dir / PROVINCES_FILE).read_bytes()), 2)
        for table, bad in ((METROS_TABLE, unknown), (PROVINCES_TABLE, unknown2)):
            if bad:
                print(f"    ! {ORG}/{table}: industry rows not understood: {', '.join(bad)}")

        states: dict[str, dict] = {}
        m = kosis.match_names(f"{ORG}/{METROS_TABLE} 특별시, 광역시, 세종", [k[0] for k in metros],
                              {n: f for n, f in state_code.items()})
        m.missing = []  # the nine 도 are in the other table; the sum below reports all 17
        print(f"    {m.report()}")
        for (name,), rows in metros.items():
            if name in m.codes:
                states[m.codes[name]] = profile(rows)

        counties: dict[str, dict] = {}
        by_province: dict[str, dict[str, dict]] = {}
        for (province, unit), rows in provinces.items():
            by_province.setdefault(province, {})[unit] = rows
        for province, units in by_province.items():
            fips = state_code.get(province)
            if fips is None:
                print(f"    ! {ORG}/{PROVINCES_TABLE}: {province!r} is no 시도 of the admin table; its rows are dropped: {', '.join(units)}")
                continue
            known = {c["name"]: c["geoid"] for c in bounds["counties"] if c["state_fips"] == fips}
            m = kosis.match_names(f"{ORG}/{PROVINCES_TABLE} {province}", list(units), known, ignore=(PROVINCE_ROW,))
            print(f"    {m.report()}")
            for name, geoid in m.codes.items():
                counties[geoid] = profile(units[name])
            if PROVINCE_ROW in units:
                states[fips] = profile(units[PROVINCE_ROW])
                parts = sum(counties[g]["total"] or 0 for g in m.codes.values())
                if parts != states[fips]["total"]:
                    print(f"      Σ 시군 {parts:,} vs the 도 row {states[fips]['total']:,} ({(parts / states[fips]['total'] - 1) * 100:+.2f}%)")

        missing = [s["name"] for s in bounds["states"] if s["fips"] not in states]
        print(f"    {len(states)} of {len(bounds['states'])} 시도 and {len(counties)} 시군 have workers by section"
              + (f"; 시도 without: {', '.join(missing)}" if missing else "")
              + f"; all 시도 together {sum(s['total'] for s in states.values()):,} workers")
        return {
            "vintage": bi(f"사업체노동실태현황 {YEAR} (KOSIS {ORG}/{PROVINCES_TABLE}, {ORG}/{METROS_TABLE})",
                          f"사업체노동실태현황 {YEAR}년 (KOSIS {ORG}/{PROVINCES_TABLE}, {ORG}/{METROS_TABLE})"),
            "_files": [PROVINCES_FILE, METROS_FILE],
            "year": YEAR,
            "sections": {key: label for key, label in SECTIONS.values()},
            "counties": counties,
            "states": states,
        }
