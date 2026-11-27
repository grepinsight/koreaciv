// Text matching for the search box, for any script. NFD splits a Hangul syllable into its jamo, so a prefix match
// also works part-way through a syllable ("수" starts both 수원 and 순천) and while an IME is still composing.
// A query of bare consonants is a 초성 search: "ㅅㅇ" finds 서울 and 수원 by the first consonant of each syllable.

const LEADS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"; // the 19 initial consonants, in Unicode syllable order
// A 2-set keyboard joins two consonants typed without a vowel into one cluster jamo ("ㄱ" then "ㅅ" shows as "ㄳ").
const CLUSTERS = { ㄳ: "ㄱㅅ", ㄵ: "ㄴㅈ", ㄶ: "ㄴㅎ", ㄺ: "ㄹㄱ", ㄻ: "ㄹㅁ", ㄼ: "ㄹㅂ", ㄽ: "ㄹㅅ", ㄾ: "ㄹㅌ", ㄿ: "ㄹㅍ", ㅀ: "ㄹㅎ", ㅄ: "ㅂㅅ" };
const SYLLABLE_0 = 0xac00, SYLLABLES = 11172, PER_LEAD = 21 * 28;

/** Lower-cased letters and digits of any script, accents dropped, everything else collapsed to single spaces. */
export const normalize = (s) =>
  String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/** The initial consonant of every Hangul syllable in a name, as keyboard jamo: 서울특별시 → "ㅅㅇㅌㅂㅅ". */
export function initials(s) {
  let out = "";
  for (const ch of String(s || "").normalize("NFC")) {
    const k = ch.codePointAt(0) - SYLLABLE_0;
    if (k >= 0 && k < SYLLABLES) out += LEADS[Math.floor(k / PER_LEAD)];
  }
  return out;
}

const expand = (s) => [...s].map((ch) => CLUSTERS[ch] || ch).join("");

/** The consonants of a 초성 query ("ㅅㅇ", "ㄳ" → "ㄱㅅ"), or null when the query is anything else. */
export function initialsQuery(raw) {
  const q = expand(String(raw || "").replace(/\s+/g, ""));
  return q && [...q].every((ch) => LEADS.includes(ch)) ? q : null;
}

/**
 * normalize() for what is being typed: a consonant left at the end by the IME ("서ㅇ" on the way to 서울) becomes
 * the leading consonant of the next syllable, so the results do not empty out between two keystrokes.
 */
export function normalizeQuery(raw) {
  const s = String(raw || "").trimEnd();
  const lead = LEADS.indexOf(s.slice(-1));
  if (s.length < 2 || lead < 0) return normalize(s);
  return normalize(s.slice(0, -1)) + String.fromCodePoint(0x1100 + lead);
}

/**
 * How well a normalized query matches an entry {n: name, full: longer name, abbr?, en?: English name}; lower is
 * better, -1 is no match. 0 exact name or abbreviation, 1 name prefix, 2 / 3 word prefix in the name / full name,
 * 4 / 5 anywhere in them. The English name scores like the name.
 */
export function matchScore(e, q) {
  if (e.abbr && e.abbr === q) return 0;
  if (e.n.startsWith(q)) return e.n === q ? 0 : 1;
  if (e.en?.startsWith(q)) return e.en === q ? 0 : 1;
  if ((" " + e.n).includes(" " + q) || (e.en && (" " + e.en).includes(" " + q))) return 2;
  if ((" " + e.full).includes(" " + q)) return 3;
  if (e.n.includes(q) || e.en?.includes(q)) return 4;
  if (e.full.includes(q)) return 5;
  return -1;
}

/**
 * The same scale for a 초성 query against an entry's {ini: initials of the name, iniFull: of the longer name}:
 * 0 the whole name, 1 its start, 3 the start of the longer name, 4 inside the name, -1 no match. Inside the longer
 * name does not count: "ㅂㅅ" would find 의정부 through 경기도 의정부시.
 */
export function matchInitials(e, q) {
  if (e.ini.startsWith(q)) return e.ini === q ? 0 : 1;
  if (e.iniFull.startsWith(q)) return 3;
  if (e.ini.includes(q)) return 4;
  return -1;
}
