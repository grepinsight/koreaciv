"""Housing, health, local finance and doctors: the 시군구 measures of four sources, defined once.

counties.py takes its Explorer columns from `fields`, lenses.py its lenses from `lenses`, and `check`
validates both files. Every measure is a share or a rate of the unit itself: a city with 일반구 gets the
ratio of its summed counts, never a mean of its 구's ratios.

A lens ships only when at least MIN_COVERAGE of the units have a value, or when the units without one are
missing by design (ABSENT_BY_DESIGN) and no other is missing.

Helper module: no build() here.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim
from ..core.text import Bi, bi
from ..sources import hira_doctors, kdca_health, kosis_fiscal, kosis_housing

REQUIRES = ["kosis_housing", "kdca_health", "kosis_fiscal", "hira_doctors"]
GROUPS = [
    {"id": "housing", "name": bi("Housing", "주거")},
    {"id": "health", "name": bi("Health", "건강")},
]
MIN_COVERAGE = 0.95
# Column → {geoid: name} of the units that have no value because the thing measured does not exist there.
ABSENT_BY_DESIGN = {"fiscal_independence": kosis_fiscal.NO_BUDGET}
MONTHLY_RENT = ("monthly_deposit", "monthly_no_deposit", "sagulse")
PERCENT = 100

_COMPUTED = bi("Computed by koreaciv from the cited table.", "인용한 표로 koreaciv가 계산한 값입니다.")
_OF_HOMES = bi("of homes", "주택 대비")
_OF_HOUSEHOLDS = bi("of households", "일반가구 대비")
_OF_ADULTS = bi(f"of adults {kdca_health.ADULT_FROM}+", f"만 {kdca_health.ADULT_FROM}세 이상 성인 대비")
_HOUSING_YEAR = kosis_housing.YEAR
_REGISTER = bi(f"통계청 인구주택총조사 {_HOUSING_YEAR}, register census of 1 November",
               f"통계청 인구주택총조사 {_HOUSING_YEAR}년, 11월 1일 기준 등록센서스")
_SAMPLE = bi(f"통계청 인구주택총조사 {_HOUSING_YEAR}, 20% sample", f"통계청 인구주택총조사 {_HOUSING_YEAR}년, 20% 표본")
_HOME_MEANS = bi(
    "A home (주택) is one of the five kinds the census lists: 단독주택, 아파트, 연립주택, 다세대주택 and 비주거용 건물 내 "
    "주택. 오피스텔 and other 주택 이외의 거처 are not homes, and a 다가구 house is one kind of 단독주택.",
    "주택은 총조사가 꼽는 다섯 종류, 곧 단독주택, 아파트, 연립주택, 다세대주택, 비주거용 건물 내 주택입니다. 오피스텔 등 "
    "주택 이외의 거처는 주택이 아니며 다가구주택은 단독주택의 한 종류입니다.")
_HOUSEHOLD_MEANS = bi(
    "Ordinary households (일반가구) are families, families living with others, one-person households and five or "
    "fewer unrelated people living together. The table's footnote leaves out 집단가구 (six or more unrelated people, "
    "and institutions such as dormitories and care facilities) and 외국인가구; a foreigner living in an ordinary "
    "household is counted.",
    "일반가구는 가족으로 이루어진 가구, 가족과 남남이 함께 사는 가구, 1인 가구, 가족이 아닌 남남끼리 함께 사는 5인 "
    "이하의 가구입니다. 표의 주석에 따르면 집단가구(6인 이상 비친족 가구, 기숙사나 사회시설 같은 집단시설가구)와 "
    "외국인가구는 제외하고, 일반가구 안의 외국인은 포함합니다.")
_SAMPLE_ERROR = bi("A small 군's figure carries sampling error.", "작은 군의 값에는 표본오차가 있습니다.")


def _ref(key: str) -> str:
    return kosis_housing.BY_KEY[key].ref


class Living:
    """The four interims, read once; `raw(geoid)` is what they know about one 시군구."""

    def __init__(self):
        self.housing = load_interim("kosis_housing")
        self.health = load_interim("kdca_health")
        self.fiscal = load_interim("kosis_fiscal")["counties"]
        self.doctors = load_interim("hira_doctors")["counties"]

    def raw(self, geoid: str) -> dict:
        return {
            **{t.key: self.housing[t.key]["counties"].get(geoid) for t in kosis_housing.TABLES},
            "health": {i.key: self.health[i.key]["counties"].get(geoid) for i in kdca_health.INDICATORS},
            "fiscal": self.fiscal.get(geoid),
            "doctors": self.doctors.get(geoid),
        }


def ratio(num_rec: dict | None, keys, den_rec: dict | None, total: str = "total") -> float | None:
    """Σ num_rec[keys] ÷ den_rec[total]: a share recomputed from the unit's counts. None when either table has
    no row for the unit or lacks a part."""
    if not num_rec or not den_rec or not den_rec.get(total) or any(num_rec.get(k) is None for k in keys):
        return None
    return sum(num_rec[k] for k in keys) / den_rec[total]


def percent(rec: dict | None, key: str = "rate") -> float | None:
    """A published percentage as a fraction (the `pct` format)."""
    return rec[key] / PERCENT if rec and rec.get(key) is not None else None


def per_1000(count: float | None, residents: float | None) -> float | None:
    return count / residents * 1000 if count is not None and residents else None


def _health_field(Field, key: str, column: str, label: Bi, higher_is: str, what: Bi, extra: Bi):
    ind = kdca_health.BY_KEY[key]
    year = kdca_health.YEAR
    return Field(column, label, "pct", _OF_ADULTS, higher_is, "kdca_health", bi(
        f"{what.en}: the crude rate (조율) of {year} (질병관리청 지역사회건강조사, {ind.ref}). The survey's definition: "
        f"\"{ind.definition}\". The agency's own figure, shown as a fraction. A survey estimate from about "
        f"{kdca_health.RESPONDENTS} adults aged {kdca_health.ADULT_FROM} and over per 시군구: the table's standard error "
        f"is {ind.typical_se} percentage points for the median 시군구, a 95% margin of about "
        f"{kdca_health.margin95(ind.typical_se):.1f} points either way, so a small gap between two places can be chance. "
        f"Not adjusted for age. {extra.en}",
        f"{what.ko}입니다. {year}년 조율입니다(질병관리청 지역사회건강조사, {ind.ref}). 조사의 정의는 \"{ind.definition}\"입니다. "
        f"작성기관이 공표한 수치를 비율로 나타냈습니다. 시군구마다 만 {kdca_health.ADULT_FROM}세 이상 성인 약 "
        f"{kdca_health.RESPONDENTS}명을 조사한 추정치입니다. 표에 실린 표준오차는 중앙값 시군구 기준 {ind.typical_se}%p이고 "
        f"95% 오차범위는 약 ±{kdca_health.margin95(ind.typical_se):.1f}%p이므로, 두 지역의 작은 차이는 우연일 수 있습니다. "
        f"연령 구조를 보정하지 않은 값입니다. {extra.ko}"),
        lambda u, key=key: percent((u.get("health") or {}).get(key)))


def fields(Field, residents: Bi) -> list:
    """The columns, as counties.py `Field`s. `residents` names the resident count the per-1,000 rate divides by."""
    doctors_ref = f"KOSIS {hira_doctors.ORG}/{hira_doctors.TABLE}"
    fiscal_ref = f"KOSIS {kosis_fiscal.ORG}/{kosis_fiscal.TABLE}"
    return [
        Field("apartments", bi("Apartments", "아파트 비율"), "pct", _OF_HOMES, "neutral", "kosis_housing", bi(
            f"Apartments (아파트) as a share of all homes ({_REGISTER.en}, {_ref('homes')}). {_COMPUTED.en} "
            f"{_HOME_MEANS.en}",
            f"전체 주택 가운데 아파트의 비율입니다({_REGISTER.ko}, {_ref('homes')}). {_COMPUTED.ko} {_HOME_MEANS.ko}"),
            lambda u: ratio(u.get("homes"), ("apartment",), u.get("homes"))),
        Field("one_person", bi("One-person households", "1인 가구 비율"), "pct", _OF_HOUSEHOLDS, "neutral",
              "kosis_housing", bi(
            f"One-person households as a share of ordinary households ({_REGISTER.en}, {_ref('households')}). "
            f"{_COMPUTED.en} {_HOUSEHOLD_MEANS.en}",
            f"일반가구 가운데 1인 가구의 비율입니다({_REGISTER.ko}, {_ref('households')}). {_COMPUTED.ko} "
            f"{_HOUSEHOLD_MEANS.ko}"),
            lambda u: ratio(u.get("households"), ("one_person",), u.get("households"))),
        Field("vacant_homes", bi("Vacant homes", "빈집 비율"), "pct", _OF_HOMES, "neutral", "kosis_housing", bi(
            f"Homes nobody lived in on the census day (미거주 주택, 빈집) as a share of all homes ({_REGISTER.en}; vacant "
            f"homes {_ref('vacant')}, all homes {_ref('homes')}). {_COMPUTED.en} The census counts every home without a "
            "resident on 1 November, and its footnote names new homes and homes empty for a time because of a sale, a "
            "letting, a move or going unsold, so places with new estates read high. It is not the register of long-abandoned "
            "houses that local governments survey under the 빈집 law.",
            f"조사 기준일에 사람이 살지 않은 주택(미거주 주택, 빈집)이 전체 주택에서 차지하는 비율입니다({_REGISTER.ko}. "
            f"빈집은 {_ref('vacant')}, 전체 주택은 {_ref('homes')}). {_COMPUTED.ko} 총조사는 11월 1일에 거주자가 없는 "
            "주택을 모두 세며, 표의 주석은 신축주택과 매매, 임대, 이사, 미분양 등으로 일시적으로 빈 주택도 포함한다고 "
            "밝힙니다. 그래서 새 단지가 들어선 곳이 높게 나옵니다. 지방자치단체가 빈집 관련 법에 따라 조사하는 장기 방치 빈집과는 다릅니다."),
            lambda u: ratio(u.get("vacant"), ("vacant",), u.get("homes"))),
        Field("old_homes", bi("Old homes", "노후주택 비율"), "pct", _OF_HOMES, "neutral", "kosis_housing", bi(
            f"Homes built {kosis_housing.OLD_FROM_YEARS} or more years before the census as a share of all homes "
            f"({_REGISTER.en}; homes by age {_ref('old_homes')}, all homes {_ref('homes')}). {_COMPUTED.en} The table "
            "has two age bands, 20년~30년 미만 and 30년 이상; this is the second. Years since construction, not "
            "condition: a well-kept old home counts the same as a decayed one.",
            f"지은 지 {kosis_housing.OLD_FROM_YEARS}년 이상 된 주택이 전체 주택에서 차지하는 비율입니다({_REGISTER.ko}. "
            f"경과연수별 주택은 {_ref('old_homes')}, 전체 주택은 {_ref('homes')}). {_COMPUTED.ko} 표의 경과연수 구간은 "
            "20년~30년 미만과 30년 이상 둘이며 이 값은 30년 이상입니다. 건축 후 지난 햇수이지 상태가 아니어서, 잘 관리된 "
            "오래된 집도 낡은 집과 똑같이 셉니다."),
            lambda u: ratio(u.get("old_homes"), ("years_30_plus",), u.get("homes"))),
        Field("home_owners", bi("Living in their own home", "자가 점유율"), "pct", _OF_HOUSEHOLDS, "neutral",
              "kosis_housing", bi(
            f"Households living in a home they own (자기집) as a share of ordinary households ({_SAMPLE.en}, "
            f"{_ref('tenure')}). {_COMPUTED.en} This is 자가점유율: a household that owns a home elsewhere and rents "
            f"where it lives counts as renting. {_SAMPLE_ERROR.en}",
            f"일반가구 가운데 자기 집에 사는 가구의 비율입니다({_SAMPLE.ko}, {_ref('tenure')}). {_COMPUTED.ko} "
            f"자가점유율이므로 다른 곳에 집이 있어도 사는 집이 셋집이면 임차 가구로 셉니다. {_SAMPLE_ERROR.ko}"),
            lambda u: ratio(u.get("tenure"), ("owned",), u.get("tenure"))),
        Field("jeonse", bi("전세 households", "전세 비율"), "pct", _OF_HOUSEHOLDS, "neutral", "kosis_housing", bi(
            f"Households renting on 전세, a lump-sum deposit with no monthly rent (전세(월세없음)), as a share of ordinary "
            f"households ({_SAMPLE.en}, {_ref('tenure')}). {_COMPUTED.en} {_SAMPLE_ERROR.en}",
            f"일반가구 가운데 전세(월세 없음)로 사는 가구의 비율입니다({_SAMPLE.ko}, {_ref('tenure')}). {_COMPUTED.ko} "
            f"{_SAMPLE_ERROR.ko}"),
            lambda u: ratio(u.get("tenure"), ("jeonse",), u.get("tenure"))),
        Field("monthly_rent", bi("Monthly-rent households", "월세 비율"), "pct", _OF_HOUSEHOLDS, "neutral",
              "kosis_housing", bi(
            "Households paying monthly rent (보증금 있는 월세, 보증금 없는 월세 and 사글세 added up) as a share of "
            f"ordinary households ({_SAMPLE.en}, {_ref('tenure')}). {_COMPUTED.en} Owner, 전세 and monthly rent do not "
            f"add to 100%: the rest live rent-free (무상: company or official housing). {_SAMPLE_ERROR.en}",
            f"일반가구 가운데 월세로 사는 가구의 비율입니다. 보증금 있는 월세, 보증금 없는 월세, 사글세를 더했습니다"
            f"({_SAMPLE.ko}, {_ref('tenure')}). {_COMPUTED.ko} 자가, 전세, 월세를 더해도 100%가 되지 않습니다. 나머지는 "
            f"무상(관사, 사택 등)입니다. {_SAMPLE_ERROR.ko}"),
            lambda u: ratio(u.get("tenure"), MONTHLY_RENT, u.get("tenure"))),
        _health_field(Field, "smoking", "smoking", bi("Current smoking", "현재흡연율"), "bad",
                      bi("Adults who currently smoke cigarettes", "현재 일반담배(궐련)를 피우는 성인의 비율"),
                      bi("Cigarettes only: the definition does not count e-cigarettes.",
                         "일반담배(궐련)만 세며 전자담배는 정의에 들어가지 않습니다.")),
        _health_field(Field, "obesity", "obesity", bi("Obesity", "비만율"), "bad",
                      bi("Adults whose body mass index is 25 or more", "체질량지수가 25 이상인 성인의 비율"),
                      bi("Height and weight are what people said, not measured. The threshold is the survey's own, "
                         "25: the WHO's general threshold for obesity is 30, so this rate is not comparable with "
                         "figures on that scale.",
                         "키와 몸무게는 재지 않고 본인이 답한 값입니다. 기준은 조사가 정한 25입니다. 세계보건기구의 일반 비만 "
                         "기준은 30이므로 그 기준으로 낸 수치와는 비교할 수 없습니다.")),
        _health_field(Field, "depression", "depression", bi("Depressive mood", "우울감 경험률"), "bad",
                      bi("Adults who felt sad or hopeless enough to disrupt daily life for two weeks or more in the past year",
                         "최근 1년 동안 2주 이상 일상생활에 지장이 있을 정도의 우울감을 겪은 성인의 비율"),
                      bi("What people reported in an interview, not a diagnosis. The rate is low, so the margin is "
                         "large beside it.",
                         "면접에서 본인이 답한 경험이며 진단이 아닙니다. 비율 자체가 낮아서 오차범위가 상대적으로 큽니다.")),
        _health_field(Field, "drinking", "high_risk_drinking", bi("High-risk drinking", "고위험음주율"), "bad",
                      bi("Adults who drink heavily twice a week or more", "주 2회 이상 과음하는 성인의 비율"),
                      bi("A share of all adults, drinkers or not.", "술을 마시지 않는 사람을 포함한 전체 성인 대비 비율입니다.")),
        _health_field(Field, "walking", "walking", bi("Regular walking", "걷기 실천율"), "good",
                      bi("Adults who walked 30 minutes or more a day on five or more days of the past week",
                         "최근 1주일 동안 하루 30분 이상 걷기를 주 5일 이상 실천한 성인의 비율"),
                      bi("Walking to work or to the subway counts, so dense cities read high.",
                         "출퇴근길이나 지하철역까지 걷는 것도 포함되어 밀도 높은 도시가 높게 나옵니다.")),
        Field("doctors", bi("Doctors", "의사 수"), "int", bi("doctors", "명"), "neutral", "hira_doctors", bi(
            f"Physicians (의사) working at hospitals and clinics in the 시군구 at the end of {hira_doctors.AS_OF} "
            f"(건강보험심사평가원 의료인력현황, {doctors_ref}). Interns and residents are counted; dentists and doctors "
            "of Korean medicine are not. Counted where the doctor works. A city with 일반구 is the sum of its 구.",
            f"{hira_doctors.AS_OF} 말 기준 시군구 안 병의원에서 일하는 의사 수입니다(건강보험심사평가원 의료인력현황, "
            f"{doctors_ref}). 인턴과 레지던트를 포함하고 치과의사와 한의사는 포함하지 않습니다. 의사가 일하는 곳 "
            "기준이며, 일반구가 있는 시는 구별 수치를 koreaciv가 합산했습니다."),
            lambda u: (u.get("doctors") or {}).get("doctors")),
        Field("doctors_per_1000", bi("Doctors per 1,000 residents", "인구 1,000명당 의사 수"), "float",
              bi("per 1,000 residents", "주민 1,000명당"), "neutral", "hira_doctors", bi(
            f"Physicians (의사) working in the 시군구 at the end of {hira_doctors.AS_OF} per 1,000 registered residents "
            f"(doctors: 건강보험심사평가원 의료인력현황, {doctors_ref}; residents: {residents.en}). {_COMPUTED.en} "
            "Dentists and doctors of Korean medicine are not counted. Doctors are counted where they work and "
            "residents where they live, so a 구 with university hospitals (Jongno-gu in Seoul, Jung-gu in Daegu) reads high: its "
            "patients travel in from elsewhere. The figure says where doctors work, not how easily the residents of "
            "a 시군구 reach one, so neither end of the scale is better or worse.",
            f"{hira_doctors.AS_OF} 말 기준 시군구 안에서 일하는 의사 수를 주민등록인구 1,000명당으로 나타냈습니다(의사 수는 "
            f"건강보험심사평가원 의료인력현황, {doctors_ref}. 인구는 {residents.ko}). {_COMPUTED.ko} 치과의사와 한의사는 "
            "세지 않습니다. 의사는 일하는 곳, 주민은 사는 곳 기준이어서 대학병원이 있는 구(서울 종로구, 대구 중구)는 높게 "
            "나옵니다. 환자가 다른 지역에서 찾아오기 때문입니다. 의사가 어디에서 일하는지를 보여 줄 뿐 그 시군구 주민이 "
            "의사를 얼마나 쉽게 만나는지를 뜻하지 않으므로, 높고 낮음에 좋고 나쁨이 없습니다."),
            lambda u: per_1000((u.get("doctors") or {}).get("doctors"), u.get("population"))),
        Field("fiscal_independence", bi("Fiscal independence", "재정자립도"), "pct",
              bi("of the general-account budget", "일반회계 예산 대비"), "good", "kosis_fiscal", bi(
            f"재정자립도 {kosis_fiscal.YEAR}: the share of the 시, 군 or 구 government's general-account budget that comes "
            "from its own local taxes and non-tax revenue, on the original budget, after the 2014 change of revenue "
            f"headings (행정안전부, republished in 통계청 e-지방지표, {fiscal_ref}). The agency's own figure, shown as "
            "a fraction. The rest of the budget is transfers from the national government and the 시도. No value for "
            "Jeju-si and Seogwipo-si: they are administrative cities of the single-tier Jeju province and have no budget of "
            "their own, and the province's figure is not theirs. Sejong shows the figure of its single-tier city government.",
            f"{kosis_fiscal.YEAR}년 재정자립도입니다. 시, 군, 구의 일반회계 예산 가운데 지방세와 세외수입이 차지하는 "
            f"비율이며 당초예산, 2014년 세입과목 개편 후 기준입니다(행정안전부, 통계청 e-지방지표 수록, {fiscal_ref}). "
            "작성기관이 공표한 수치를 비율로 나타냈습니다. 예산의 나머지는 국가와 시도에서 받는 이전재원입니다. 제주시와 "
            "서귀포시는 값이 없습니다. 단층제인 제주특별자치도의 행정시라서 자체 예산이 없고, 도의 수치는 두 시의 수치가 "
            "아니기 때문입니다. 세종은 단층제 시 정부의 수치입니다."),
            lambda u: percent(u.get("fiscal"))),
    ]


_SURVEY_NOTE = {
    key: bi(f"A survey of about {kdca_health.RESPONDENTS} adults per 시군구: the 95% margin is about "
            f"{kdca_health.margin95(kdca_health.BY_KEY[key].typical_se):.1f} points either way.",
            f"시군구마다 성인 약 {kdca_health.RESPONDENTS}명을 조사한 추정치입니다. 95% 오차범위는 약 "
            f"±{kdca_health.margin95(kdca_health.BY_KEY[key].typical_se):.1f}%p입니다.")
    for key in ("smoking", "obesity", "depression")
}


def lenses(lens) -> list[dict]:
    """The lenses, built with lenses.py's own `_lens` so they take whatever form it gives a 시군구 lens."""
    return [
        lens("apartments", "housing", bi("Apartments", "아파트 비율"), "l-apartments", "🏢", "linear",
             ["#14121f", "#2f2a52", "#4d4a8a", "#7a7fc0", "#b3bfe6", "#eef3ff"],
             note=bi("Share of homes. 오피스텔 are not counted as homes.", "주택 수 기준입니다. 오피스텔은 주택으로 세지 않습니다.")),
        lens("one_person", "housing", bi("One-person households", "1인 가구"), "l-one_person", "🧍", "linear",
             ["#1c1024", "#47204f", "#7a2f6f", "#b2507f", "#e08c94", "#fbd8c5"]),
        lens("vacant_homes", "housing", bi("Vacant homes", "빈집"), "l-vacant_homes", "🏚️", "linear",
             ["#101820", "#243746", "#3f5f6b", "#6f8f86", "#b3c2a0", "#f1ecc9"],
             note=bi("Empty on the census day: new, unsold and between-occupants homes count too.",
                     "조사 기준일에 비어 있던 주택입니다. 신축, 미분양, 이사로 잠시 빈 집도 들어갑니다.")),
        lens("old_homes", "housing", bi("Old homes", "노후주택"), "l-old_homes", "🧱", "linear",
             ["#1f1410", "#4a2c1c", "#7c4a26", "#b07a3c", "#d9b673", "#f7ecc6"],
             note=bi(f"Built {kosis_housing.OLD_FROM_YEARS} or more years ago. Age, not condition.",
                     f"지은 지 {kosis_housing.OLD_FROM_YEARS}년 이상 된 주택입니다. 상태가 아니라 햇수입니다.")),
        lens("home_owners", "housing", bi("Living in their own home", "자가 점유"), "l-homeownership", "🔑", "linear",
             ["#0d1f1a", "#17473a", "#27745a", "#55a37a", "#a1cfa0", "#e9f6d8"],
             note=bi("Households living in a home they own. A 20% census sample.",
                     "자기 집에 사는 가구의 비율입니다. 총조사 20% 표본 결과입니다.")),
        lens("smoking", "health", bi("Smoking", "현재흡연율"), "l-smoking", "🚬", "linear",
             ["#2a1a17", "#5c4034", "#8c6d54", "#b79f7e", "#d9cdb4", "#f4f1e8"], note=_SURVEY_NOTE["smoking"]),
        lens("obesity", "health", bi("Obesity", "비만율"), "l-obesity", "⚖️", "linear",
             ["#2a1b4a", "#553a86", "#8062b4", "#ab93d3", "#d2c6ea", "#f3f0fa"],
             note=bi("A body mass index of 25 or more, from the height and weight people reported. ",
                     "본인이 답한 키와 몸무게로 계산한 체질량지수가 25 이상인 경우입니다. ") + _SURVEY_NOTE["obesity"]),
        lens("depression", "health", bi("Depressive mood", "우울감 경험률"), "l-depression", "🌧️", "linear",
             ["#1a3550", "#3b607f", "#638aa8", "#93b2c8", "#c3d6e2", "#eef4f7"], note=_SURVEY_NOTE["depression"]),
        lens("doctors_per_1000", "health", bi("Doctors", "의사 수"), "l-doctors_per_1000", "🩺", "log",
             ["#1a0f14", "#4a1d2b", "#832c3f", "#c04a52", "#e88f7c", "#fde0c8"],
             note=bi("Counted where doctors work, not where patients live: hospital districts read high because "
                     "patients travel there. Not a measure of residents' access to care.",
                     "의사가 일하는 곳 기준이며 환자가 사는 곳 기준이 아닙니다. 환자가 찾아오는 병원 밀집 지역이 높게 "
                     "나옵니다. 주민의 의료 접근성을 뜻하지 않습니다.")),
        lens("fiscal_independence", "prosperity", bi("Fiscal independence", "재정자립도"), "l-fiscal_independence", "🏛️", "linear",
             ["#10141f", "#1f3350", "#2f5d80", "#4f93a8", "#8fc9c0", "#e3f5e1"],
             note=bi("Jeju-si and Seogwipo-si have no budget of their own and show no value.",
                     "제주시와 서귀포시는 자체 예산이 없어 값을 표시하지 않습니다.")),
    ]


