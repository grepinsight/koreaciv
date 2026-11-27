"""OpenStreetMap through the public Overpass servers: one cached file per query.

The servers refuse a browser User-Agent and answer 429, 502 or 504 when busy, so a query goes to each
endpoint in turn, with a pause before every retry, and is never sent again once its answer is cached.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
from pathlib import Path

from . import fetch

ENDPOINTS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
PAUSE_S = 45
ROUNDS = 2
KOREA = 'area["ISO3166-1"="KR"][admin_level=2]->.kr;'


def korea_query(body: str, timeout_s: int = 240) -> str:
    """A query over the South Korea area; `body` uses `(area.kr)` and ends with its own `out` statement."""
    return f"[out:json][timeout:{timeout_s}];{KOREA}{body}"


def download(source_id: str, query: str, rel_path: str, *, force: bool = False) -> Path:
    """Fetch `query` to data/raw/<source_id>/<rel_path> (cached), trying each endpoint ROUNDS times."""
    last: Exception | None = None
    for attempt, endpoint in enumerate(ENDPOINTS * ROUNDS):
        if attempt and not fetch.OFFLINE:
            time.sleep(PAUSE_S)
        try:
            return fetch.download(source_id, f"{endpoint}?data={urllib.parse.quote(query)}", rel_path, force=force)
        except fetch.OfflineError:
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            print(f"      {endpoint} failed ({exc})")
            last = exc
    raise RuntimeError(f"no Overpass server answered the query for {source_id}/{rel_path}: {last}")


def load(path: Path) -> tuple[list[dict], str]:
    """(elements, the date of the OSM data) of a cached answer. An answer cut short by the server's own
    timeout is still valid JSON with a `remark`: that is an error, not a short result."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    remark = doc.get("remark")
    if remark and "error" in remark.lower():
        raise ValueError(f"{path.name}: the Overpass answer is incomplete ({remark})")
    elements = doc.get("elements", [])
    if not elements:
        raise ValueError(f"{path.name}: the Overpass answer holds no elements (remark: {remark!r})")
    return elements, (doc.get("osm3s") or {}).get("timestamp_osm_base", "unknown date")
