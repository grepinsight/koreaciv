import csv

from ..core.geo import DATA_WINDOW
from ..core.source import Source, SourceInfo
from ..core.text import bi

# ETOPO 2022 (15 arc-second) cut by NOAA's ERDDAP server to the map window, every 2nd point: 30
# arc-seconds, about 0.9 km north-south and 0.75 km east-west, so a 3 km hex holds about 34 samples.
STRIDE = 2
WEST, SOUTH, EAST, NORTH = DATA_WINDOW
URL = (
    "https://oceanwatch.pifsc.noaa.gov/erddap/griddap/ETOPO_2022_v1_15s.csv"
    f"?z%5B({SOUTH}):{STRIDE}:({NORTH})%5D%5B({WEST}):{STRIDE}:({EAST})%5D"
)
FILE = f"etopo2022_15s_stride{STRIDE}_lon{WEST}_{EAST}_lat{SOUTH}_{NORTH}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title=bi("ETOPO 2022 global relief model (15 arc-second)", "ETOPO 2022 전 지구 지형 모델 (15초 격자)"),
        publisher="NOAA National Centers for Environmental Information (via the PIFSC OceanWatch ERDDAP server)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license=bi("Public domain (U.S. Government work)", "퍼블릭 도메인 (미국 정부 저작물)"),
        description=bi(
            "Land elevation and ocean depth, sampled every 30 arc-seconds (under 1 km). Each hex's relief "
            "(flat, hills, mountains, peaks) comes from the mean, the spread and the highest of the land samples inside it.",
            "육지 고도와 바다 수심을 30초 간격(1 km 미만)으로 표본 추출했습니다. 육각형의 지형(평지, 언덕, 산, 고봉)은 "
            "그 안에 든 육지 표본의 평균, 표준편차, 최고값으로 정합니다."),
        used_for=[bi("Relief (hills, mountains)", "지형 (언덕, 산)"), bi("Hill-shading", "음영기복"),
                  bi("Ocean depth", "바다 수심")],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lats: list[float] = []
        lons: list[float] = []
        alt: list[int] = []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, z in rows:
                la, lo = round(float(la), 5), round(float(lo), 5)
                if not lats or la != lats[-1]:
                    lats.append(la)
                if len(lats) == 1:
                    lons.append(lo)
                elif lo != lons[len(alt) % len(lons)]:
                    raise ValueError(f"ETOPO CSV is not a regular lat-by-lon grid at row {len(alt) + 3}")
                alt.append(round(float(z)))
        if len(alt) != len(lats) * len(lons):
            raise ValueError(f"ETOPO CSV has {len(alt)} values for a {len(lats)} x {len(lons)} grid")
        return {
            "vintage": bi("ETOPO 2022, 15 arc-second, sampled every 30 arc-seconds", "ETOPO 2022, 15초 격자, 30초 간격 표본"),
            "_files": [FILE],
            # A regular grid: alt[r * len(lon) + c] is the elevation in metres at (lon[c], lat[r]).
            "lat": lats,
            "lon": lons,
            "alt": alt,
        }