COLUMNS = ("apartments", "one_person", "vacant_homes", "old_homes", "home_owners", "jeonse", "monthly_rent", "smoking",
           "obesity", "depression", "high_risk_drinking", "walking", "doctors", "doctors_per_1000", "fiscal_independence")
LENS_IDS = ("apartments", "one_person", "vacant_homes", "old_homes", "home_owners", "smoking", "obesity", "depression",
            "doctors_per_1000", "fiscal_independence")


def coverage(values: list) -> dict:
    """{"units": how many have a value, "of": how many there are}: the number a column and its lens carry."""
    return {"units": sum(1 for v in values if v is not None), "of": len(values)}


def coverage_problem(key: str, geoids: list[str], values: list) -> str | None:
    """Why a column may not ship as a lens, or None: under MIN_COVERAGE unless every unit without a value is
    absent by design."""
    missing = {g for g, v in zip(geoids, values) if v is None}
    by_design = set(ABSENT_BY_DESIGN.get(key, {}))
    if missing == by_design:
        return None
    if missing - by_design and by_design:
        return f"units without a value beyond the {len(by_design)} absent by design: {sorted(missing - by_design)}"
    if by_design - missing:
        return f"a value for {sorted(by_design - missing)}, which are declared absent by design"
    if len(missing) > (1 - MIN_COVERAGE) * len(values):
        return f"{len(values) - len(missing)} of {len(values)} units have a value, under {MIN_COVERAGE:.0%}"
    return None


