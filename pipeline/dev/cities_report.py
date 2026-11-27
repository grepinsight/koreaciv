"""Print the numbers that describe the built cities, 시도 and nation: totals, the largest cities with their
yields, growth extremes, and which figures came from a fallback.

    uv run python -m pipeline.dev.cities_report
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim

JO = 1e12  # 조


def line(c: dict) -> str:
    y = c["yields"]
    return (f"  {c['name']:5} {c['states'][0]:3} residents {c['population']:>10,}  GDP {c['gdp'] / JO:6.1f}조  food {y['food']:>7,}  "
            f"production {y['production']:>9,}  science {y['science']:>9,}  culture {y['culture']:>7,}  growth {c['growth']:+.1%}")


def main() -> None:
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    states = json.loads((WEB_DATA / "states.json").read_text())
    nation_doc = json.loads((WEB_DATA / "nation.json").read_text())
    n = nation_doc["nation"]
    grdp = load_interim("kosis_grdp")

    print(f"{len(cities)} cities: {sum(len(c['counties']) > 1 or c['id'].endswith('000') for c in cities)} whole 시도, "
          f"{sum(c['metro'] for c in cities)} with metro=true, {sum(not c['metro'] for c in cities)} 군")
    print(f"nation: residents {n['population']:,} ({nation_doc['vintage']}); GDP {n['gdp'] / JO:,.1f}조 ({n['gdp_year']}); "
          f"jobs at establishments {n['employed']:,}; growth {n['growth']:+.2%} over {n['growth_years']}")
    print("yields: " + ", ".join(
        f"{y['label']} {n['yields'][y['key']] / JO:,.1f}조" if y["unit"] == "krw" else f"{y['label']} {n['yields'][y['key']]:,}"
        for y in nation_doc["yields"]))
    print("\nten largest cities by residents:")
    for c in cities[:10]:
        print(line(c))
    print("\nten largest cities by GDP:")
    for c in sorted(cities, key=lambda c: -(c["gdp"] or 0))[:10]:
        print(line(c))
    print("\n시도 by residents:")
    for s in sorted(states, key=lambda s: -s["population"]):
        print(f"  {s['abbr']}  residents {s['population']:>10,}  GDP {s['gdp'] / JO:6.1f}조  jobs {s['employed']:>9,}  growth {s['growth']:+.1%}")
    grow = sorted(cities, key=lambda c: c["growth"])
    print("\nshrinking fastest: " + ", ".join(f"{c['name']} {c['growth']:+.1%}" for c in grow[:5]))
    print("growing fastest:   " + ", ".join(f"{c['name']} {c['growth']:+.1%}" for c in grow[-5:][::-1]))
    names = {c["id"]: c["full"] for c in cities}
    print(f"\nGRDP taken from the 시도 figure: {', '.join(names.get(g[:2] + '000', g) for g in grdp['from_sido']) or 'none'}")
    print("GRDP counted under another 시도 than in the accounts: "
          + (", ".join(f"{m['name']} ({m['from']} → {m['to']})" for m in grdp["moved"]) or "none"))
    same = {}
    for c in cities:
        same.setdefault(c["name"], []).append(c["full"])
    print("names shared by two cities: " + "; ".join(f"{k}: {' / '.join(v)}" for k, v in same.items() if len(v) > 1))


if __name__ == "__main__":
    main()
