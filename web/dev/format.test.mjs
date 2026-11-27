// Pure-logic checks for the number formats and the search matcher. Run: node web/dev/format.test.mjs
import assert from "node:assert/strict";
import { compact, popShort, money, moneyBare, moneyFull, parseAmount, setCurrency, isMoney, yieldValue, yieldBare } from "../js/format.js";
import { setLang } from "../js/i18n.js";
import { normalize, normalizeQuery, matchScore, initials, initialsQuery, matchInitials } from "../js/app/searchText.js";

const eq = (got, want) => assert.equal(got, want);

// Won in Korean: 만, 억, 조.
setLang("ko");
eq(money(2404e12, "krw"), "₩2,404조");
eq(money(512e12, "krw"), "₩512조");
eq(money(8300e8, "krw"), "₩8,300억");
eq(money(12.34e12, "krw"), "₩12.3조");
eq(money(3e12, "krw"), "₩3조");
eq(money(9999.6e8, "krw"), "₩1조", "rounds into the next unit instead of printing 10,000억");
eq(money(99.97e12, "krw"), "₩100조");
eq(money(4.5e8, "krw"), "₩4.5억");
eq(money(42150000, "krw"), "₩4,215만");
eq(money(650000, "krw"), "₩65만");
eq(money(99996000, "krw"), "₩1억");
eq(money(8500, "krw"), "₩8,500");
eq(money(-512e12, "krw"), "-₩512조");
eq(money(null, "krw"), "–");
eq(moneyBare(512e12, "krw"), "512조");
eq(moneyFull(2404.1234e12, "krw"), "₩2,404조 1,234억");
eq(moneyFull(325000000, "krw"), "₩3억 2,500만");
eq(moneyFull(42150000, "krw"), "₩4,215만");
eq(moneyFull(1e12 - 1e3, "krw"), "₩1조");
eq(moneyFull(3e8, "krw"), "₩3억");
eq(yieldValue({ unit: "krw" }, 512e12), "₩512조");
eq(yieldBare({ unit: "krw" }, 8300e8), "8,300억");

// Won in English: millions, billions, trillions; no 만, 억 or 조, and no T or Q.
setLang("en");
eq(money(2404e12, "krw"), "₩2,404tn");
eq(money(512e12, "krw"), "₩512tn");
eq(money(12.34e12, "krw"), "₩12.3tn");
eq(money(3e12, "krw"), "₩3tn");
eq(money(1e12, "krw"), "₩1tn");
eq(money(999.4e9, "krw"), "₩999bn");
eq(money(999.6e9, "krw"), "₩1tn", "rounds into the next unit instead of printing 1,000bn");
eq(money(8300e8, "krw"), "₩830bn");
eq(money(99.97e9, "krw"), "₩100bn");
eq(money(1e9, "krw"), "₩1bn");
eq(money(999.6e6, "krw"), "₩1bn");
eq(money(4.5e8, "krw"), "₩450mn");
eq(money(42180000, "krw"), "₩42.2mn");
eq(money(1e6, "krw"), "₩1mn");
eq(money(999960, "krw"), "₩1mn");
eq(money(949999, "krw"), "₩949,999", "under a million the amount is written out");
eq(money(650000, "krw"), "₩650,000");
eq(money(8500, "krw"), "₩8,500");
eq(money(0, "krw"), "₩0");
eq(money(-512e12, "krw"), "-₩512tn");
eq(money(null, "krw"), "–");
eq(moneyBare(512e12, "krw"), "512tn");
eq(moneyFull(2404.1234e12, "krw"), "₩2,404.12 trillion");
eq(moneyFull(1e12 - 1e3, "krw"), "₩1 trillion");
eq(moneyFull(999.99e9, "krw"), "₩999.99 billion");
eq(moneyFull(325000000, "krw"), "₩325 million");
eq(moneyFull(42150000, "krw"), "₩42.15 million");
eq(moneyFull(3e8, "krw"), "₩300 million");
eq(moneyFull(999999, "krw"), "₩1 million");
eq(moneyFull(84780, "krw"), "₩84,780");
for (const v of [2404e12, 8300e8, 42150000, 650000]) {
  assert.doesNotMatch(money(v, "krw") + moneyFull(v, "krw"), /[만억조QT]/, "nothing an English reader cannot parse");
}
eq(parseAmount("₩830bn"), 830e9);
eq(parseAmount("2,412tn"), 2412e12);
eq(parseAmount("42.2mn"), 42.2e6);
eq(parseAmount("1.5 trillion"), 1.5e12);
eq(yieldValue({ unit: "krw" }, 512e12), "₩512tn");
eq(yieldBare({ unit: "krw" }, 8300e8), "830bn");

