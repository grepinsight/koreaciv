"""English names of Korean administrative units.

The 17 시도 have official English names that are not plain romanisations (Gangwon State, Jeju), so they
are a table. 시군구 names follow the Revised Romanization of Korean (문화체육관광부 고시 2000-8): the name is
written as it is pronounced, then a hyphen and the unit suffix (Jongno-gu, Pyeongchang-gun, Yeosu-si), and
sound changes do not cross the hyphen. `romanize` implements the rules place names need: liaison, and
the nasal and liquid assimilations (종로 Jongno, 울릉 Ulleung, 철원 Cheorwon). Consonant clusters in a
final position and the ㅎ contractions do not occur in the names of the 229 units and are not handled.
"""

from __future__ import annotations

import re

SIDO_EN = {
    "서울특별시": "Seoul", "부산광역시": "Busan", "대구광역시": "Daegu", "인천광역시": "Incheon", "광주광역시": "Gwangju",
    "대전광역시": "Daejeon", "울산광역시": "Ulsan", "세종특별자치시": "Sejong", "경기도": "Gyeonggi-do",
    "강원특별자치도": "Gangwon State", "충청북도": "Chungcheongbuk-do", "충청남도": "Chungcheongnam-do",
    "전북특별자치도": "Jeonbuk State", "전라남도": "Jeollanam-do", "경상북도": "Gyeongsangbuk-do",
    "경상남도": "Gyeongsangnam-do", "제주특별자치도": "Jeju",
}
UNIT_EN = {"세종시": "Sejong"}  # the one 시군구 unit that is a whole 시도 and takes its name
SUFFIX_EN = {"시": "si", "군": "gun", "구": "gu"}

_INITIAL = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
_MEDIAL = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo", "we", "wi", "yu",
           "eu", "ui", "i"]
# Final consonants by index: how each sounds at the end of a syllable, and what it becomes when the next
# syllable starts with a vowel and it moves over (None = no final).
_FINAL_SOUND = [None, "k", "k", "k", "n", "n", "n", "t", "l", "k", "m", "l", "l", "l", "p", "l", "m", "p", "p", "t",
                "t", "ng", "t", "t", "k", "t", "p", "t"]
_FINAL_LINKED = {1: "g", 2: "kk", 4: "n", 7: "d", 8: "r", 16: "m", 17: "b", 19: "s", 20: "ss", 22: "j", 23: "ch",
                 24: "k", 25: "t", 26: "p", 27: ""}
_N, _R, _M, _NULL = 2, 5, 6, 11  # initial indices of ㄴ, ㄹ, ㅁ and the silent ㅇ
_NASALISED = {"k": "ng", "t": "n", "p": "m"}


def _split(ch: str) -> tuple[int, int, int] | None:
    code = ord(ch) - 0xAC00
    return (code // 588, code // 28 % 21, code % 28) if 0 <= code < 11172 else None


def romanize(text: str) -> str:
    """Hangul → Revised Romanization, lower case. Characters that are not Hangul syllables pass through
    and break the sound changes."""
    syllables = [_split(ch) or ch for ch in text]
    out = []
    carry = None  # how the previous syllable's final is written once the next initial is known
    for k, s in enumerate(syllables):
        if isinstance(s, str):
            out.append((carry or "") + s)
            carry = None
            continue
        initial, medial, final = s
        prev = syllables[k - 1] if k and not isinstance(syllables[k - 1], str) else None
        head = _INITIAL[initial]
        if prev is not None and prev[2]:
            sound = _FINAL_SOUND[prev[2]]
            if initial == _NULL and prev[2] in _FINAL_LINKED:
                carry = _FINAL_LINKED[prev[2]]
            elif initial in (_N, _M) and sound in _NASALISED:
                carry = _NASALISED[sound]
            elif initial == _R:
                if sound in ("n", "l"):
                    carry, head = "l", "l"
                else:
                    carry, head = _NASALISED.get(sound, sound), "n"
            elif initial == _N and sound == "l":
                carry, head = "l", "l"
        out.append((carry or "") + head + _MEDIAL[medial])
        carry = _FINAL_SOUND[final]
    return "".join(out) + (carry or "")


def unit_name_en(name: str) -> str:
    """A 시도, 시, 군 or 구 name in English: 서울특별시 → Seoul, 종로구 → Jongno-gu, 중구 → Jung-gu."""
    if name in SIDO_EN or name in UNIT_EN:
        return SIDO_EN.get(name) or UNIT_EN[name]
    suffix = SUFFIX_EN.get(name[-1:])
    if suffix and len(name) > 1:
        return romanize(name[:-1]).capitalize() + "-" + suffix
    return romanize(name).capitalize()


def place_name_en(name: str) -> str:
    """A name without its unit suffix (수원, 평창) in English."""
    return romanize(name).capitalize()


_WORD_START = re.compile(r"(?<![a-z])[a-z]")


def name_en(name: str) -> str:
    """Any Korean name romanised with each word capitalised: 대흥 → Daeheung, 4.19민주묘지 → 4.19Minjumyoji."""
    return _WORD_START.sub(lambda m: m.group().upper(), romanize(name))
