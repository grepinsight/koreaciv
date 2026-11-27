"""Workers at establishments by industry and 시군구, 2020, from 경제총조사 (the economic census, every five years).

The census counts every establishment: all 20 KSIC sections including public administration, the divisions
and groups inside them (semiconductors, shipbuilding, lodging), and the 구 and 군 of the metropolitan cities.
It is the one source of workers by industry: the panels' job counts and industry specialisation (districts),
where one definition for every place matters more than the year. The 2025 census is not published yet.

One download per 시도 (the table's 시도 row and its 시군구) plus one for the nation. The table page lists
the sections only; divisions and groups are asked for by their bare KSIC number ("26", "261"), 시군구 by
KOSTAT code. The CSV names industries in Korean with no codes: INDUSTRIES holds each label as the table
writes it, and a label it does not know is reported.

The census is on the 2020 map. 군위군 is listed in 경북; it is placed in 대구, and taken out of 경북's row
and added to 대구's, so every 시도 row describes the 2025-12-31 map.

A cell the census withholds (one or two establishments) is null, never zero.
"""

from __future__ import annotations

import re

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import Bi, bi
from ._licences import KOSIS_GUIDE
from . import _units

YEAR = 2020
ORG, TABLE = "101", "DT_2KI2010"
REGION_CLASS, INDUSTRY_CLASS = "B", "A"
WORKERS_ITEM = "T20"  # 종사자수
NATION_ID = "00"
TOTAL = "total"

# code → (label in the table, English title). Sections by letter, divisions and groups by KSIC number
# (10th revision). Only the divisions and groups a district or a city type can be named after are listed.
INDUSTRIES = {
    TOTAL: ("전산업", "All industries"),
    "A": ("농업, 임업 및 어업(01~03)", "Agriculture, forestry & fishing (companies and cooperatives)"),
    "B": ("광업(05~08)", "Mining & quarrying"),
    "C": ("제조업(10~34)", "Manufacturing"),
    "D": ("전기, 가스, 증기 및 공기조절 공급업(35)", "Electricity, gas & steam"),
    "E": ("수도, 하수 및 폐기물 처리, 원료 재생업(36 ~ 39)", "Water, sewage, waste & recycling"),
    "F": ("건설업(41~42)", "Construction"),
    "G": ("도매 및 소매업(45~47)", "Wholesale & retail trade"),
    "H": ("운수 및 창고업(49~52)", "Transportation & storage"),
    "I": ("숙박 및 음식점업(55~56)", "Accommodation & food services"),
    "J": ("정보통신업(58~63)", "Information & communications"),
    "K": ("금융 및 보험업(64~66)", "Finance & insurance"),
    "L": ("부동산업(68)", "Real estate"),
    "M": ("전문, 과학 및 기술 서비스업(70~73)", "Professional, scientific & technical services"),
    "N": ("사업시설 관리, 사업 지원 및 임대 서비스업(74~76)", "Business facilities management & support services"),
    "O": ("공공행정, 국방 및 사회보장 행정(84)", "Public administration, defence & social security"),
    "P": ("교육 서비스업(85)", "Education"),
    "Q": ("보건업 및 사회복지 서비스업(86~87)", "Health & social work"),
    "R": ("예술, 스포츠 및 여가관련 서비스업(90~91)", "Arts, sports & recreation"),
    "S": ("협회 및 단체, 수리 및 기타 개인 서비스업(94~96)", "Associations, repair & other personal services"),
    "05": ("석탄, 원유 및 천연가스 광업", "Coal mining"),
    "07": ("비금속광물 광업; 연료용 제외", "Quarrying of stone, sand & salt"),
    "10": ("식료품 제조업", "Food products"),
    "13": ("섬유제품 제조업; 의복제외", "Textiles"),
    "19": ("코크스, 연탄 및 석유정제품 제조업", "Coke & refined petroleum"),
    "20": ("화학물질 및 화학제품 제조업; 의약품 제외", "Chemicals"),
    "21": ("의료용 물질 및 의약품 제조업", "Pharmaceuticals"),
    "23": ("비금속 광물제품 제조업", "Cement, glass & ceramics"),
    "24": ("1차 금속 제조업", "Steel & primary metals"),
    "261": ("반도체 제조업", "Semiconductors"),
    "262": ("전자부품 제조업", "Electronic components & displays"),
    "28": ("전기장비 제조업", "Electrical equipment & batteries"),
    "29": ("기타 기계 및 장비 제조업", "Machinery"),
    "30": ("자동차 및 트레일러 제조업", "Motor vehicles & parts"),
    "31": ("기타 운송장비 제조업", "Ships & other transport equipment"),
    "311": ("선박 및 보트 건조업", "Shipbuilding"),
    "313": ("항공기, 우주선 및 부품 제조업", "Aircraft & spacecraft"),
    "50": ("수상 운송업", "Water transport"),
    "51": ("항공 운송업", "Air transport"),
    "529": ("기타 운송관련 서비스업", "Port, airport & freight services"),
    "55": ("숙박업", "Lodging"),
    "582": ("소프트웨어 개발 및 공급업", "Software"),
    "59": ("영상ㆍ오디오 기록물 제작 및 배급업", "Film, video & music production"),
    "60": ("방송업", "Broadcasting"),
    "62": ("컴퓨터 프로그래밍, 시스템 통합 및 관리업", "Computer programming & IT services"),
    "63": ("정보서비스업", "Information services"),
    "64": ("금융업", "Banking"),
    "65": ("보험 및 연금업", "Insurance & pensions"),
    "66": ("금융 및 보험 관련 서비스업", "Securities & financial services"),
    "70": ("연구개발업", "Research & development"),
    "853": ("고등 교육기관", "Universities & colleges"),
    "90": ("창작, 예술 및 여가관련 서비스업", "Creative arts, museums & libraries"),
    "911": ("스포츠 서비스업", "Sports facilities"),
    "912": ("유원지 및 기타 오락관련 서비스업", "Amusement parks, casinos & other recreation"),
}
_RANGE = re.compile(r"\s*\(\d+(\s*~\s*\d+)?\)$")
_KO_NOTE = {"A": " (법인과 조합)"}  # the same caveat the English title of the section carries


