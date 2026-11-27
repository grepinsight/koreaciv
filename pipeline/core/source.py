"""The contract every data source implements.

A source does two things:

* ``fetch``   – download raw files (cached; see core.fetch)
* ``process`` – turn raw files into a tidy JSON-able dict, saved as
                data/interim/<id>.json

Sources know nothing about hexes, cities or the UI. Combining sources into
what the map shows is the job of the builders in pipeline/build/.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import fetch
from .paths import RAW
from .text import Bi


@dataclass(frozen=True)
class SourceInfo:
    id: str
    title: Bi
    publisher: str  # language-neutral: an agency's own name, with its English name in brackets where it has one
    homepage: str
    license: Bi
    description: Bi
    used_for: list[Bi] = field(default_factory=list)

    def __post_init__(self):
        for name in ("title", "license", "description", *range(len(self.used_for))):
            value = self.used_for[name] if isinstance(name, int) else getattr(self, name)
            if not isinstance(value, Bi):
                raise TypeError(f"source {self.id}: {name} must be bi(en, ko), got {value!r}")

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "publisher": self.publisher, "homepage": self.homepage,
                "license": self.license, "description": self.description, "used_for": list(self.used_for)}


class Source:
    info: SourceInfo
    # Ids of other sources whose interim this source's process() reads (the admin table, to join names and
    # codes). `process` runs those first. fetch() must not need any interim: it runs before every process.
    needs: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return self.info.id

    @property
    def raw_dir(self) -> Path:
        return RAW / self.id

    @property
    def offline(self) -> bool:
        """True under --offline: use cached files only and skip discovery requests."""
        return fetch.OFFLINE

    def download(
        self, url: str, rel_path: str, *, force: bool = False, headers: dict | None = None, expect_binary: bool = False,
        data: bytes | None = None, extra: dict | None = None,
    ) -> Path:
        return fetch.download(
            self.id, url, rel_path, force=force, headers=headers, expect_binary=expect_binary, data=data, extra=extra
        )

    def download_prefix(self, url: str, rel_path: str, prefix: str, *, header_start: str = "", force: bool = False) -> Path:
        """Header + the block of lines starting with `prefix` only (see fetch.download_prefix)."""
        return fetch.download_prefix(self.id, url, rel_path, prefix, header_start=header_start, force=force)

    def discard(self, rel_path: str) -> None:
        """Forget a bad cached file (and its manifest entry) so the next fetch retries it."""
        fetch.discard(self.id, rel_path)

    def fetch(self, force: bool = False) -> None:
        raise NotImplementedError

    def process(self) -> dict:
        """Return processed data.

        May include "vintage" (e.g. "2025, twelve months") and "_files" (raw files actually
        used, relative to data/raw/<id>/; the Almanac cites only those).
        """
        raise NotImplementedError