eq(money(29298013000000, "usd"), "$29.3T");
eq(moneyFull(84780, "usd"), "$84,780");
eq(moneyBare(2442500140000, "usd"), "2.44T");

assert.ok(isMoney("krw") && isMoney("usd") && !isMoney("people") && !isMoney(undefined) && !isMoney("toString"));
eq(yieldValue({ unit: "jobs" }, 1728726), "1.7M");

setCurrency("usd");
eq(money(84780), "$84.8K");
setCurrency("nonsense");
eq(money(84780), "$84.8K", "an unknown unit leaves the currency alone");
setCurrency("krw");
eq(money(84780), "₩84,780");

eq(compact(999600), "1.0M");
eq(compact(1234), "1.2K");
eq(compact(9400000), "9.4M");
eq(popShort(999600), "1.0M");
eq(popShort(9668465), "9.7M");
eq(popShort(51000000), "51M");

const entry = (name, full = "", abbr = "") => ({ n: normalize(name), full: normalize(full), abbr: normalize(abbr) });
const hit = (e, q) => matchScore(e, normalize(q));
eq(hit(entry("서울"), "서울"), 0);
eq(hit(entry("수원", "경기도 수원시"), "수원"), 0);
eq(hit(entry("수원시"), "수원"), 1);
eq(hit(entry("수원"), "수"), 1, "a bare syllable is a prefix of the next one");
eq(hit(entry("순천"), "수"), 1, "and of a syllable that adds a final consonant");
eq(hit(entry("서울특별시", "", "서울"), "서울"), 0, "a 시도 matches by its short name");
eq(hit(entry("평창", "강원특별자치도 평창군"), "강원"), 3);
eq(hit(entry("부산"), "서울"), -1);
eq(hit(entry("Café Séoul"), "cafe seoul"), 0, "accents and case are ignored in Latin names");
eq(hit(entry("Jeju Island", "Jeju Special Self-Governing Province"), "island"), 2);
eq(normalize("  충청북도, 청주시–상당구 "), normalize("충청북도 청주시 상당구"));

// A 구 inside a metropolitan city: found by its name, by its romanized name, and under its city's full name.
const gu = { n: normalize("해운대구"), full: normalize("부산광역시 해운대구"), en: normalize("Haeundae-gu") };
eq(matchScore(gu, normalize("해운대")), 1);
eq(matchScore(gu, normalize("Haeundae")), 1);
eq(matchScore(gu, normalize("부산광역시")), 3);
eq(matchScore({ n: normalize("강남구"), full: normalize("서울특별시 강남구"), en: normalize("Gangnam-gu") }, normalize("강남")), 1);
eq(matchInitials({ ini: initials("해운대구"), iniFull: initials("부산광역시 해운대구") }, initialsQuery("ㅎㅇㄷ")), 1, "초성 finds a 구");

