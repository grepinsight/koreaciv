import csv

from ..core.geo import DATA_WINDOW
from ..core.source import Source, SourceInfo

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
        title="ETOPO 2022 global relief model (15 arc-second)",
        publisher="NOAA National Centers for Environmental Information (via the PIFSC OceanWatch ERDDAP server)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description="Land elevation and ocean depth, sampled every 30 arc-seconds (under 1 km). Each hex's relief "
        "(flat, hills, mountains, peaks) comes from the mean, the spread and the highest of the land samples inside it.",
        used_for=["Relief (hills, mountains)", "Hill-shading", "Ocean depth"],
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
            "vintage": "ETOPO 2022, 15 arc-second, sampled every 30 arc-seconds",
            "_files": [FILE],
            # A regular grid: alt[r * len(lon) + c] is the elevation in metres at (lon[c], lat[r]).
            "lat": lats,
            "lon": lons,
            "alt": alt,
        }
