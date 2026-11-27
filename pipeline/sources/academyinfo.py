"""Students enrolled at each university, from the 대학알리미 (Higher Education in Korea) disclosure file
that 교육부 (the Ministry of Education) publishes on data.go.kr.

The file has one row per department and disclosure year. process() keeps the newest year and adds up the
enrolled students (재학생, inside and outside the admission quota) of each school's main campus.
"""

from __future__ import annotations

import csv
from collections import defaultdict

from ..core import datagokr
from ..core.source import Source, SourceInfo
from ..core.text import bi
from ._licences import KOGL_TYPE_1

PK = "15164558"
FILE = "enrolment_by_department.csv"
MAIN_CAMPUS = "본교"
CLOSED = "폐교"


def enrolment(rows) -> tuple[str, list[dict]]:
    """(newest disclosure year, schools with their enrolled students, largest first)."""
    rows = list(rows)
    year = max(r["공시연도"] for r in rows)
    students: dict[str, int] = defaultdict(int)
    kind: dict[str, str] = {}
    for r in rows:
        if r["공시연도"] != year or r["본분교명"] != MAIN_CAMPUS or r["학교상태"] == CLOSED:
            continue
        students[r["학교명"]] += int(r["재학생_계_정원내"] or 0) + int(r["재학생_계_정원외"] or 0)
        kind[r["학교명"]] = r["학교종류"]
    schools = [{"name": name, "kind": kind[name], "students": n} for name, n in students.items()]
    schools.sort(key=lambda s: (-s["students"], s["name"]))
    return year, schools


class AcademyInfo(Source):
    info = SourceInfo(
        id="academyinfo",
        title=bi("대학알리미 재적 학생 현황 (students by university department)", "대학알리미 재적 학생 현황"),
        publisher="교육부 (Ministry of Education), 대학알리미; data.go.kr 15164558",
        homepage=datagokr.page_url(PK),
        license=KOGL_TYPE_1,
        description=bi(
            "Students enrolled (재학생: registered and not on leave) in each university's main campus, "
            "undergraduate departments added up, in the newest disclosure year. Branch and second campuses are "
            "separate rows in the file and are not added to the main campus.",
            "대학별 본교 재학생 수입니다(재학생: 등록했고 휴학하지 않은 학생). 가장 최근 공시연도의 학부 학과를 koreaciv가 "
            "합산했습니다. 분교와 제2캠퍼스는 파일에 별도 행으로 실려 있으며 본교에 더하지 않았습니다."),
        used_for=[bi("Wonders: universities", "불가사의: 대학교")],
    )

    def fetch(self, force=False):
        datagokr.download(self.id, PK, FILE, force=force)

    def process(self):
        with open(self.raw_dir / FILE, encoding="utf-8-sig", newline="") as f:
            year, schools = enrolment(csv.DictReader(f))
        print(f"    disclosure year {year}: {len(schools)} main campuses, "
              f"{sum(s['students'] for s in schools):,} enrolled students")
        return {"vintage": bi(f"대학알리미 {year} 공시 (data.go.kr {PK})", f"대학알리미 {year}년 공시 (data.go.kr {PK})"), "_files": [FILE], "year": int(year), "schools": schools}