// 초성 search: bare consonants match the first consonant of each syllable.
const named = (name, full = "") => ({ ini: initials(name), iniFull: initials(full) });
const lead = (e, raw) => matchInitials(e, initialsQuery(raw));
eq(initials("서울특별시"), "ㅅㅇㅌㅂㅅ");
eq(initials("까치 Bridge 2호"), "ㄲㅊㅎ", "only Hangul syllables count");
eq(initialsQuery("ㅅㅇ"), "ㅅㅇ");
eq(initialsQuery(" ㅅ ㅇ "), "ㅅㅇ");
eq(initialsQuery("ㄳ"), "ㄱㅅ", "a cluster the keyboard joined is two consonants");
eq(initialsQuery("서ㅇ"), null, "a syllable makes it an ordinary query");
eq(initialsQuery("ㅏ"), null);
eq(initialsQuery(""), null);
eq(lead(named("서울"), "ㅅㅇ"), 0);
eq(lead(named("수원"), "ㅅㅇ"), 0);
eq(lead(named("서울"), "ㅅ"), 1);
eq(lead(named("성남"), "ㅅㅇ"), -1);
eq(lead(named("세종", "세종특별자치시"), "ㅅㅈㅌ"), 3);
eq(lead(named("고성", "강원특별자치도 고성군"), "ㄳ"), 0);
eq(lead(named("부산"), "ㅅ"), 4, "inside the name ranks after a start");
eq(lead(named("의정부", "경기도 의정부시"), "ㅂㅅ"), -1, "a match that only spans words of the longer name is noise");

// A consonant the IME has not joined to a vowel yet still finds the place being typed.
const typing = (e, raw) => matchScore(e, normalizeQuery(raw));
eq(typing(entry("서울"), "서ㅇ"), 1);
eq(typing(entry("서울"), "서우"), 1);
eq(typing(entry("서울"), "서울"), 0);
eq(typing(entry("서산"), "서ㅇ"), -1);
eq(typing(entry("수원"), "수원 "), 0);

// --- the whole index, from the real files: cities, 시도, the 구 of the metropolitan cities and the 일반구 ------------------
{
  const { readFileSync } = await import("node:fs");
  const { searchEntries, searchRank } = await import("../js/app/searchText.js");
  const load = (name) => JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8"));
  const world = load("world"), cities = load("cities");
  const byId = new Map(cities.map((c) => [c.id, c]));
  const cityOf = new Map();
  for (const c of cities) if ((c.counties?.length || 0) > 1) for (const g of c.counties) cityOf.set(g, c);
  const entries = searchEntries({
    cities,
    states: world.states.map((s) => ({ name: s.name, name_en: s.name_en, abbr: s.abbr })),
    counties: world.counties.map((c, index) => ({ index, name: c.name, name_en: c.name_en, city: cityOf.get(c.geoid) })).filter((c) => c.city),
    districts: world.general_gu.map((g) => ({ name: g.name, name_en: g.name_en, cell: g.cell, city: byId.get(g.cbsa) })),
  });
  const first = (q) => searchRank(entries, q)[0];
  const found = (q) => searchRank(entries, q).map((e) => `${e.kind}:${e.place.name}`);
  eq(world.general_gu.length, 35, "the 일반구 of the 12 시 that have them");
  assert.ok(world.general_gu.every((g) => byId.has(g.cbsa) && Number.isInteger(g.cell)), "each names its city and a hex");
  for (const [q, name, city] of [["분당", "분당구", "성남"], ["영통", "영통구", "수원"], ["일산동구", "일산동구", "고양"], ["ㅂㄷ", "분당구", "성남"], ["bundang", "분당구", "성남"], ["Yeongtong", "영통구", "수원"]]) {
    const e = first(q);
    eq(`${e?.kind}:${e?.place.name}:${e?.city.name}`, `gu:${name}:${city}`, `"${q}" finds ${name} of ${city}`);
  }
  // 포항 has a 남구 and a 북구 like the metropolitan cities, so the same name is found once per city.
  assert.ok(found("북구").filter((x) => x.endsWith(":북구")).length >= 5, "every 북구, 포항's among them");
  assert.ok(searchRank(entries, "북구", 20).some((e) => e.kind === "gu" && e.city.name === "포항"));
  eq(first("수원").kind, "city", "a city still comes before its own 구");
  eq(first("해운대").kind, "county");
  eq(first("경기").kind, "state");
  eq(first("ㅅㅇ").place.name, "서울");
}

console.log("format and search: all checks passed");
