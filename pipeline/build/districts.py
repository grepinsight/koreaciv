"""Districts: real industry specialisation as strategy-game districts, per city and per 시군구.

Jobs are workers at establishments from the 2020 economic census (kosis_economic_census): one definition
for every place, public administration included, and published for the 구 of the metropolitan cities.
A 시 or 군 uses its own row; a 특별시 or 광역시 uses its 시도 row, so nothing a 구 withholds is lost.

Location quotient (LQ) = (jobs in the district's industries ÷ all jobs in the place) ÷ (the same ratio
for the nation).

The rule (published in the file as `rule`):
* A district's score is the LQ of the sum of its industries (`ksic`).
* It **appears** when that LQ is at least MIN_LQ and it has at least MIN_JOBS jobs or MIN_SHARE of the
  place's jobs ("broad"), or when one of its listed specialities (`sub`) has an LQ of at least SPECIALTY_LQ
  with at least SPECIALTY_JOBS jobs or SPECIALTY_SHARE of the place's jobs, and never under MIN_JOBS
  ("specialty": 이천's semiconductors inside an average-sized Industrial zone).
* Districts are ranked by strength = jobs above the national norm (emp - emp / LQ), taking the larger
  of the district's and its qualifying speciality's; up to MAX_PER_CITY are kept. Ranking by jobs rather
  than by LQ stops a small, extreme speciality from outranking what most of a city does. A Harbor needs
  a footprint hex on or next to the sea.
* The Government plaza is held to GOVERNMENT_LQ, not MIN_LQ: every 군 has a county office, a police
  station and a fire station, and with few other employers they alone reach MIN_LQ in most rural 군.
* The Granary is the one district not measured in establishment jobs: a family farm is not an
  establishment. Its people are farm-household members whose main work is farming, forestry or fishing
  (kosis_farm), and its quotient is their share of (establishment jobs + those people), against the same
  national share.
* The city type `badge` comes from the strongest district, unless another listed district is extreme
  (LQ >= BADGE_LQ and >= BADGE_SHARE of the jobs), in which case the strongest such district wins. Its
  label is the speciality's nickname when one qualifies, else the district's generic nickname. A
  Government plaza in the national capital is "Capital city". No district → no badge ("diversified").
* A Granary names the city type only when farm workers are at least FARM_BADGE_SHARE of the place's jobs
  plus farm workers. Farm workers are people and the other districts are jobs, so a Granary's strength
  outranks lodging in 제주 and 강릉, which nobody would call farming towns; below the share the next
  district names the type.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from ..core.text import bi, is_bi
from ..sources import kosis_economic_census as census
from ..sources import kosis_farm
from .city_model import cities_of
from .world import COAST, OCEAN

REQUIRES = ["kosis_economic_census", "kosis_farm", "kr_boundaries", "_world", "cities.json"]
PRODUCES = ["districts.json"]

MIN_LQ = 1.25
GOVERNMENT_LQ = 2.5
MIN_JOBS = 500
MIN_SHARE = 0.01
SPECIALTY_LQ = 3.0
SPECIALTY_JOBS = 2000      # a speciality alone makes a district only when it is a real share of the place:
SPECIALTY_SHARE = 0.005    # at least this many jobs, or this share of the place's jobs
MAX_PER_CITY = 5
TOP_INDUSTRIES = 8
FARM_WORK = ("farming", "forestry", "fishing")
JOBS, FARM = "jobs", "farm"  # what a district counts: establishment jobs, or people working family farms
BADGE_LQ = 6.0
BADGE_SHARE = 0.03
FARM_BADGE_SHARE = 0.20    # a Granary names the city type only when farm workers are this share of the place

RULE_TEXT = bi(
    f"Jobs are workers at establishments in the {census.YEAR} economic census, counted where the establishment is. A "
    f"district appears when the jobs in its industries have a location quotient (the place's share of jobs in them "
    f"divided by the national share, computed by koreaciv) of at least {MIN_LQ:g} and number at least {MIN_JOBS:,} or "
    f"{MIN_SHARE:.0%} of the place's jobs, or when one of its listed specialities has a location quotient of at least "
    f"{SPECIALTY_LQ:g} with at least {SPECIALTY_JOBS:,} jobs or {SPECIALTY_SHARE:.1%} of the place's jobs (and never "
    f"fewer than {MIN_JOBS:,}). The Government plaza needs a quotient of {GOVERNMENT_LQ:g}: a county office, police and "
    f"fire station alone reach {MIN_LQ:g} in most rural 군. The Granary counts people instead of jobs: farm-household "
    f"members whose main work is farming, forestry or fishing ({kosis_farm.YEAR} census of agriculture), as a share of "
    f"establishment jobs plus those people, because a family farm is not an establishment. Districts are ranked by how "
    f"many jobs they have above the national norm (jobs minus jobs divided by the quotient); up to {MAX_PER_CITY} per "
    f"city. A Harbor also needs a city hex on or next to the sea. A 특별시 or 광역시 is measured on its 시도 row. The "
    f"city type is named after the strongest district, or after a listed district with a quotient of at least "
    f"{BADGE_LQ:g} and at least {BADGE_SHARE:.0%} of the jobs when there is one, and labelled by its speciality when "
    f"one passes; 'Capital city' goes only to a Government plaza in the national capital. A Granary names the city type "
    f"only when farm workers are at least {FARM_BADGE_SHARE:.0%} of the place's jobs plus farm workers; below that the "
    f"next district does.",
    f"일자리는 {census.YEAR}년 경제총조사의 사업체 종사자 수이며 사업체 소재지 기준입니다. 특수지구는 해당 산업의 "
    f"입지계수가 {MIN_LQ:g} 이상이고 종사자가 {MIN_JOBS:,}명 이상이거나 그 지역 일자리의 {MIN_SHARE:.0%} 이상일 때 "
    f"나타납니다. 입지계수는 그 지역의 해당 산업 일자리 비중을 전국 비중으로 나눈 값으로 koreaciv가 계산합니다. "
    f"지구에 딸린 세부 업종 가운데 하나가 입지계수 {SPECIALTY_LQ:g} 이상이면서 종사자 {SPECIALTY_JOBS:,}명 이상이거나 "
    f"일자리의 {SPECIALTY_SHARE:.1%} 이상이어도 나타나며, 이때도 종사자는 {MIN_JOBS:,}명 이상이어야 합니다. "
    f"정부 청사는 입지계수 {GOVERNMENT_LQ:g}가 필요합니다. 군청, 경찰서, 소방서만으로도 대부분의 농촌 군에서 "
    f"{MIN_LQ:g}에 이르기 때문입니다. 곡창은 일자리가 아니라 사람 수로 셉니다. 가족농은 사업체가 아니므로, 주로 농업, "
    f"임업, 어업에 종사하는 농가 가구원({kosis_farm.YEAR}년 농림어업총조사)이 사업체 일자리와 그 사람들을 합친 수에서 "
    f"차지하는 비중을 씁니다. 지구의 순위는 전국 평균을 넘는 일자리 수(일자리에서 일자리를 입지계수로 나눈 값을 뺀 것)로 "
    f"매기고 도시마다 {MAX_PER_CITY}개까지 둡니다. 항만은 도시의 육각형이 바다이거나 바다와 맞닿아 있어야 합니다. "
    f"특별시와 광역시는 시도 행으로 계산합니다. 도시 유형은 가장 강한 지구에서 따오되, 입지계수 {BADGE_LQ:g} 이상이고 "
    f"일자리의 {BADGE_SHARE:.0%} 이상인 지구가 있으면 그 지구에서 따오며, 기준을 넘는 세부 업종이 있으면 그 이름을 "
    f"붙입니다. '수도'는 수도에 있는 정부 청사에만 붙입니다. 곡창은 농림어업 종사 인구가 일자리와 그 인구를 합친 수의 "
    f"{FARM_BADGE_SHARE:.0%} 이상일 때만 도시 유형이 되고, 그보다 낮으면 다음 지구가 유형을 정합니다.",
)
COUNTY_NOTE = bi("A 시군구's districts use the same rule on its own row, without the Harbor sea test.",
                 "시군구의 특수지구는 자기 행에 같은 규칙을 적용하되 항만의 바다 조건은 보지 않습니다.")
CAPITAL_LABEL = bi("Capital city", "수도")


def _d(id, name, color, ksic, sub, badge, labels, description, caveat=None, min_lq=MIN_LQ, basis=JOBS):
    return {
        "id": id, "name": name, "icon": "d-" + id.replace("_", "-"), "color": color, "ksic": ksic,
        "sub": sub, "badge": {"id": badge[0], "label": badge[1], "labels": labels}, "min_lq": min_lq,
        "basis": basis, "description": description, "caveat": caveat,
    }


CATALOG = [
    _d("campus", bi("Campus", "캠퍼스"), "#4a7bd0", ["70", "853", "582", "62", "63"],
       {"70": bi("Research labs", "연구소"), "853": bi("Universities", "대학"), "582": bi("Software", "소프트웨어"),
        "62": bi("IT services", "IT 서비스"), "63": bi("Information services", "정보서비스")},
       ("scientific", bi("Knowledge city", "지식 도시")),
       {"70": bi("Research city", "연구 도시"), "853": bi("College town", "대학 도시"), "582": bi("Tech city", "IT 도시"),
        "62": bi("Tech city", "IT 도시"), "63": bi("Tech city", "IT 도시")},
       bi("Science and technology: research and development, universities and colleges, software, computer programming "
          "and information services (KSIC 70, 853, 582, 62, 63).",
          "과학기술 분야입니다. 연구개발업, 고등 교육기관, 소프트웨어 개발 및 공급업, 컴퓨터 프로그래밍, 정보서비스업을 "
          "합칩니다(KSIC 70, 853, 582, 62, 63).")),
    _d("commercial_hub", bi("Commercial hub", "상업 중심지"), "#d0a23a", ["K"],
       {"64": bi("Banking", "금융업"), "65": bi("Insurance", "보험업"),
        "66": bi("Securities & financial services", "증권 및 금융 서비스")},
       ("commercial", bi("Finance city", "금융 도시")),
       {"64": bi("Banking city", "은행 도시"), "65": bi("Insurance city", "보험 도시"), "66": bi("Finance city", "금융 도시")},
       bi("Finance and insurance: banks, insurers, securities and other financial services (KSIC K).",
          "금융 및 보험업입니다. 은행, 보험사, 증권사와 그 밖의 금융 서비스를 합칩니다(KSIC K).")),
    _d("industrial_zone", bi("Industrial zone", "산업 구역"), "#c2643a", ["C", "B"],
       {"261": bi("Semiconductors", "반도체"), "262": bi("Electronic components & displays", "전자부품, 디스플레이"),
        "30": bi("Motor vehicles", "자동차"), "31": bi("Ships & other transport equipment", "선박 및 기타 운송장비"),
        "24": bi("Steel & primary metals", "철강, 1차 금속"), "20": bi("Chemicals", "화학"), "19": bi("Oil refining", "정유"),
        "21": bi("Pharmaceuticals", "의약품"), "28": bi("Electrical equipment & batteries", "전기장비, 전지"),
        "29": bi("Machinery", "기계"), "10": bi("Food products", "식료품"), "13": bi("Textiles", "섬유"),
        "23": bi("Cement, glass & ceramics", "시멘트, 유리, 요업"), "05": bi("Coal mining", "석탄 광업"),
        "07": bi("Quarrying & salt", "채석, 소금")},
       ("industrial", bi("Factory town", "공업 도시")),
       {"261": bi("Semiconductor city", "반도체 도시"), "262": bi("Electronics city", "전자 도시"),
        "30": bi("Motor city", "자동차 도시"), "31": bi("Shipyard city", "조선 도시"), "24": bi("Steel city", "철강 도시"),
        "20": bi("Chemical city", "화학 도시"), "19": bi("Refinery town", "정유 도시"), "21": bi("Pharma city", "제약 도시"),
        "28": bi("Electrical-works city", "전기장비 도시"), "29": bi("Machinery city", "기계 도시"),
        "10": bi("Food-processing town", "식품 도시"), "13": bi("Textile city", "섬유 도시"),
        "23": bi("Cement & ceramics town", "시멘트, 요업 도시"), "05": bi("Coal town", "탄광 도시"),
        "07": bi("Quarry & salt-works town", "채석, 염전 도시")},
       bi("Manufacturing and mining (KSIC C and B).", "제조업과 광업입니다(KSIC C, B)."),
       bi("Shipyards are read from the whole division 31 (ships, rolling stock, aircraft): the census withholds "
          "shipbuilding alone where one or two yards dominate (Geoje). Nationally three quarters of the division is "
          "shipbuilding.",
          "조선업은 중분류 31(선박, 철도차량, 항공기) 전체로 봅니다. 조선소 한두 곳이 대부분을 차지하는 지역(거제)에서는 "
          "총조사가 선박 건조업만의 수치를 공개하지 않기 때문입니다. 전국적으로 중분류 31의 4분의 3이 선박 건조업입니다.")),
    _d("harbor", bi("Harbor", "항만"), "#2f8fb0", ["50"], {"50": bi("Shipping", "해운")},
       ("maritime", bi("Port city", "항구 도시")), {"50": bi("Port city", "항구 도시")},
       bi("Water transport: shipping lines, coastal ferries and inland water transport (KSIC 50).",
          "수상 운송업입니다. 외항 해운, 연안 여객선, 내륙 수상 운송을 합칩니다(KSIC 50)."),
       bi("Only for cities with a hex on or next to the sea. Shipping companies are counted at their offices; cargo "
          "handling in ports is not a separate industry in this table.",
          "육각형이 바다이거나 바다와 맞닿은 도시에만 나타납니다. 해운 회사는 사무실 소재지에서 집계되며, 항만 하역은 "
          "이 표에서 따로 구분되지 않습니다.")),
    _d("theater_square", bi("Theater square", "극장가"), "#a15bc4", ["90", "59", "60"],
       {"90": bi("Arts, museums & libraries", "예술, 박물관, 도서관"), "59": bi("Film, video & music", "영화, 영상, 음악"),
        "60": bi("Broadcasting", "방송")},
       ("cultural", bi("Arts city", "예술 도시")),
       {"90": bi("Arts city", "예술 도시"), "59": bi("Film city", "영화 도시"), "60": bi("Media city", "방송 도시")},
       bi("Culture and media: creative arts, museums and libraries, film and music production, broadcasters "
          "(KSIC 90, 59, 60).",
          "문화와 미디어 분야입니다. 창작 예술, 박물관과 도서관, 영화와 음악 제작, 방송업을 합칩니다(KSIC 90, 59, 60).")),
    _d("entertainment_complex", bi("Entertainment complex", "유흥 단지"), "#d0508a", ["911", "912", "55"],
       {"912": bi("Amusement parks & casinos", "유원지, 카지노"), "911": bi("Sports facilities", "스포츠 시설"),
        "55": bi("Lodging", "숙박")},
       ("entertainment", bi("Resort city", "휴양 도시")),
       {"912": bi("Amusement town", "오락 도시"), "911": bi("Sports & golf town", "스포츠 도시"),
        "55": bi("Resort town", "관광 숙박 도시")},
       bi("Leisure: sports facilities (golf, ski), amusement parks, casinos and other recreation, plus hotels and other "
          "lodging (KSIC 91, 55).",
          "여가 분야입니다. 스포츠 시설(골프장, 스키장), 유원지, 카지노와 그 밖의 오락, 호텔을 비롯한 숙박업을 "
          "합칩니다(KSIC 91, 55).")),
    _d("aerodrome", bi("Aerodrome", "비행장"), "#6a8fb8", ["51", "313"],
       {"51": bi("Airlines", "항공 운송"), "313": bi("Aircraft & spacecraft", "항공기, 우주선")},
       ("aviation", bi("Air hub", "항공 도시")), {"51": bi("Air hub", "항공 도시"), "313": bi("Aerospace city", "항공우주 도시")},
       bi("Aviation: air transport and the making of aircraft, spacecraft and their parts (KSIC 51, 313).",
          "항공 분야입니다. 항공 운송업과 항공기, 우주선 및 부품 제조업을 합칩니다(KSIC 51, 313).")),
    _d("government_plaza", bi("Government plaza", "정부 청사"), "#8a9a5b", ["O"], {},
       ("governmental", bi("Government town", "행정 도시")), {},
       bi("Public administration, defence administration and social security (KSIC O): ministries and agencies, local "
          "government, courts, police and fire services.",
          "공공 행정, 국방 및 사회보장 행정입니다(KSIC O). 중앙 부처와 소속 기관, 지방자치단체, 법원, 경찰, 소방이 "
          "여기에 듭니다."),
       bi("Central and local government are not told apart, so the bar is higher than for other districts. Uniformed "
          "troops are not counted.",
          "중앙정부와 지방정부를 구분할 수 없어서 다른 지구보다 기준을 높게 잡았습니다. 군 장병은 집계되지 않습니다."),
       min_lq=GOVERNMENT_LQ),
    _d("aqueduct", bi("Aqueduct & dam", "송수로와 댐"), "#3aa0a0", ["D"], {},
       ("utility", bi("Power town", "에너지 도시")), {},
       bi("Electricity, gas and steam supply (KSIC D): power plants, the grid and gas utilities.",
          "전기, 가스, 증기 및 공기 조절 공급업입니다(KSIC D). 발전소, 송배전, 가스 공급이 여기에 듭니다."),
       bi("Many rural 군 stand far above the national share in this section. The table does not say which establishments "
          "they are, so a Power town is not always a town with a power plant.",
          "이 대분류에서는 전국 비중을 크게 웃도는 농촌 군이 많습니다. 표만으로는 어떤 사업체인지 알 수 없으므로 에너지 "
          "도시라고 해서 반드시 발전소가 있는 것은 아닙니다.")),
    _d("granary", bi("Granary", "곡창"), "#7fa33a", [], {},
       ("agrarian", bi("Farming town", "농업 고장")), {},
       bi(f"Farming, forestry and fishing: members of farm households aged 15 and over whose main work it is "
          f"(농림어업총조사 {kosis_farm.YEAR}, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE}), counted where they live.",
          f"농업, 임업, 어업입니다. 농가의 15세 이상 가구원 가운데 주로 이 일에 종사하는 사람 수이며 거주지 "
          f"기준입니다(농림어업총조사 {kosis_farm.YEAR}년, KOSIS {kosis_farm.ORG}/{kosis_farm.TABLE})."),
       bi("People, not establishment jobs: the quotient is their share of establishment jobs plus those people. "
          f"The farm census is {kosis_farm.YEAR}, the jobs are {census.YEAR}.",
          "사업체 일자리가 아니라 사람 수입니다. 입지계수는 이 사람들이 사업체 일자리와 이 사람들을 합친 수에서 차지하는 "
          f"비중으로 계산합니다. 농림어업총조사는 {kosis_farm.YEAR}년, 일자리는 {census.YEAR}년 자료입니다."),
       basis=FARM),
]
BY_ID = {d["id"]: d for d in CATALOG}
IDS = [d["id"] for d in CATALOG]
# Industries listed in a place's "most specialised" table: every division and group fetched, plus the sections
# that have none of them inside.
TOP_CODES = census.DETAIL + ["A", "D", "E", "F", "G", "L", "N", "O", "Q", "S"]


def jobs(rec: dict, codes) -> dict:
    """{emp, suppressed}: jobs in `codes`, leaving out the ones the census withholds (`suppressed` counts
    them); emp is None when every code is withheld."""
    known = [rec.get(c) for c in codes if rec.get(c) is not None]
    return {"emp": sum(known) if known else None, "suppressed": len(codes) - len(known)}


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def lq(emp, total, nat_emp, nat_total):
    if emp is None or not total or not nat_emp or not nat_total:
        return None
    return (emp / total) / (nat_emp / nat_total)


def excess(emp, q) -> float:
    """Jobs above the national norm: emp - emp / LQ (0 when LQ <= 1)."""
    return emp * (1 - 1 / q) if emp and q and q > 1 else 0.0


def farm_workers(rec: dict | None) -> int | None:
    """People of a kosis_farm record whose main work is farming, forestry or fishing; None without a row."""
    if not rec or any(rec.get(k) is None for k in FARM_WORK):
        return None
    return sum(rec[k] for k in FARM_WORK)


def evaluate(rec: dict, nation: dict, wet: bool = True, farm: int | None = None, nat_farm: int | None = None) -> list[dict]:
    """Every district that passes the rule for one place's jobs record, strongest first (max MAX_PER_CITY).
    `farm` and `nat_farm` are the place's and the nation's farm workers (the Granary; skipped when unknown)."""
    out = []
    total, nat_total = rec.get(census.TOTAL), nation[census.TOTAL]
    if not total:
        return out
    for d in CATALOG:
        if d["id"] == "harbor" and not wet:
            continue
        if d["basis"] == FARM:
            if farm is None or not nat_farm:
                continue
            v = {"emp": farm, "suppressed": 0}
            base, nat_emp, nat_base = total + farm, nat_farm, nat_total + nat_farm
        else:
            v = jobs(rec, d["ksic"])
            base, nat_emp, nat_base = total, jobs(nation, d["ksic"])["emp"], nat_total
        if not v["emp"]:
            continue
        dlq = lq(v["emp"], base, nat_emp, nat_base)
        share = v["emp"] / base
        broad = dlq is not None and dlq >= d["min_lq"] and (v["emp"] >= MIN_JOBS or share >= MIN_SHARE)
        subs = []
        for code in d["sub"]:
            emp = rec.get(code)
            if emp is None or emp < MIN_JOBS:
                continue
            slq = lq(emp, total, nation.get(code), nat_total)
            if slq is not None and slq > 1:
                subs.append((code, slq, emp, excess(emp, slq)))
        special = [x for x in subs if x[1] >= SPECIALTY_LQ and (x[2] >= SPECIALTY_JOBS or x[2] >= SPECIALTY_SHARE * total)]
        best_sub = max(special or subs, key=lambda x: x[3], default=None)
        specialty = bool(special)
        if not (broad or specialty):
            continue
        strength = max(excess(v["emp"], dlq) if broad else 0, best_sub[3] if specialty else 0)
        out.append({
            "id": d["id"], "lq": _r(dlq, 2), "emp": v["emp"], "share": _r(share, 4),
            "sub": best_sub[0] if best_sub else None, "sub_lq": _r(best_sub[1], 2) if best_sub else None,
            "sub_emp": best_sub[2] if best_sub else None,
            "via": "broad" if broad else "specialty", "strength": round(strength),
            "suppressed": v["suppressed"], "lower_bound": v["suppressed"] > 0,
        })
    out.sort(key=lambda r: -r["strength"])
    return out[:MAX_PER_CITY]


def badge_district(dists: list[dict]) -> dict | None:
    """The district the city type is named after: the strongest, unless a listed district is extreme."""
    dists = [d for d in dists if BY_ID[d["id"]]["basis"] != FARM or (d["share"] or 0) >= FARM_BADGE_SHARE]
    if not dists:
        return None
    extreme = [d for d in dists if d["lq"] is not None and d["lq"] >= BADGE_LQ and (d["share"] or 0) >= BADGE_SHARE]
    return max(extreme, key=lambda d: d["strength"]) if extreme else dists[0]


def badge_for(best: dict | None, capital: bool = False) -> dict | None:
    if not best:
        return None
    d = BY_ID[best["id"]]
    sub = best["sub"]
    use_sub = sub is not None and best["sub_lq"] is not None and best["sub_lq"] >= SPECIALTY_LQ
    label = d["badge"]["labels"].get(sub, d["badge"]["label"]) if use_sub else d["badge"]["label"]
    if capital and d["id"] == "government_plaza":
        label = CAPITAL_LABEL
    if use_sub:
        name, times, floor = d["sub"][sub], best["sub_lq"], False
    else:
        name, times, floor = d["name"], best["lq"], bool(best.get("lower_bound"))
    farm = d["basis"] == FARM
    text = bi(f"{name.en}: {'≥' if floor else ''}{times:.1f}× the national share of {'workers' if farm else 'jobs'}",
              f"{name.ko}: {'종사 인구' if farm else '일자리'} 비중이 전국의 {times:.1f}배{' 이상' if floor else ''}")
    return {"id": d["badge"]["id"], "label": label, "district": d["id"], "text": text, "basis": "census"}


def top_industries(rec: dict, nation: dict) -> list[dict]:
    total = rec.get(census.TOTAL)
    top = []
    for code in TOP_CODES:
        emp = rec.get(code)
        if emp is None or emp < MIN_JOBS:
            continue
        ilq = lq(emp, total, nation.get(code), nation[census.TOTAL])
        if ilq is not None:
            top.append({"ksic": code, "emp": emp, "lq": _r(ilq, 2)})
    top.sort(key=lambda r: -r["lq"])
    return top[:TOP_INDUSTRIES]


def coastal_cities(cities: list[dict], world: dict) -> set[str]:
    """Ids of cities with a footprint hex that is sea or next to sea."""
    grid = HexGrid(**world["grid"])
    water = world["water"]
    out = set()
    for c in cities:
        cells = c.get("footprint") or ([c["cell"]] if c.get("cell") is not None else [])
        if any(water[n] in (OCEAN, COAST) for cell in cells for n in [cell, *grid.neighbours(cell)]):
            out.add(c["id"])
    return out


def city_row(rec: dict | None, nation: dict, wet: bool, capital: bool, farm: int | None = None,
             nat_farm: int | None = None) -> dict | None:
    """One districts.json city entry from the place's jobs record; None without one."""
    if not rec or not rec.get(census.TOTAL):
        return None
    dists = evaluate(rec, nation, wet, farm, nat_farm)
    return {"emp": rec[census.TOTAL], "farm": farm, "top": top_industries(rec, nation), "districts": dists,
            "badge": badge_for(badge_district(dists), capital)}


