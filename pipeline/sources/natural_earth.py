from ..core.geo import DATA_WINDOW, clip_ring, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

# Pinned to a release tag so the content (and sha256) cannot change under the same URL.
TAG = "v5.1.2"
BASE = f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{TAG}/geojson"
FILE = "ne_10m_admin_0_countries"
HOME = "KOR"  # South Korea's own land comes from kr_boundaries, never from here


class NaturalEarth(Source):
    info = SourceInfo(
        id="natural_earth",
        title="Natural Earth 1:10m countries",
        publisher="Natural Earth",
        homepage="https://www.naturalearthdata.com/",
        license="Public domain",
        description="Outlines of the neighbours inside the map window (North Korea, and the Japanese islands and "
        "coast nearest the Korea Strait), shown as foreign terrain with no data. South Korea's own outline is not "
        f"taken from here. The file is pinned to the natural-earth-vector release {TAG}.",
        used_for=["Foreign land (North Korea, Japan)"],
    )

    def _path(self):
        return f"{TAG}/{FILE}.geojson"

    def fetch(self, force=False):
        self.download(f"{BASE}/{FILE}.geojson", self._path(), force=force)

    def process(self):
        # Rings are clipped to the window: Honshu or the Chinese mainland would otherwise put tens of
        # thousands of vertices behind every point-in-polygon test.
        countries = []
        for f in load_geojson(self.raw_dir / self._path()):
            p = f["properties"]
            if p.get("ADM0_A3") == HOME:
                continue
            rings = [c for r in geojson_rings(f["geometry"]) if len(c := clip_ring(r, DATA_WINDOW)) >= 3]
            if rings:
                countries.append({"name": p["ADMIN"], "a3": p.get("ADM0_A3"), "rings": rings})
        print(f"    foreign land in the window: {', '.join(c['name'] for c in countries)}")
        return {
            "vintage": f"Natural Earth {TAG} (1:10m)",
            "_files": [self._path()],
            "countries": countries,
        }