def title(code: str) -> Bi:
    """An industry's name in both languages: the English title, and the table's own KSIC label without its
    code range (the label's ㆍ, a dot the writing rules ban, becomes a comma)."""
    label, english = INDUSTRIES[code]
    return bi(english, _RANGE.sub("", label).replace("ㆍ", ", ") + _KO_NOTE.get(code, ""))


SECTIONS = [c for c in INDUSTRIES if c != TOTAL and c.isalpha()]
DETAIL = [c for c in INDUSTRIES if c.isdigit()]
CODE_OF = {kosis.squash(label): code for code, (label, _) in INDUSTRIES.items()}
# (old 시도, new 시도, unit geoid) for a unit the 2020 census lists in another 시도 than today's map.
MOVED = (("47", "27", "27720"),)


def file_of(fips: str) -> str:
    """One file per 시도. The name carries how many industries were asked for, so a longer list is a new
    download and never a stale cache."""
    return f"workers_{fips}_{YEAR}_{len(INDUSTRIES)}.csv"


NATION_FILE = file_of("nation")


def read_regions(grid: kosis.Grid) -> tuple[list[tuple[str, dict]], list[str]]:
    """([(region name, {code: workers or None})] in table order, industry labels not understood)."""
    col = grid.column(str(YEAR), "종사자수")
    out: list[tuple[str, dict]] = []
    unknown: list[str] = []
    for labels, values in grid.rows:
        if not out or out[-1][0] != labels[0]:
            out.append((labels[0], {}))
        code = CODE_OF.get(kosis.squash(labels[1]))
        if code is None:
            if labels[1] not in unknown:
                unknown.append(labels[1])
            continue
        out[-1][1][code] = round(values[col]) if values[col] is not None else None
    return out, unknown


def shift(target: dict, unit: dict, sign: int) -> dict:
    """`target` plus or minus `unit`, code by code; a code either side withholds stays as it was."""
    return {code: (v if v is None or unit.get(code) is None else v + sign * unit[code]) for code, v in target.items()}


