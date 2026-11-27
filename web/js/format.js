// Number formatting. Counts read in K / M / B in English and in 만 / 억 / 조 in Korean; money reads in the data's own
// currency. Won reads in 만 / 억 / 조 in Korean. In English it reads in millions, billions and trillions, the units an
// English reader has for a GDP: ₩2,412tn where space is short, ₩2,412 trillion in full (never ₩2.4Q, and never 조).
import { getLang } from "./i18n.js";

const group = (n) => Math.round(n).toLocaleString("en-US");
const trim0 = (s) => s.replace(/\.0$/, "");

const COUNT_STEPS = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]];
const WESTERN_UNITS = { K: 1e3, M: 1e6, MN: 1e6, MILLION: 1e6, B: 1e9, BN: 1e9, BILLION: 1e9, T: 1e12, TN: 1e12, TRN: 1e12, TRILLION: 1e12 };

// A value that rounds up to 1000 of its unit prints as 1 of the next one ("1.0M", never "1000K").
function rollover(n, fmt) {
  const s = fmt(n);
  const m = /^-?1000(?:\.0+)?([KMB])$/.exec(s);
  if (!m) return s;
  const i = COUNT_STEPS.findIndex(([, u]) => u === m[1]);
  return fmt(Math.sign(n) * COUNT_STEPS[i - 1][0]);
}

function compactRaw(n) {
  const a = Math.abs(n);
  if (a >= 1e12) return (n / 1e12).toFixed(a >= 1e13 ? 1 : 2) + "T";
  if (a >= 1e9) return (n / 1e9).toFixed(a >= 1e11 ? 0 : 1) + "B";
  if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e8 ? 0 : 1) + "M";
  if (a >= 1e3) return (n / 1e3).toFixed(a >= 1e5 ? 0 : 1).replace(/\.0$/, "") + "K";
  return String(Math.round(n));
}

const korean = () => getLang() === "ko";

/** A count to about three figures: 1.7M or 172만, 51M or 5,112만. */
export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  if (korean()) return (n < 0 ? "-" : "") + myriads(Math.abs(n));
  return rollover(n, compactRaw);
}

function popRaw(n) {
  if (n >= 1e7) return Math.round(n / 1e6) + "M";
  if (n >= 1e6) return (n / 1e6).toFixed(1) + "M";
  return Math.round(n / 1e3) + "K";
}
export const popShort = (n) => (korean() ? myriads(n) : rollover(n, popRaw));

/**
 * Reads a number as a person types it in either language: "1,234", "1.5M", "320K", "5,112만", "3억", "2조 4,000억".
 * Returns NaN for anything else.
 */
export function parseAmount(text) {
  const s = String(text ?? "").replace(/[,\s₩$%]|명|개|원/g, "");
  if (!s) return NaN;
  const western = /^([+-]?\d*\.?\d+)(K|MN|M|BN|B|TN|TRN|T|million|billion|trillion)?$/i.exec(s);
  if (western) return Number(western[1]) * (WESTERN_UNITS[(western[2] || "").toUpperCase()] ?? 1);
  const m = /^([+-])?(?:(\d*\.?\d+)조)?(?:(\d*\.?\d+)억)?(?:(\d*\.?\d+)만)?(\d*\.?\d+)?$/.exec(s);
  if (!m) return NaN;
  const total = Number(m[2] || 0) * 1e12 + Number(m[3] || 0) * 1e8 + Number(m[4] || 0) * 1e4 + Number(m[5] || 0);
  return m[1] === "-" ? -total : total;
}

