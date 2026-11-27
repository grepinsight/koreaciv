"""Population change from the registered-resident series, one consistent series.

Helper module (no build()): used by cities.py and states.py.

growth = residents(December END) / residents(December BASELINE_YEAR) - 1, over growth_years =
[BASELINE_YEAR, END], where END is the year of the population the panels show (nation.json "year").
Both numbers come from 행정안전부's monthly counts, added up over the same 시군구 units on the 2025-12-31
map: a 시군구 that was renumbered or moved between 시도 inside the window (강원, 전북, 군위군) is followed
through the change by the source (mois_population), so every area is compared like for like.

Growth is null (never a guess) when a member unit has no count in either year, or when |growth| exceeds
MAX_GROWTH: new towns do add a quarter to a city in four years (화성, 과천), so the cap sits well above
that and only catches a broken series.
"""

from __future__ import annotations

MAX_GROWTH = 0.6
BASELINE_YEAR = 2021  # a 4-year span ending at the population year shown in panels


def rate(latest: float | None, earlier: float | None) -> float | None:
    """latest / earlier - 1, rounded; None if either is missing or |rate| > MAX_GROWTH."""
    if not latest or not earlier:
        return None
    g = latest / earlier - 1
    return round(g, 4) if abs(g) <= MAX_GROWTH else None


class Growth:
    """Population series and growth of any group of 시군구 units, from the mois_population interim."""

    def __init__(self, population: dict, end_year: int):
        series = population["series"]
        self._years: list[int] = series["years"]
        self._counties: dict[str, list] = series["counties"]
        ok = BASELINE_YEAR in self._years and end_year in self._years and end_year > BASELINE_YEAR
        self.years = [BASELINE_YEAR, end_year] if ok else None

    def series(self, geoids) -> dict[str, int | None]:
        """{year: residents} summed over the units; a year is null when any unit has no count for it."""
        out = {}
        for k, year in enumerate(self._years):
            vals = [self._counties.get(g, [None] * len(self._years))[k] for g in geoids]
            out[str(year)] = None if any(v is None for v in vals) else sum(vals)
        return out

    def of(self, geoids) -> float | None:
        if not self.years:
            return None
        s = self.series(geoids)
        return rate(s[str(self.years[1])], s[str(self.years[0])])

    def nation(self) -> float | None:
        return self.of(list(self._counties))
