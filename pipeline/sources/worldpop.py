"""WorldPop gridded population, 30 arc-seconds (about 1 km), South Korea.

One GeoTIFF: people per pixel in the model year, the country total adjusted to the UN estimate. The pipeline
never shows these counts. They only say where, inside one 읍면동, its registered residents live
(build/residents.py); the residents themselves come from 행정안전부.
"""

from __future__ import annotations

from ..core import tiff
from ..core.source import Source, SourceInfo
from ..core.text import bi

YEAR = 2020  # the last year of the 1 km series (Global_2000_2020)
FILE = f"kor_ppp_{YEAR}_1km_Aggregated_UNadj.tif"
URL = f"https://data.worldpop.org/GIS/Population/Global_2000_2020_1km_UNadj/{YEAR}/KOR/{FILE}"
DOI = "10.5258/SOTON/WP00671"
LICENCE_URL = "https://hub.worldpop.org/data/licence.txt"


class WorldPop(Source):
    info = SourceInfo(
        id="worldpop",
        title=bi(f"WorldPop population grid, 1 km, South Korea, {YEAR}", f"WorldPop 인구 격자, 1 km, 대한민국, {YEAR}년"),
        publisher="WorldPop, University of Southampton",
        homepage="https://hub.worldpop.org/geodata/summary?id=37084",
        license=bi(
            f"CC BY 4.0. The licence file ({LICENCE_URL}, read 2026-11-27) says: \"WorldPop datasets are licensed "
            f"under the Creative Commons Attribution 4.0 International License\". doi:{DOI}",
            f"CC BY 4.0. 라이선스 파일({LICENCE_URL}, 2026-11-27 확인)에 \"WorldPop datasets are licensed under the "
            f"Creative Commons Attribution 4.0 International License\"라고 적혀 있습니다. doi:{DOI}"),
        description=bi(
            f"Modelled people per 30 arc-second pixel (about 0.93 km by 0.74 km in Korea) for {YEAR}, the country "
            "total adjusted to the UN estimate. A model output (random forest over land cover, lights, roads and "
            "census counts), not a count. koreaciv uses only its shape: it decides how one 읍면동's registered "
            "residents are divided among the hexes that 읍면동 touches. No WorldPop number is shown.",
            f"{YEAR}년 기준 30초 격자(한국에서는 약 0.93 km × 0.74 km)마다 모형으로 추정한 인구이며, 전국 합계는 유엔 "
            "추계에 맞춰져 있습니다. 토지피복, 야간 조명, 도로, 총조사 인구로 만든 모형 결과이지 집계가 아닙니다. "
            "koreaciv는 이 격자의 분포 모양만 써서 한 읍면동의 주민등록인구를 그 읍면동이 걸친 육각형에 나눕니다. "
            "WorldPop의 수치 자체는 어디에도 표시하지 않습니다."),
        used_for=[bi("Where residents live inside a 읍면동", "읍면동 안 주민 분포")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        grid = tiff.read_float32((self.raw_dir / FILE).read_bytes())
        values = [0 if v != v or v == grid.nodata or v < 0 else round(v, 2) for v in grid.values]
        populated = sum(1 for v in values if v)
        print(f"    {grid.width} × {grid.height} pixels of {grid.dx:.6f}°, {populated:,} populated, "
              f"sum {sum(values):,.0f}, largest {max(values):,.0f}")
        return {
            "vintage": bi(f"WorldPop {YEAR}, 1 km, UN-adjusted", f"WorldPop {YEAR}년, 1 km, 유엔 추계 보정"),
            "_files": [FILE],
            "year": YEAR, "width": grid.width, "height": grid.height, "west": grid.west, "north": grid.north,
            "dx": grid.dx, "dy": grid.dy, "values": values,
        }