def _ranked(rows: list[dict], key: str) -> list[dict]:
    return sorted((r for r in rows if r[key] is not None), key=lambda r: r[key])


def _place(r: dict) -> str:
    return f"{r['state']} {r['name']}"


def check(web_dir) -> list[tuple[str, str]]:
    """counties.json and lenses2.json: every column and lens of this module present, its coverage, its range, and
    the lens carrying the same coverage as its column."""
    web_dir = Path(web_dir)
    path = web_dir / "counties.json"
    if not path.exists():
        return [("NOTE", "counties.json missing (optional)")]
    doc = json.loads(path.read_text())
    cols = doc["columns"]
    if not any(c in cols for c in COLUMNS):
        return [("NOTE", "counties.json has none of the housing and health columns")]
    out: list[tuple[str, str]] = []
    absent = [c for c in COLUMNS if c not in cols]
    if absent:
        return [("FAIL", f"counties.json lacks the columns {absent}")]
    rows = [dict(zip(cols, r)) for r in doc["rows"]]
    meta = {f["key"]: f for f in doc["fields"]}
    geoids = [r["geoid"] for r in rows]
    for key in COLUMNS:
        values = [r[key] for r in rows]
        have = coverage(values)
        if meta[key].get("coverage") != have:
            out.append(("FAIL", f"{key}: fields[].coverage is {meta[key].get('coverage')}, the rows give {have}"))
        problem = coverage_problem(key, geoids, values)
        nums = [v for v in values if v is not None]
        if problem:
            out.append(("FAIL", f"{key}: {problem}"))
        elif meta[key]["format"] == "pct" and not all(0 < v < 1 for v in nums):
            out.append(("FAIL", f"{key}: a share outside 0..1 ({min(nums)} to {max(nums)})"))
        elif not all(v > 0 for v in nums):
            out.append(("FAIL", f"{key}: a value of zero or less ({min(nums)})"))
        else:
            ranked = _ranked(rows, key)
            by_design = ABSENT_BY_DESIGN.get(key)
            out.append(("PASS", f"{key}: {have['units']} of {have['of']} units"
                        + (f" ({', '.join(by_design.values())} absent by design)" if by_design else "")
                        + f", {ranked[0][key]} ({_place(ranked[0])}) to {ranked[-1][key]} ({_place(ranked[-1])})"))
    over = [_place(r) for r in rows
            if None not in (r["home_owners"], r["jeonse"], r["monthly_rent"])
            and r["home_owners"] + r["jeonse"] + r["monthly_rent"] > 1 + 1e-6]
    if over:
        out.append(("FAIL", f"owner, 전세 and monthly-rent shares add to more than 1 in {', '.join(over[:5])}"))
    from . import lenses as lens_files  # lenses.py imports this module

    lens_doc, _ = lens_files.load(web_dir)
    if lens_doc is None:
        return out
    by_id = {l.get("id"): l for l in lens_doc.get("lenses", [])}
    if not any(i in by_id for i in LENS_IDS):
        return out + [("NOTE", "lenses2.json has none of the housing and health lenses")]
    for lens_id in LENS_IDS:
        lens = by_id.get(lens_id)
        if lens is None:
            out.append(("FAIL", f"lens {lens_id}: missing from lenses2.json"))
        elif lens.get("coverage") != meta[lens_id].get("coverage"):
            out.append(("FAIL", f"lens {lens_id}: coverage {lens.get('coverage')} differs from its column's "
                                f"{meta[lens_id].get('coverage')}"))
    groups = {g["id"] for g in lens_doc.get("groups", [])}
    lacking = [g["id"] for g in GROUPS if g["id"] not in groups]
    if lacking:
        out.append(("FAIL", f"lenses2.json lacks the lens groups {lacking}"))
    return out