class KosisEconomicCensus(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_economic_census",
        title=bi(f"경제총조사 (economic census), {YEAR}: workers by industry and 시군구",
                 f"경제총조사 {YEAR}년: 시군구별, 산업별 종사자 수"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/{TABLE}",
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"People working at establishments in {YEAR}, counted where the establishment is, for every 시군구 "
            "including the 구 of the metropolitan cities: the 20 KSIC sections (public administration included) and "
            f"{len(DETAIL)} divisions and groups inside them. Family farms are not establishments, so farming is almost "
            "absent. The census is taken every five years; the 2025 one is not published yet.",
            f"{YEAR}년 사업체 종사자 수이며 사업체 소재지 기준입니다. 광역시의 구를 포함한 모든 시군구에 대해 KSIC 대분류 "
            f"20개(공공 행정 포함)와 그 아래 중분류, 소분류 {len(DETAIL)}개를 담고 있습니다. 가족농은 사업체가 아니어서 "
            "농업은 거의 잡히지 않습니다. 조사는 5년마다 하며 2025년 결과는 아직 공표되지 않았습니다."),
        used_for=[bi("Workers by industry in city and 시도 panels", "도시와 시도 패널의 산업별 종사자 수"),
                  bi("City View districts and city types", "도시 화면의 특수지구와 도시 유형"),
                  bi("Industry specialisation in the Economy advisor", "경제 조언자의 산업 특화도")],
    )

    def fetch(self, force=False):
        common = {"periods": (str(YEAR),), "items": (WORKERS_ITEM,)}
        kosis.download(self.id, kosis.TableRequest(
            ORG, TABLE, keep={REGION_CLASS: (NATION_ID,)}, add={INDUSTRY_CLASS: tuple(DETAIL)}, **common), NATION_FILE, force=force)
        for fips, kostat in kosis.KOSTAT_SIDO.items():
            req = kosis.TableRequest(ORG, TABLE, keep={REGION_CLASS: (kostat,)},
                                     add={REGION_CLASS: kosis.unit_code_candidates(fips), INDUSTRY_CLASS: tuple(DETAIL)}, **common)
            kosis.download(self.id, req, file_of(fips), force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        names = {c["geoid"]: c["name"] for c in bounds["counties"]}
        regions, unknown = read_regions(kosis.parse_csv((self.raw_dir / NATION_FILE).read_bytes()))
        nation = regions[0][1]
        absent = [c for c in INDUSTRIES if c not in nation]
        rows = []
        for fips in kosis.KOSTAT_SIDO:
            part, bad = read_regions(kosis.parse_csv((self.raw_dir / file_of(fips)).read_bytes()))
            unknown += [b for b in bad if b not in unknown]
            rows += list(_units.below_parent(part, lambda r: r[0], bounds))
        placed = _units.place(f"{ORG}/{TABLE}", rows, bounds)
        print(f"    {placed.report()}")
        if unknown:
            print(f"    ! industry rows not understood: {', '.join(unknown)}")
        if absent:
            print(f"    ! industries the table did not return: {', '.join(absent)}")
        counties = {g: r[1] for g, r in placed.counties.items()}
        states = {f: r[1] for f, r in placed.states.items()}
        for old, new, geoid in MOVED:
            if geoid in counties and old in states and new in states:
                states[old] = shift(states[old], counties[geoid], -1)
                states[new] = shift(states[new], counties[geoid], +1)
                print(f"    {names[geoid]} ({counties[geoid][TOTAL]:,} workers) counted in 시도 {new}, not {old}")
        parts = sum(c[TOTAL] or 0 for c in counties.values())
        withheld = sum(1 for c in counties.values() for code in INDUSTRIES if c.get(code) is None)
        print(f"    Σ units {parts:,} workers vs the national row {nation[TOTAL]:,} ({(parts / nation[TOTAL] - 1) * 100:+.2f}%); "
              f"{withheld:,} of {len(counties) * len(INDUSTRIES):,} unit cells withheld")
        return {
            "vintage": bi(f"경제총조사 {YEAR} (KOSIS {ORG}/{TABLE})", f"경제총조사 {YEAR}년 (KOSIS {ORG}/{TABLE})"),
            "_files": [NATION_FILE] + [file_of(f) for f in kosis.KOSTAT_SIDO],
            "year": YEAR,
            "industries": {code: title(code) for code in INDUSTRIES},
            "sections": SECTIONS,
            "detail": DETAIL,
            "counties": counties,
            "states": states,
            "nation": nation,
        }
