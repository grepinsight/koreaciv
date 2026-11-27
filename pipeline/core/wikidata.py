"""Wikidata's public SPARQL endpoint, for the coordinates of named things a statistics table lists without them.

One cached JSON file per query. `rows()` flattens the answer; `point()` reads a coordinate literal.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
from pathlib import Path

from . import fetch

ENDPOINT = "https://query.wikidata.org/sparql"
HOMEPAGE = "https://www.wikidata.org/"
LICENSE = "CC0 1.0 (Wikidata)"
_POINT = re.compile(r"Point\(([-\d.]+) ([-\d.]+)\)")
SOUTH_KOREA = "wd:Q884"
# The endpoint has been seen limiting clients to one request a minute, answering HTTP 429 with a
# Retry-After of 1,000 s to a client that asks sooner. Uncached queries are spaced two minutes apart, and
# a refused one is not repeated: asking again restarts the penalty.
PAUSE_S = 120
_last_request = 0.0


def download(source_id: str, query: str, rel_path: str, *, force: bool = False) -> Path:
    global _last_request
    url = f"{ENDPOINT}?format=json&query={urllib.parse.quote(' '.join(query.split()))}"
    dest = fetch.RAW / source_id / rel_path
    if fetch.OFFLINE or (dest.exists() and not force):
        return fetch.download(source_id, url, rel_path)
    wait = _last_request + PAUSE_S - time.monotonic()
    if _last_request and wait > 0:
        time.sleep(wait)
    try:
        return fetch.download(
            source_id, url, rel_path, force=force, timeout=120, headers={"Accept": "application/sparql-results+json"}
        )
    except urllib.error.HTTPError as exc:
        if exc.code != 429:
            raise
        retry = exc.headers.get("Retry-After", "?")
        raise RuntimeError(
            f"Wikidata is rate-limiting this address (HTTP 429, Retry-After {retry} s). Run the fetch again after "
            f"that; {rel_path} is the first file still missing."
        ) from exc
    finally:
        _last_request = time.monotonic()


def rows(path: Path) -> list[dict[str, str]]:
    """One {variable: value} per result row; unbound variables are absent."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    return [{k: v["value"] for k, v in b.items()} for b in doc["results"]["bindings"]]


def point(wkt: str | None) -> tuple[float, float] | None:
    """(lon, lat) of a WKT `Point(lon lat)` literal."""
    m = _POINT.search(wkt or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def download_entity(source_id: str, item: str, rel_path: str, *, force: bool = False) -> Path:
    """One item's own record (not a query: this endpoint is not the rate-limited query service)."""
    return fetch.download(source_id, f"https://www.wikidata.org/wiki/Special:EntityData/{item}.json", rel_path, force=force)


def entity_row(path: Path, item: str) -> dict:
    """{qid, ko, en, lon, lat} of an item record saved by download_entity()."""
    entity = json.loads(Path(path).read_text(encoding="utf-8"))["entities"][item]
    labels = entity.get("labels", {})
    claims = entity.get("claims", {}).get("P625") or []
    value = claims[0]["mainsnak"]["datavalue"]["value"] if claims else None
    return {
        "qid": item, "ko": (labels.get("ko") or {}).get("value"), "en": (labels.get("en") or {}).get("value"),
        "lon": value["longitude"] if value else None, "lat": value["latitude"] if value else None,
    }
