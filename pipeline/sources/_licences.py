"""Licence lines shared by several sources, as each publisher's page states them (checked 2026-11-27).

Helper module (no Source): KOSIS tables carry no KOGL mark of their own, so they are recorded under the
KOSIS terms of use, not under a KOGL type nobody saw on the table page.
"""

from ..core.text import bi

KOSIS_GUIDE_URL = "https://kosis.kr/serviceInfo/useGuide.do"
KOSIS_GUIDE = bi(
    f"KOSIS terms of use (통계정보 이용지침, {KOSIS_GUIDE_URL}): free to use, adapt and redistribute, commercially "
    "too, with the source credited. Figures koreaciv computes from a table are not the agency's own.",
    f"KOSIS 통계정보 이용지침({KOSIS_GUIDE_URL}): 상업적 이용을 포함해 자유롭게 이용, 가공, 재배포할 수 있고 출처를 "
    "밝혀야 합니다. koreaciv가 표에서 계산한 수치는 작성기관의 공식 수치가 아닙니다.")
NO_RESTRICTION = bi(
    "No use restriction stated on the data.go.kr dataset page (이용허락범위 제한 없음).",
    "data.go.kr 데이터셋 페이지에 이용허락범위 제한 없음으로 표시되어 있습니다.")
KOGL_TYPE_1 = bi("KOGL type 1 (공공누리 제1유형: attribution).", "공공누리 제1유형(출처표시).")
ODBL = bi("ODbL 1.0. © OpenStreetMap contributors", "ODbL 1.0. © OpenStreetMap 기여자")
