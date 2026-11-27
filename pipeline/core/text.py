"""Text the interface shows in two languages.

Every human-readable string the pipeline writes into web/data is built with `bi(en, ko)` and lands in
the JSON as `{"en": ..., "ko": ...}`. Language-neutral strings (codes, ids, Korean place names, colours,
URLs) stay plain strings. docs/DATA_CONTRACTS.md lists which field is which; pipeline/text_fields.py is
that list as data, and `pipeline check` enforces it.
"""

from __future__ import annotations

LANGS = ("en", "ko")
# Characters the project's writing rules ban in its own copy: the middle dot and the spaced em dash.
BANNED = {chr(0xB7): "middle dot (U+00B7)", f" {chr(0x2014)} ": "spaced em dash"}


def banned_in(text: str) -> list[str]:
    """Names of the banned characters found in `text`."""
    return [name for chars, name in BANNED.items() if chars in text]


class Bi(dict):
    """A text in English and Korean. A dict, so json.dumps writes {"en", "ko"} with no special case."""

    def __init__(self, en: str, ko: str):
        for lang, value in (("en", en), ("ko", ko)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"bi(): the {lang} side is empty (en={en!r}, ko={ko!r})")
            if found := banned_in(value):
                raise ValueError(f"bi(): {', '.join(found)} in the {lang} side: {value!r}")
        super().__init__(en=en, ko=ko)

    @property
    def en(self) -> str:
        return self["en"]

    @property
    def ko(self) -> str:
        return self["ko"]

    def __add__(self, other) -> "Bi":
        other = as_bi(other)
        return Bi(self.en + other.en, self.ko + other.ko)


def bi(en: str, ko: str) -> Bi:
    return Bi(en, ko)


def is_bi(value) -> bool:
    """True for a `{en, ko}` object as it comes back from JSON."""
    return isinstance(value, dict) and set(value) == set(LANGS)


def as_bi(value) -> Bi:
    """A Bi from one read back from an interim file (a plain dict by then)."""
    if isinstance(value, Bi):
        return value
    if not is_bi(value):
        raise TypeError(f"not a bilingual text: {value!r}")
    return Bi(value["en"], value["ko"])


def join(parts, sep: str = " ", sep_ko: str | None = None) -> Bi:
    """The parts joined language by language, skipping None; `sep_ko` when Korean joins differently."""
    parts = [as_bi(p) for p in parts if p is not None]
    return Bi(sep.join(p.en for p in parts), (sep if sep_ko is None else sep_ko).join(p.ko for p in parts))


def same(text: str) -> Bi:
    """A text that reads the same in both languages (a publisher's own table title, a proper name)."""
    return Bi(text, text)
