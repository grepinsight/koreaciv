"""인구주택총조사 2025 (population and housing census) sample tables by 시군구: education, how people get to
work, how long it takes, and religion.

The four tables share a layout: 전국, then each 시도 followed by its 시군구, names only. A row is placed by
the 시도 row above it and joined by name inside that 시도 (see _units). The tables list the 시도 only; the
시군구 members are asked for by their KOSTAT code (kosis.unit_code_candidates).

These are 20% sample results, so a small 군's figures carry sampling error. People are counted where
they live.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..core import kosis
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from ..core.text import bi
from ._licences import KOSIS_GUIDE
from . import _units

YEAR = 2025
ORG = "101"
REGION_CLASS = "A"
SIDO_IDS = ("00", "11", "21", "22", "23", "24", "25", "26", "29", "31", "32", "33", "34", "35", "36", "37", "38", "39")
ALL = "계"


@dataclass(frozen=True)
class CensusTable:
    key: str
    tbl: str
    items: tuple[str, ...]           # item ids to fetch; empty = all
    keep: dict                       # classification id → member ids
    columns: dict[str, str]          # output key → a fragment of the item label ("" = the only column)
    category: int | None             # index of the label column that names the category, or None
    categories: dict[str, str]       # row label → output key (when `category` is set)
    fixed: dict[int, str]            # label column index → the one value kept

    @property
    def file(self) -> str:
        return f"{self.key}_{YEAR}.csv"


EDUCATION_LEVELS = {
    ALL: "total",
    "받지 않았음(미취학 포함)": "none",
    "초등학교": "primary",
    "중학교": "middle",
    "고등학교": "high",
    "대학(4년제 미만)": "college",
    "대학교(4년제 이상)": "university",
    "대학원 석사 과정": "masters",
    "대학원 박사 과정": "doctorate",
}
COMMUTE_MODES = {
    "total": "인구(12세 이상)-계",
    "walk": "걸어서만 이동",
    "bicycle": "자전거",
    "car": "승용차",
    "truck": "화물차",
    "bus": "광역",
    "shuttle": "차량",
    "coach": "고속",
    "subway": "전철",
    "rail": "철도",
    "taxi": "택시",
    "scooter": "개인형 이동장치",
    "other": "기타",
    "mixed": "복합수단",
}
COMMUTE_TIMES = {
    ALL: "total",
    "15분 미만": "under_15",
    "15분 이상~30분 미만": "15_29",
    "30분 이상~45분 미만": "30_44",
    "45분 이상~60분 미만": "45_59",
    "60분 이상~90분 미만": "60_89",
    "90분 이상~120분 미만": "90_119",
    "120분 이상": "120_plus",
}
RELIGIONS = {
    "total": "계",
    "religious": "종교있음-계",
    "buddhist": "불교",
    "protestant": "기독교(개신교)",
    "catholic": "기독교(천주교)",
    "won_buddhist": "원불교",
    "confucian": "유교",
    "cheondoist": "천도교",
    "daesun": "대순진리회",
    "daejong": "대종교",
    "other": "기타",
    "none": "종교없음-계",
}
COMMUTERS = "1"  # 통근: people travelling to work (통학, to school, is left out)

TABLES = [
    # People aged 15 and over by the highest level of school attended.
    CensusTable("education", "DT_1PC2504", ("T00",), {"SBB": ("0",)}, {"n": ""}, 2, EDUCATION_LEVELS, {1: ALL}),
    # People aged 12 and over who travel to work, by the means they use.
    CensusTable("commute_mode", "DT_1PA2504", (), {"R": (COMMUTERS,), "S": ("0",)}, COMMUTE_MODES, None, {}, {}),
    # The same people by one-way travel time.
    CensusTable("commute_time", "DT_1PA2504", ("T000",), {"R": (COMMUTERS,)}, {"n": ""}, 2, COMMUTE_TIMES, {}),
    # Korean nationals by religion.
    CensusTable("religion", "DT_1PM2508", (), {"SBB": ("0",), "B": ("000",)}, RELIGIONS, None, {}, {}),
]
BY_KEY = {t.key: t for t in TABLES}


def column_of(grid: kosis.Grid, label: str) -> int:
    """The value column whose item label is `label`, or, failing that, the only one containing it
    (불교 is also inside 원불교, so the exact label goes first)."""
    exact = [k for k, (_, item) in enumerate(grid.columns) if item == label]
    return exact[0] if len(exact) == 1 else grid.column(str(YEAR), label or None)


def read_table(t: CensusTable, grid: kosis.Grid) -> list[tuple[str, dict]]:
    """[(region name, {key: people})] in table order: one entry per region."""
    cols = {key: column_of(grid, label) for key, label in t.columns.items()}
    out: list[tuple[str, dict]] = []
    unknown: list[str] = []
    for labels, values in grid.rows:
        if any(labels[k] != v for k, v in t.fixed.items()):
            continue
        if not out or out[-1][0] != labels[0]:
            out.append((labels[0], {}))
        rec = out[-1][1]
        if t.category is None:
            for key, c in cols.items():
                rec[key] = round(values[c]) if values[c] is not None else None
        else:
            key = t.categories.get(labels[t.category])
            if key is None:
                if labels[t.category] not in unknown:
                    unknown.append(labels[t.category])
                continue
            v = values[cols["n"]]
            rec[key] = round(v) if v is not None else None
    if unknown:
        print(f"    ! {ORG}/{t.tbl}: rows not understood: {', '.join(unknown)}")
    return out


def restore_withheld(rec: dict, total: str = "total") -> bool:
    """Fill in the one part a row withholds, as the total minus the others. The parts of these tables add up
    to the total, so a single withheld cell is known exactly; two or more stay null. True when a cell was filled."""
    missing = [k for k, v in rec.items() if v is None and k != total]
    if len(missing) != 1 or rec.get(total) is None:
        return False
    rec[missing[0]] = max(0, rec[total] - sum(v for k, v in rec.items() if k != total and v is not None))
    return True


# Tables whose categories partition the total (religion's "religious" is a subtotal, so it is not one).
PARTITIONED = ("education", "commute_mode", "commute_time")


class KosisCensus(Source):
    needs = ("kr_boundaries",)
    info = SourceInfo(
        id="kosis_census",
        title=bi(f"인구주택총조사 (population and housing census), {YEAR}: education, commuting and religion by 시군구",
                 f"인구주택총조사 {YEAR}년: 시군구별 교육 정도, 통근, 종교"),
        publisher=f"통계청 (Statistics Korea); KOSIS {ORG}/" + f", {ORG}/".join(dict.fromkeys(t.tbl for t in TABLES)),
        homepage="https://kosis.kr/",
        license=KOSIS_GUIDE,
        description=bi(
            f"Sample results (20%) of the {YEAR} census for every 시군구, counted where people live: people aged "
            "15 and over by the highest level of school attended; people aged 12 and over who travel to work, by the "
            "means they use and by one-way travel time; and Korean nationals by religion.",
            f"{YEAR}년 인구주택총조사 표본(20%) 결과이며 모든 시군구의 거주지 기준 집계입니다. 15세 이상 인구의 교육 정도, "
            "12세 이상 통근 인구의 이용 교통수단과 편도 통근 시간, 내국인의 종교를 담고 있습니다."),
        used_for=[bi("Degrees, long commute, public transport and religion lenses", "대졸 이상, 장거리 통근, 대중교통, 종교 렌즈"),
                  bi("Citizens: education and commute rows", "시민: 교육과 통근 행"),
                  bi("Knowledge and People advisors", "지식 조언자와 인구 조언자")],
    )

    def fetch(self, force=False):
        units = tuple(code for fips in kosis.KOSTAT_SIDO for code in kosis.unit_code_candidates(fips))
        for t in TABLES:
            req = kosis.TableRequest(ORG, t.tbl, periods=(str(YEAR),), items=t.items,
                                     keep={REGION_CLASS: SIDO_IDS, **t.keep}, add={REGION_CLASS: units})
            kosis.download(self.id, req, t.file, force=force)

    def process(self):
        bounds = load_interim("kr_boundaries")
        tables = f"KOSIS {ORG}/" + f", {ORG}/".join(dict.fromkeys(t.tbl for t in TABLES))
        out: dict = {"vintage": bi(f"인구주택총조사 {YEAR}, 20% sample ({tables})",
                                   f"인구주택총조사 {YEAR}년, 20% 표본 ({tables})"),
                     "_files": [t.file for t in TABLES], "year": YEAR,
                     "tables": {t.key: f"{ORG}/{t.tbl}" for t in TABLES}}
        for t in TABLES:
            rows = read_table(t, kosis.parse_csv((self.raw_dir / t.file).read_bytes()))
            placed = _units.place(f"{ORG}/{t.tbl} {t.key}", _units.below_parent(rows, lambda r: r[0], bounds), bounds)
            print(f"    {placed.report()}")
            nation = placed.nation[1] if placed.nation else None
            counties = {g: r[1] for g, r in placed.counties.items()}
            if t.key in PARTITIONED:
                for c in counties.values():  # a category the table leaves out of a unit is withheld too
                    for key in (t.categories.values() if t.category is not None else t.columns):
                        c.setdefault(key, None)
                restored = sum(restore_withheld(c) for c in counties.values())
                still = sum(1 for c in counties.values() if any(v is None for v in c.values()))
                if restored or still:
                    print(f"      {restored} units had one withheld cell (restored as the total minus the rest); "
                          f"{still} units still have withheld cells")
            if nation and nation.get("total"):
                parts = sum(c.get("total") or 0 for c in counties.values())
                print(f"      Σ units {parts:,} vs the national row {nation['total']:,} ({(parts / nation['total'] - 1) * 100:+.2f}%)")
            out[t.key] = {"counties": counties, "states": {f: r[1] for f, r in placed.states.items()}, "nation": nation}
        return out
