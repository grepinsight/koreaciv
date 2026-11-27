"""sources.json – the Almanac's bibliography, generated from the registry + manifests, and
sources_index.json, the few fields of each source that a legend's source line reads.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say.

The page needs a source's title, publisher and vintage before its first frame (legends, panels) and the
rest only on the Almanac's sources page: the index is an eighth of the catalogue's size.
"""

import json
from pathlib import Path

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES: list[str] = []
CATALOGUE, INDEX = "sources.json", "sources_index.json"
PRODUCES = [CATALOGUE, INDEX]
INDEX_KEYS = ("id", "title", "publisher", "vintage")
RUN_LAST = True


def index_of(catalogue: list[dict]) -> list[dict]:
    """The catalogue's rows cut down to INDEX_KEYS, in the same order."""
    return [{key: source[key] for key in INDEX_KEYS} for source in catalogue]


def build() -> None:
    out = []
    for s in SOURCES:
        try:
            payload = load_interim_payload(s.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(s.id)
        used = payload.get("files")  # raw files the latest process() said it used, else cite them all
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {s.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        vintage = payload.get("vintage")
        out.append({**s.info.to_dict(), "vintage": vintage, "files": files})
    write_web(CATALOGUE, out)
    write_web(INDEX, index_of(out))


def check(web_dir) -> list[tuple[str, str]]:
    """The index is the catalogue's own rows, cut down: a source line never says what the Almanac does not."""
    paths = [Path(web_dir) / name for name in (CATALOGUE, INDEX)]
    if not all(p.exists() for p in paths):
        return [("NOTE", f"{INDEX} or {CATALOGUE} missing: the page falls back to source ids in its legends")]
    catalogue, index = (json.loads(p.read_text(encoding="utf-8")) for p in paths)
    if index != index_of(catalogue):
        return [("FAIL", f"{INDEX} is not {CATALOGUE} cut down to {', '.join(INDEX_KEYS)}: rebuild catalog")]
    sizes = [p.stat().st_size for p in paths]
    return [("PASS", f"{INDEX}: {len(index)} sources with {', '.join(INDEX_KEYS)}, {sizes[1] / 1e3:.0f} kB against "
                     f"{sizes[0] / 1e3:.0f} kB for the whole catalogue")]
