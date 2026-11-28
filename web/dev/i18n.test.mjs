// The two-language layer: dictionaries, data text, language choice, Korean numbers. Run: node web/dev/i18n.test.mjs
import assert from "node:assert/strict";
import { AREAS, AREA_NAMES, LANGS, L, lazy, loadAreas, t, detectLang, getLang, hasKey, isBilingual, localize, onLangChange, setLang, templateParams, withLang, yearMonth } from "../js/i18n.js";
import { compact, count3, int, money, parseAmount, pct, popShort } from "../js/format.js";

const eq = (got, want, why) => assert.equal(got, want, why);
// Built from code points, so this file passes the same search for the two banned marks that it enforces.
const MIDDLE_DOT = String.fromCodePoint(0xb7), SPACED_EM_DASH = ` ${String.fromCodePoint(0x2014)} `;

// --- dictionaries -------------------------------------------------------------------------------------------------
assert.deepEqual([...LANGS].sort(), ["en", "ko"]);
let keys = 0;
// A dictionary that has not arrived: t() gives "", never the raw key, and says so once.
{
  const warn = console.warn, said = [];
  console.warn = (m) => said.push(m);
  assert.equal("advisors" in AREAS, false, "the advisors' dictionary is not part of the first screen");
  assert.equal(t("advisors.main_people"), "", "a key whose dictionary is on its way reads as nothing");
  assert.equal(t("advisors.main_land"), "");
  console.warn = warn;
  assert.equal(said.length, 1, "one warning per dictionary");
  assert.equal(t("topbar.no_such_key"), "topbar.no_such_key", "a key missing from a loaded dictionary still shows as the gap it is");
  await assert.rejects(loadAreas("nonsense"));
  const mod = await lazy(() => Promise.resolve({ ok: true }), ["help"])();
  assert.ok(mod.ok && AREAS.help, "lazy() resolves to the module once its dictionaries are in");
  await loadAreas(...AREA_NAMES);
  assert.notEqual(t("advisors.main_people"), "");
  assert.equal(Object.keys(AREAS).length, AREA_NAMES.length);
}

for (const [area, dict] of Object.entries(AREAS)) {
  assert.deepEqual(Object.keys(dict).sort(), ["en", "ko"], `${area}: exactly the two languages`);
  const en = Object.keys(dict.en), ko = Object.keys(dict.ko);
  assert.deepEqual(en.filter((k) => !(k in dict.ko)), [], `${area}: keys with no Korean`);
  assert.deepEqual(ko.filter((k) => !(k in dict.en)), [], `${area}: keys with no English`);
  for (const k of en) {
    keys++;
    for (const lang of LANGS) {
      const s = dict[lang][k], id = `${area}.${k} (${lang})`;
      eq(typeof s, "string", `${id} is a string`);
      assert.ok(s.trim().length > 0, `${id} is empty`);
      assert.ok(!s.includes(MIDDLE_DOT), `${id} holds a middle dot`);
      assert.ok(!s.includes(SPACED_EM_DASH), `${id} holds a spaced em dash`);
      assert.match(k, /^[a-z0-9_]+$/, `${id}: an id, not a sentence`);
    }
    assert.deepEqual(templateParams(dict.ko[k]), templateParams(dict.en[k]), `${area}.${k}: the two languages name different parameters`);
  }
}
assert.ok(keys > 900, `expected the whole interface in the dictionaries, found ${keys} keys`);

// --- vocabulary: the interface says what the data files say -------------------------------------------------------------
// One word per thing, in both places. Each entry is a form that was in use and was retired; the data's word is beside it.
const RETIRED_KO = [
  [/타일/, "a hex is 육각형, counted in 칸"],
  [/육각(?!형)/, "육각형, never the bare 육각"],
  [/인구 이동/, "migration is 인구이동, one word"],
  [/인구 변화|증가율/, "population change is 인구 증감"],
  [/승용차 출근|자가용/, "driving to work is 승용차 통근"],
  [/농림어업 숙련 직업|농림어업 숙련종사자/, "the occupation group is 농림어업 숙련 종사자"],
  [/시티 뷰|도시 뷰|도시 보기/, "the City View is 도시 화면"],
  [/신앙/, "the faith group is 종교"],
  [/근로자 1인당 근로소득|평균 급여/, "the wage figure is 1인당 평균 총급여"],
  [/합니다[.。]|습니다[.。]/, "the interface speaks 해요체"],
];
const RETIRED_EN = [
  [/wage income per employee/i, "the figure is average total pay per employee (1인당 평균 총급여)"],
  [/average (pay|wage)\b/i, "average total pay: non-taxable pay is left out, and the name says which pay"],
];
for (const [area, dict] of Object.entries(AREAS)) {
  for (const [k, s] of Object.entries(dict.ko)) for (const [re, why] of RETIRED_KO) assert.ok(!re.test(s), `${area}.${k} (ko) "${s}": ${why}`);
  for (const [k, s] of Object.entries(dict.en)) for (const [re, why] of RETIRED_EN) assert.ok(!re.test(s), `${area}.${k} (en) "${s}": ${why}`);
}
eq(AREAS.advisors.ko.main_prosperity, "번영", "the prosperity advisor carries its group's name");
eq(AREAS.advisors.ko.data_prosperity, "번영");
eq(AREAS.advisors.ko.data_faith, "종교");
eq(AREAS.city.ko.kind, "도시 화면");