def city_rows(model, cities: list[dict], world: dict, data: dict, farms: dict) -> dict[str, dict | None]:
    """districts.json `cities`: one entry per city of the model, from the census row that describes it whole.
    `cities` are the cities.json rows (footprint, cell, capital)."""
    nation, nat_farm = data["nation"], farm_workers(farms["nation"])
    by_id = {c["id"]: c for c in cities}
    wet = coastal_cities(cities, world)
    out: dict[str, dict | None] = {}
    for c in model:
        level = "states" if c.whole_sido else "counties"
        key = c.state_fips if c.whole_sido else c.id
        out[c.id] = city_row(data[level].get(key), nation, c.id in wet, bool(by_id.get(c.id, {}).get("capital")),
                             farm_workers(farms[level].get(key)), nat_farm)
    return out


def speciality(row: dict | None) -> dict | None:
    """{label, lq} of a city entry's strongest named speciality: among its districts, the `sub` with the highest
    location quotient, under the name the catalogue gives it. None when no district names one."""
    named = [d for d in (row or {}).get("districts", []) if d["sub"] is not None and d["sub_lq"] is not None]
    if not named:
        return None
    best = max(named, key=lambda d: d["sub_lq"])
    return {"label": BY_ID[best["id"]]["sub"][best["sub"]], "lq": best["sub_lq"]}