/** A count to three significant figures, for leaderboards: 1.12M beside 1.11M, never 1.1M twice. */
export function count3(n) {
  if (!Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  if (korean()) return a >= 1e4 ? compact(n) : group(n); // 만 and 억 already carry three or four figures
  const sig = (d, unit) => (n / d).toFixed(a / d >= 100 ? 0 : a / d >= 10 ? 1 : 2) + unit;
  if (a >= 1e12) return sig(1e12, "T");
  if (a >= 1e9) return sig(1e9, "B");
  if (a >= 1e6) return sig(1e6, "M");
  if (a >= 1e4) return sig(1e3, "K");
  return group(n);
}

export const int = (n) => (n == null ? "–" : group(n));
export const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");

// --- money ----------------------------------------------------------------------------------------------------

// An amount in the unit a Korean reader would say aloud: 2,404조, 12.3조, 8,300억, 4,215만. Each step rounds first
// and then picks its unit, so 9,999.6억 reads 1조 and not 10,000억. Won uses it in both languages; counts in Korean.
function myriads(a) {
  if (a < 1e4) return group(a);
  const man = a / 1e4;
  if (Math.round(man) < 1e4) return man < 10 ? trim0(man.toFixed(1)) + "만" : group(man) + "만";
  const eok = a / 1e8;
  if (Math.round(eok) < 1e4) return eok < 10 ? trim0(eok.toFixed(1)) + "억" : group(eok) + "억";
  const jo = a / 1e12;
  return jo < 99.95 ? trim0(jo.toFixed(1)) + "조" : group(jo) + "조";
}

// Won to two units, for exact figures in tooltips and stat rows: 2,404조 1,234억, 3억 2,500만, 4,215만.
function wonLong(a) {
  const split = (big, small, bigName, smallName) => {
    let hi = Math.floor(a / big), lo = Math.round((a - hi * big) / small);
    if (lo >= big / small) { hi += 1; lo = 0; }
    return group(hi) + bigName + (lo ? ` ${group(lo)}${smallName}` : "");
  };
  if (a >= 1e12 - 5e7) return split(1e12, 1e8, "조", "억");
  if (a >= 1e8 - 5e3) return split(1e8, 1e4, "억", "만");
  return myriads(a);
}

// Won for an English reader. Short: 650,000 / 42.2mn / 830bn / 2,412tn (three figures, then whole numbers). Long:
// 42.15 million / 2,404.12 trillion (two decimals). Each step rounds first and then picks its unit, so 999.6bn
// reads 1tn and not 1,000bn.
const WON_EN = [[1e6, "mn", " million"], [1e9, "bn", " billion"], [1e12, "tn", " trillion"]];
function wonEnglish(a, long) {
  const places = long ? 2 : 1;
  const edge = 1000 - 0.5 / 10 ** (long ? 2 : 0); // the value that rounds up to 1,000 of a unit
  if (a / 1e6 < 1 - 0.5 / 10 ** places) return group(a);
  for (const [size, short, name] of WON_EN) {
    const v = a / size;
    if (v >= edge && size < 1e12) continue;
    if (long) return v.toLocaleString("en-US", { maximumFractionDigits: 2 }) + name;
    return (v < 99.95 ? trim0(v.toFixed(1)) : group(v)) + short;
  }
  return group(a);
}

const CURRENCIES = {
  usd: { sign: "$", short: (a) => compact(a), long: (a) => group(a) },
  krw: { sign: "₩", short: (a) => (korean() ? myriads(a) : wonEnglish(a, false)), long: (a) => (korean() ? wonLong(a) : wonEnglish(a, true)) },
};

let active = CURRENCIES.krw;

/** True for a yield unit or a lens format that names a currency ("usd", "krw"). */
export const isMoney = (unit) => Object.hasOwn(CURRENCIES, unit ?? "");

/** The currency that money values without a unit of their own are shown in (median income, GDP per person...). */
export function setCurrency(unit) {
  if (isMoney(unit)) active = CURRENCIES[unit];
}

const currency = (unit) => (isMoney(unit) ? CURRENCIES[unit] : active);
const signed = (n, body) => (n < 0 ? "-" : "") + body;

export const currencySign = (unit) => currency(unit).sign;

/** Rounded money with its sign: $29.3T, ₩2,404조 (₩2,404tn in English). `unit` is a currency id; without one the active currency is used. */
export function money(n, unit) {
  if (n == null || Number.isNaN(n)) return "–";
  const c = currency(unit);
  return signed(n, c.sign + c.short(Math.abs(n)));
}

/** Money without the currency sign, for places where an icon already says it is money (banner yield rows). */
export function moneyBare(n, unit) {
  if (n == null || Number.isNaN(n)) return "–";
  return signed(n, currency(unit).short(Math.abs(n)));
}

/** Money at full precision: $84,780, ₩4,215만, ₩3억 2,500만 (₩42.15 million, ₩325 million in English). */
export function moneyFull(n, unit) {
  if (n == null || Number.isNaN(n)) return "–";
  const c = currency(unit);
  return signed(n, c.sign + c.long(Math.abs(n)));
}

export function yieldValue(y, v) {
  return isMoney(y.unit) ? money(v, y.unit) : compact(v);
}

/** A yield as it reads beside its own icon: money drops its sign. */
export function yieldBare(y, v) {
  return isMoney(y.unit) ? moneyBare(v, y.unit) : compact(v);
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