// --- no key without a reader ----------------------------------------------------------------------------------------
// Every key is named somewhere under web/js or in index.html, either whole ("panel.gdp") or by a template that
// builds it. The templates are listed here with the keys each one reaches, as tightly as the code that fills them.
{
  const { readFileSync, readdirSync, statSync } = await import("node:fs");
  const root = new URL("../", import.meta.url);
  const sources = [];
  const walk = (dir) => {
    for (const name of readdirSync(new URL(dir, root))) {
      const rel = `${dir}${name}`;
      if (statSync(new URL(rel, root)).isDirectory()) { if (rel !== "js/i18n") walk(`${rel}/`); }
      else if (name.endsWith(".js")) sources.push(readFileSync(new URL(rel, root), "utf8"));
    }
  };
  walk("js/");
  sources.push(readFileSync(new URL("index.html", root), "utf8"));
  const src = sources.join("\n");
  const BUILT = [
    /^panel\.src_(residents|gdp|jobs|farm)$/, // ui/infoPanel.js, ui/pedia.js: one per vintage
    /^start\.(risk|income|vote)$/, // app/start.js: a lens story's id
    /^report\.(highest|median|lowest)_of$/, /^report\.(focus|fastest|shrinking|slowest)_/, // ui/yieldReport.js
    /^layers\.(roads|rail|hubs|wonders)(_title)?$/, /^layers\.kind_/, // ext/layers
    /^help\.(group|do|key)_/, // app/help.js: the rows of the sheet
    /^city\.(cmp|cz_row|cz_noun|cz_s|cz_p|cz_sub|dc_short|ind|tab|land)_/, // the City View's tables
    /^map\.terrain_/, /^lenses\.basis_/, /^list\.(title|col)_/, /^almanac\.cat_/, /^advisors\.main_/,
  ];
  const unread = [];
  for (const [area, dict] of Object.entries(AREAS)) for (const k of Object.keys(dict.en)) {
    const id = `${area}.${k}`;
    if (src.includes(`"${id}"`) || src.includes(`'${id}'`) || src.includes(`\`${id}\``) || BUILT.some((re) => re.test(id))) continue;
    unread.push(id);
  }
  assert.deepEqual(unread, [], "dictionary keys nothing reads");

  // The City View names an industry by its short name (city.ind_<key>) and falls back to the raw key: every industry
  // key of the jobs and the GRDP tables has one, and no short name is left for a key the data does not use.
  const nation = JSON.parse(readFileSync(new URL("data/nation.json", root), "utf8"));
  const used = new Set([...Object.keys(nation.industries), ...Object.keys(nation.gdp_industries)]);
  const named = Object.keys(AREAS.city.en).filter((k) => k.startsWith("ind_") && k !== "ind_title").map((k) => k.slice(4));
  assert.deepEqual([...used].filter((k) => !named.includes(k)), [], "industries shown under their raw key");
  assert.deepEqual(named.filter((k) => !used.has(k)), [], "short names for industries the data does not have");
}

// --- t() ----------------------------------------------------------------------------------------------------------
eq(getLang(), "en", "English until something chooses");
eq(t("topbar.share"), "Share");
eq(t("common.people", { n: "9.7M" }), "9.7M people");
eq(t("city.sites", { n: 1 }), "1 mapped site. Click one to fly there.", "one");
eq(t("city.sites", { n: 3 }), "3 mapped sites. Click one to fly there.", "many");
eq(t("nowhere.nothing"), "nowhere.nothing", "a missing key shows itself");
assert.ok(hasKey("panel.gdp") && !hasKey("panel.nope"));
assert.deepEqual(templateParams("{n} {n|city|cities} in {name}"), ["n", "name"]);
assert.deepEqual(templateParams("{n|is|are} here"), [], "a plural selector alone is not a parameter");

const heard = [];
const off = onLangChange((l) => heard.push(l));
eq(setLang("ko"), true);
eq(setLang("ko"), false, "the same language again changes nothing");
eq(setLang("fr"), false, "an unknown language is refused");
assert.deepEqual(heard, ["ko"]);
eq(t("topbar.share"), "공유");
eq(t("common.people", { n: "5,112만" }), "5,112만 명", "a counter stands apart from 만");
eq(t("common.people", { n: "8,500" }), "8,500명", "and joins a bare number");
eq(t("city.sites", { n: 3 }), "지도에 표시된 시설 3곳. 누르면 그곳으로 이동해요.");