def build() -> None:
    payload = load_interim_payload("kosis_economic_census")
    data = payload["data"]
    nation = data["nation"]
    bounds = load_interim("kr_boundaries")
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    farms = load_interim("kosis_farm")
    nat_farm = farm_workers(farms["nation"])
    out_cities = city_rows(cities_of(bounds), cities, load_interim("_world"), data, farms)

    out_counties = {}
    for geoid, rec in sorted(data["counties"].items()):
        if rec.get(census.TOTAL):
            dists = evaluate(rec, nation, True, farm_workers(farms["counties"].get(geoid)), nat_farm)
            out_counties[geoid] = {"emp": rec[census.TOTAL], "districts": [[d["id"], d["lq"], d["emp"]] for d in dists]}

    doc = {
        "version": 1,
        "vintage": payload["vintage"],
        "year": data["year"],
        "sources": ["kosis_economic_census", "kosis_farm"],
        "rule": {"min_lq": MIN_LQ, "government_lq": GOVERNMENT_LQ, "min_jobs": MIN_JOBS, "min_share": MIN_SHARE,
                 "specialty_lq": SPECIALTY_LQ, "specialty_jobs": SPECIALTY_JOBS, "specialty_share": SPECIALTY_SHARE,
                 "max_per_city": MAX_PER_CITY, "harbor_needs_sea": True, "badge_lq": BADGE_LQ,
                 "badge_share": BADGE_SHARE, "text": RULE_TEXT, "county_note": COUNTY_NOTE},
        "catalog": [dict(d, ksic=list(d["ksic"])) for d in CATALOG],
        "industries": {code: {"title": title, "kr_emp": nation.get(code)} for code, title in data["industries"].items()
                       if code != census.TOTAL},
        "national": {"emp": nation[census.TOTAL], "farm": nat_farm},
        "cities": out_cities,
        "counties": out_counties,
    }
    write_web("districts.json", doc)
    badges: dict[str, int] = {}
    for r in out_cities.values():
        label = r["badge"]["label"]["en"] if r and r["badge"] else "Diversified"
        badges[label] = badges.get(label, 0) + 1
    print(f"    {len(out_cities)} cities, {len(out_counties)} 시군구; city types: "
          + ", ".join(f"{k} {v}" for k, v in sorted(badges.items(), key=lambda kv: -kv[1])))


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    p = web_dir / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json: missing (optional, skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"districts.json: {m}"))  # noqa: E731
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        return [("FAIL", f"districts.json: invalid JSON ({exc})")]
    if not isinstance(doc, dict):
        return [("FAIL", "districts.json: top level is not an object")]
    for k in ("version", "vintage", "year", "sources", "rule", "catalog", "industries", "national", "cities", "counties"):
        if k not in doc:
            bad(f"missing key {k!r}")
    if out:
        return out
    sp = web_dir / "sources.json"
    if sp.exists() and isinstance(doc["sources"], list):
        try:
            known = {x.get("id") for x in json.loads(sp.read_text()) if isinstance(x, dict)}
        except (ValueError, AttributeError):
            known = None
        if known is not None and set(doc["sources"]) - known:
            out.append(("WARN", f"districts.json: sources missing from sources.json: {sorted(set(doc['sources']) - known)}"))
    if doc["version"] != 1:
        bad(f"version {doc['version']!r} != 1")
    if not isinstance(doc["sources"], list) or not doc["sources"]:
        bad("sources must be a non-empty list")
    if not isinstance(doc["rule"], dict) or not is_bi(doc["rule"].get("text")):
        bad("rule.text missing")
    cat = doc["catalog"]
    ids = [d.get("id") for d in cat] if isinstance(cat, list) else []
    if ids != IDS:
        bad(f"catalog ids {ids} != {IDS}")
    industries = doc["industries"] if isinstance(doc["industries"], dict) else {}
    for d in cat if isinstance(cat, list) else []:
        for k in ("name", "icon", "color", "ksic", "sub", "badge", "description"):
            if k not in d:
                bad(f"catalog {d.get('id')}: missing {k!r}")
        for code in [*d.get("ksic", []), *d.get("sub", {})]:
            if code not in industries:
                bad(f"catalog {d.get('id')}: KSIC {code!r} is not in industries")
    cities_path = web_dir / "cities.json"
    city_ids = None
    if cities_path.exists():
        try:
            city_ids = {c.get("id") for c in json.loads(cities_path.read_text()) if isinstance(c, dict)}
        except (ValueError, TypeError, AttributeError):
            city_ids = None
    cities = doc["cities"] if isinstance(doc["cities"], dict) else {}
    if city_ids is not None:
        missing = city_ids - set(cities)
        extra = set(cities) - city_ids
        if missing:
            bad(f"{len(missing)} cities.json ids missing, e.g. {sorted(missing)[:3]}")
        if extra:
            bad(f"{len(extra)} ids not in cities.json, e.g. {sorted(extra)[:3]}")
    n_null = n_badge = n_lower = 0
    counts = {i: 0 for i in IDS}
    for cid, row in cities.items():
        if row is None:
            n_null += 1
            continue
        if not isinstance(row.get("emp"), (int, float)) or row["emp"] <= 0:
            bad(f"city {cid}: emp must be a positive number")
        dl = row.get("districts")
        if not isinstance(dl, list) or len(dl) > MAX_PER_CITY:
            bad(f"city {cid}: districts must be a list of at most {MAX_PER_CITY}")
            continue
        for d in dl:
            if d.get("id") not in counts:
                bad(f"city {cid}: unknown district {d.get('id')!r}")
                continue
            counts[d["id"]] += 1
            if d.get("emp") is None or d["emp"] <= 0:
                bad(f"city {cid}: district {d['id']} without jobs")
            if d.get("lower_bound") != (d.get("suppressed", 0) > 0):
                bad(f"city {cid}: district {d['id']} lower_bound disagrees with suppressed")
            if d.get("lower_bound"):
                n_lower += 1
        for t in row.get("top") or []:
            if t.get("ksic") not in industries:
                bad(f"city {cid}: top industry {t.get('ksic')!r} not in industries")
        b = row.get("badge")
        if b is not None:
            n_badge += 1
            if not dl or b.get("district") not in {d.get("id") for d in dl}:
                bad(f"city {cid}: badge does not name one of its districts")
        elif badge_district(dl) is not None:
            bad(f"city {cid}: districts but no badge")
    for geoid, row in (doc["counties"] or {}).items():
        if not isinstance(row, dict) or not isinstance(row.get("districts"), list):
            bad(f"시군구 {geoid}: needs a districts list (empty when none passes)")
    cities_path = Path(web_dir) / "cities.json"
    n_named = None
    if cities_path.exists():
        rows = json.loads(cities_path.read_text())
        n_named = 0
        for c in rows if isinstance(rows, list) else []:
            if c.get("id") not in cities:
                continue
            expected = speciality(cities[c["id"]])
            n_named += expected is not None
            if c.get("speciality") != expected:
                bad(f"city {c['id']}: cities.json speciality {c.get('speciality')!r} is not its strongest named "
                    f"speciality here ({expected!r})")
    if any(lv == "FAIL" for lv, _ in out):
        return out[:50]
    if n_named is not None:
        out.append(("PASS", f"cities.json: {n_named} cities carry the speciality their districts name"))
    out.append(("PASS", f"districts.json: {len(cities)} cities ({n_null} without jobs data), {n_badge} with a city "
                        f"type, {len(doc['counties'])} 시군구"))
    out.append(("NOTE", "districts.json: cities per district: " + ", ".join(f"{k} {v}" for k, v in counts.items())))
    out.append(("NOTE", f"districts.json: {n_lower} city districts are lower bounds (a withheld industry left out)"))
    return out
