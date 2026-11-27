"""Point → 시군구 unit → 시도, from the 행정동 polygons of the `kr_boundaries` interim.

The boundary file is not dissolved into 시군구 or 시도 outlines. Every builder that needs to know
where a point falls asks this index, so the hierarchy lives in one table.
"""

from __future__ import annotations

from .geo import MapProjection, Shape, ShapeIndex, units

BUCKET_KM = 10.0  # 행정동 are small; coarse buckets would hold hundreds of them in a city


class AdminIndex:
    def __init__(self, bounds: dict, proj: MapProjection):
        self.states: list[dict] = bounds["states"]
        self.counties: list[dict] = bounds["counties"]
        state_of = {s["fips"]: k for k, s in enumerate(self.states)}
        county_of = {c["geoid"]: k for k, c in enumerate(self.counties)}
        self.county_state = [state_of[c["state_fips"]] for c in self.counties]
        self._dong_county = [county_of[d["county"]] for d in bounds["dongs"]]
        shapes = [Shape([[proj(lon, lat) for lon, lat in r] for r in d["rings"]]) for d in bounds["dongs"]]
        self._index = ShapeIndex(shapes, cell=units(BUCKET_KM))

    def dong_at(self, x: float, y: float) -> int:
        """Index into the boundary file's `dongs` of the 읍면동 holding map point (x, y), or -1 (sea, foreign land)."""
        return self._index.locate(x, y)

    def county_at(self, x: float, y: float) -> int:
        """Index into `counties` of the unit holding map point (x, y), or -1 (sea, foreign land)."""
        k = self.dong_at(x, y)
        return self._dong_county[k] if k >= 0 else -1

    def state_at(self, x: float, y: float) -> int:
        c = self.county_at(x, y)
        return self.county_state[c] if c >= 0 else -1