// --- data text ----------------------------------------------------------------------------------------------------
eq(L("서울"), "서울", "a plain string is language-neutral");
eq(L({ en: "Food", ko: "식량" }), "식량");
eq(L({ en: "Food" }), "Food", "no Korean: English");
eq(L(null), "");
eq(L(undefined), "");
eq(L(42), "42");
setLang("en");
eq(L({ en: "Food", ko: "식량" }), "Food");
eq(L({ ko: "식량" }), "식량", "no English: Korean");
assert.ok(isBilingual({ en: "a", ko: "b" }) && isBilingual({ en: "a" }));
assert.ok(!isBilingual({ en: "a", ko: "b", fr: "c" }) && !isBilingual({ en: 1 }) && !isBilingual(["a"]) && !isBilingual({}) && !isBilingual("a"));

const file = localize({
  yields: [{ key: "food", label: { en: "Food", ko: "식량" }, unit: "krw" }],
  notes: [{ en: "one", ko: "하나" }, "plain"],
  values: [1, 2, null, 4],
  name: "서울",
  nested: { rule: { text: { en: "Rule", ko: "기준" } } },
});
eq(file.yields[0].label, "Food");
eq(file.notes[0], "one");
eq(file.notes[1], "plain");
eq(file.nested.rule.text, "Rule");
assert.deepEqual(file.values, [1, 2, null, 4], "numbers are left alone");
setLang("ko");
eq(file.yields[0].label, "식량", "the same object follows the language");
eq(file.notes[0], "하나");
eq(file.nested.rule.text, "기준");
eq(JSON.parse(JSON.stringify(file)).yields[0].label, "식량", "a copy holds the current language's string");

setLang("en");

// --- which language ------------------------------------------------------------------------------------------------
eq(detectLang({ languages: ["ko-KR", "en-US"] }), "ko");
eq(detectLang({ languages: ["en-US", "ko"] }), "ko", "Korean anywhere in the list");
eq(detectLang({ languages: ["en-US", "ja"] }), "en");
eq(detectLang({ languages: [] }), "en");
eq(detectLang({}), "en");
eq(detectLang({ stored: "en", languages: ["ko-KR"] }), "en", "the saved choice beats the browser");
eq(detectLang({ search: "?lang=en", stored: "ko", languages: ["ko-KR"] }), "en", "?lang= beats both");
eq(detectLang({ search: "?lang=ko", languages: ["en-US"] }), "ko");
eq(detectLang({ search: "?lang=fr", stored: "ko", languages: ["en-US"] }), "ko", "an unknown ?lang= is ignored");
eq(detectLang({ search: "?x=1&lang=ko", languages: ["en"] }), "ko");
eq(withLang("https://example.org/map/?x=1#city=11000"), "https://example.org/map/?x=1&lang=en#city=11000");
setLang("ko");
eq(withLang("https://example.org/?lang=en#lens=density"), "https://example.org/?lang=ko#lens=density", "a share link names the sender's language");

// --- dates ---------------------------------------------------------------------------------------------------------
eq(yearMonth(2025, 12), "2025년 12월");
eq(yearMonth(2025), "2025년");
setLang("en");
eq(yearMonth(2025, 12), "Dec 2025");
eq(yearMonth(2025, 1), "Jan 2025");
eq(yearMonth(2025), "2025");

// --- numbers -------------------------------------------------------------------------------------------------------
eq(compact(51117378), "51.1M");
eq(popShort(9299548), "9.3M");
eq(count3(1234567), "1.23M");
setLang("ko");
eq(compact(51117378), "5,112만");
eq(compact(19231200), "1,923만");
eq(popShort(9299548), "930만");
eq(compact(9999), "9,999", "under 만: digits");
eq(compact(10000), "1만");
eq(compact(12345), "1.2만");
eq(compact(99499), "9.9만");
eq(compact(123456), "12만");
eq(compact(99995000), "1억", "9,999.5만 rounds into 억, never 10,000만");
eq(compact(99994999), "9,999만");
eq(compact(123456789), "1.2억");
eq(compact(999950000000), "1조", "and 억 rounds into 조");
eq(compact(1234e12), "1,234조");
eq(compact(-250000), "-25만");
eq(compact(0), "0");
eq(compact(null), "–");
eq(count3(1234567), "123만");
eq(count3(8500), "8,500");
eq(money(2404e12, "krw"), "₩2,404조");
eq(pct(0.1234), "12.3%");
eq(int(5112345), "5,112,345");
setLang("en");
eq(money(2404e12, "krw"), "₩2,404tn", "an English reader gets trillions, not 조");

// What a person types, in either language.
eq(parseAmount("1,234"), 1234);
eq(parseAmount("1.5M"), 1.5e6);
eq(parseAmount("320k"), 320000);
eq(parseAmount("5,112만"), 51120000);
eq(parseAmount("5,112만 명"), 51120000);
eq(parseAmount("3억"), 3e8);
eq(parseAmount("2조 4,000억"), 2.4e12);
eq(parseAmount("₩8,300억"), 8300e8);
eq(parseAmount("-150만"), -1.5e6);
eq(parseAmount("1억 2,500만"), 125000000);
assert.ok(Number.isNaN(parseAmount("abc")) && Number.isNaN(parseAmount("")) && Number.isNaN(parseAmount("1.2.3")) && Number.isNaN(parseAmount("만")));

off();
console.log(`i18n: ${keys} keys in both languages; data text, language choice and Korean numbers all check out`);
