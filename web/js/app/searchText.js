// Text matching for the search box, for any script. NFD splits a Hangul syllable into its jamo, so a prefix match
// also works part-way through a syllable ("수" starts both 수원 and 순천) and while an IME is still composing.

/** Lower-cased letters and digits of any script, accents dropped, everything else collapsed to single spaces. */
export const normalize = (s) =>
  String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/**
 * How well a normalized query matches an entry {n: name, full: longer name, abbr?}; lower is better, -1 is no match.
 * 0 exact name or abbreviation, 1 name prefix, 2 / 3 word prefix in the name / full name, 4 / 5 anywhere in them.
 */
export function matchScore(e, q) {
  if (e.abbr && e.abbr === q) return 0;
  if (e.n.startsWith(q)) return e.n === q ? 0 : 1;
  if ((" " + e.n).includes(" " + q)) return 2;
  if ((" " + e.full).includes(" " + q)) return 3;
  if (e.n.includes(q)) return 4;
  if (e.full.includes(q)) return 5;
  return -1;
}
