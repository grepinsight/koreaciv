"""Print the numbers that describe the built cities, 시도 and nation: totals, how the five yields make up GRDP,
the leaders of each yield in total and per resident, growth extremes, and which figures came from a fallback.

    uv run python -m pipeline.dev.cities_report
"""

from __future__ import annotations

import json

from ..core.paths import WEB_DATA
from ..core.store import load_interim

JO = 1e12  # 조
MAN = 1e4  # 만
TOP = 10


def line(c: dict) -> str:
    y = c["yields"]
    return (f"  {c['name']:5} {c['states'][0]:3} residents {c['population']:>10,}  " + "  ".join(
        f"{k} {y[k] / JO:7.2f}조" for k in y) + f"  growth {c['growth']:+.1%}")


def identity(doc: dict, o: dict) -> str:
    """Gold as the four yields + the unassigned industries + net taxes, and what is left over (rounding)."""
    parts = sum(v for k, v in o["yields"].items() if k != "gold")
    unassigned = sum(o["gdp_by_industry"][k] or 0 for k in doc["yield_parts"]["unassigned"])
    left = o["gdp"] - parts - unassigned - o["gdp_taxes"]
    return (f"{o['gdp'] / JO:,.3f}조 = four yields {parts / JO:,.3f}조 + unassigned industries {unassigned / JO:,.3f}조 "
            f"+ net taxes on products {o['gdp_taxes'] / JO:,.3f}조, left over {left:,.0f} won")


def leaders(rows: list[dict], key: str, name) -> None:
    """The TOP rows by a yield in total, then per resident."""
    total = sorted(rows, key=lambda o: -o["yields"][key])[:TOP]
    each = sorted(rows, key=lambda o: -o["yields"][key] / o["population"])[:TOP]
    print(f"  {key}, total:        " + ", ".join(f"{name(o)} {o['yields'][key] / JO:.2f}조" for o in total))
    print(f"  {key}, per resident: " + ", ".join(f"{name(o)} {o['yields'][key] / o['population'] / MAN:,.0f}만" for o in each))


def main() -> None:
    cities = json.loads((WEB_DATA / "cities.json").read_text())
    states = json.loads((WEB_DATA / "states.json").read_text())
    nation_doc = json.loads((WEB_DATA / "nation.json").read_text())
    n = nation_doc["nation"]
    grdp = load_interim("kosis_grdp")

    print(f"{len(cities)} cities: {sum(len(c['counties']) > 1 or c['id'].endswith('000') for c in cities)} whole 시도, "
          f"{sum(c['metro'] for c in cities)} with metro=true, {sum(not c['metro'] for c in cities)} 군")
    print(f"nation: residents {n['population']:,} ({nation_doc['vintage']['en']}); GDP {n['gdp'] / JO:,.1f}조 ({n['gdp_year']}); "
          f"jobs at establishments {n['employed']:,}; growth {n['growth']:+.2%} over {n['growth_years']}")
    print("yields: " + ", ".join(f"{y['key']} {n['yields'][y['key']] / JO:,.2f}조 ({n['yields'][y['key']] / n['gdp']:.2%} of GRDP)"
                                 for y in nation_doc["yields"]))
    print(f"GRDP {identity(nation_doc, n)}")
    for label, rows in (("시도", states), ("cities", cities)):
        off = [o for o in rows if any(v is None or v < 0 or v > o["gdp"] for v in o["yields"].values())]
        blank = [o["name"] for o in rows if o["gdp_undisclosed"] is not None]
        print(f"{label}: {len(off)} with a yield that is null, negative or above GRDP; an industry left blank in the table "
              f"(taken as what GRDP leaves): {', '.join(blank) or 'none'}")
    print(f"\nten largest cities by each yield (of {len(cities)}):")
    for y in nation_doc["yields"]:
        leaders(cities, y["key"], lambda c: f"{c['name']}({c['states'][0]})")
    print("\n시도 by each yield:")
    for y in nation_doc["yields"]:
        leaders(states, y["key"], lambda s: s["abbr"])
    print("\nten largest cities by residents:")
    for c in cities[:10]:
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
