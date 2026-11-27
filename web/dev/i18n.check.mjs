// Fails when interface text sits outside the dictionaries (web/js/i18n/*.js). Run: node web/dev/i18n.check.mjs
//   --list   print every finding instead of stopping at the summary
//
// What it reads: every string and template literal in web/js (dictionaries excluded), and web/index.html.
// What counts as interface text:
//   * in a literal that holds markup: the text between tags and the values of title, aria-label, placeholder and alt,
//     when they hold a word of two or more Latin letters or of two or more Hangul syllables;
//   * in a literal without markup: a capitalised word, two or more words separated by a space, or a Hangul word.
// What it cannot see: a single lower-case word in a literal without markup ("people"), a single Hangul syllable
// ("군"), text assembled from variables, text in a data file, text in CSS (content: "..."), and a literal on a line
// marked `i18n-ok` (each mark names its reason).
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const list = process.argv.includes("--list");

const walk = (dir) => readdirSync(dir).flatMap((n) => {
  const p = join(dir, n);
  return statSync(p).isDirectory() ? walk(p) : p.endsWith(".js") ? [p] : [];
});
const files = walk(join(web, "js")).filter((p) => !p.includes(`${join("js", "i18n")}`));

// --- literals -------------------------------------------------------------------------------------------------------

const REGEX_BEFORE = /(^|[=(,:;!&|?{}\[+\-*%<>~^]|\breturn|\btypeof|\bcase|\bin|\bof)\s*$/;

/** Every string and template literal in `src`: {line, text, before}. A template's `${}` holes become \u0001. */
function literals(src) {
  const out = [];
  let line = 1;
  const scan = (i, stopAtBrace) => {
    let depth = 0;
    while (i < src.length) {
      const c = src[i], d = src[i + 1];
      if (c === "\n") { line++; i++; continue; }
      if (c === "/" && d === "/") { while (i < src.length && src[i] !== "\n") i++; continue; }
      if (c === "/" && d === "*") {
        const end = src.indexOf("*/", i + 2);
        for (let k = i; k < end; k++) if (src[k] === "\n") line++;
        i = end + 2;
        continue;
      }
      if (c === "/" && REGEX_BEFORE.test(src.slice(Math.max(0, i - 12), i))) {
        let k = i + 1, cls = false;
        while (k < src.length && (cls || src[k] !== "/") && src[k] !== "\n") {
          if (src[k] === "\\") k++;
          else if (src[k] === "[") cls = true;
          else if (src[k] === "]") cls = false;
          k++;
        }
        i = k + 1;
        continue;
      }
      if (c === '"' || c === "'") {
        const at = line, before = src.slice(Math.max(0, i - 60), i);
        let k = i + 1, text = "";
        while (k < src.length && src[k] !== c) {
          if (src[k] === "\\") { text += src[k + 1] === "n" ? "\n" : src[k + 1]; k += 2; } else text += src[k++];
        }
        out.push({ line: at, text, before });
        i = k + 1;
        continue;
      }
      if (c === "`") {
        const at = line, before = src.slice(Math.max(0, i - 60), i);
        let k = i + 1, text = "";
        while (k < src.length && src[k] !== "`") {
          if (src[k] === "\\") { text += src[k + 1]; k += 2; continue; }
          if (src[k] === "$" && src[k + 1] === "{") {
            text += "\u0001";
            k = scan(k + 2, true);
            continue;
          }
          if (src[k] === "\n") line++;
          text += src[k++];
        }
        out.push({ line: at, text, before });
        i = k + 1;
        continue;
      }
      if (stopAtBrace) {
        if (c === "{") depth++;
        else if (c === "}") {
          if (depth === 0) return i + 1;
          depth--;
        }
      }
      i++;
    }
    return i;
  };
  scan(0, false);
  return out;
}

// --- what a reader would see ----------------------------------------------------------------------------------------

// Two syllables in a row: a word. A lone syllable is a unit of counting (만, 억, 조) and bare consonants are the
// search table for 초성 queries; both read the same in either language.
const HANGUL = /[\uac00-\ud7a3]{2}/;
const WORD = /[A-Za-z]{2,}/;
// Symbols that read the same in both languages: units, key names on a keyboard, and the product's own name.
const NEUTRAL = new Set(["km", "MW", "GW", "GWh", "TWh", "kWh", "ha", "Esc", "Shift", "Ctrl", "WASD", "koreaciv", "usaciv", "px", "KRW", "USD", "GDP", "GRDP", "OK"]);
const SHOWN_ATTR = /(?<![\w-])(?:title|aria-label|aria-description|placeholder|alt)\s*=\s*(?:"([^"]*)"|'([^']*)')/g;

// Code that takes a string no reader sees: selectors, class names, event names, module paths, messages for a developer.
const CODE_BEFORE = new RegExp(
  "(?:querySelector(?:All)?|closest|matches|getElementById|getElementsByClassName|addEventListener|removeEventListener|" +
  "classList\\.\\w+|getContext|createElement(?:NS)?|setAttribute|getAttribute|hasAttribute|removeAttribute|toggleAttribute|" +
  "console\\.\\w+|Error|matchMedia|localStorage\\.\\w+|getItem|setItem|register\\w*|import|startsWith|endsWith|includes|" +
  "split|join|replace(?:All)?|test|createEvent|dispatchEvent|CustomEvent|URLSearchParams|toLocaleString|normalize|" +
  "getPropertyValue|setProperty|insertAdjacentHTML|on|off|emit|has|get|set|hasData|loadData|icon|glyph)\\s*\\(\\s*$" +
  "|(?<![\\w$])(?:className|font|fillStyle|strokeStyle|textAlign|textBaseline|lineCap|lineJoin|globalCompositeOperation|cssText|" +
  "type|kind|id|key|mode|shadowColor|filter|letterSpacing|cursor|display|position)\\s*[:=!]+=*\\s*\\(?\\s*$" +
  "|\\b(?:from|import|case|typeof\\s+[\\w.]+\\s*[!=]==?)\\s*$" +
  "|[!=]==?\\s*$",
);
// One word that is an identifier: lower-case or camelCase ("density", "aria-label", "ArrowLeft"), a constant ("INPUT"),
// or the name of a key on the keyboard. A capitalised word on its own ("Energy") is a label.
const KEY_NAMES = /^(?:Enter|Escape|Tab|Home|End|Alt|Shift|Control|Meta|Backspace|Delete|Space|Infinity|Object|Array|String|Number|Boolean|Map|Set|Promise|Symbol)$/;
// A list of class names: every word lower-case, at least one with a hyphen ("adv-sec adv-mapsec").
const CLASS_LIST = /^(?=.*-)[a-z][a-z0-9]*(?:-[a-z0-9]+)*(?:\s+[a-z][a-z0-9]*(?:-[a-z0-9]+)*)*$/;
const CODE_TEXT = [
  /^\s*$/, /^[a-z0-9$_][\w$-]*$/, /^[A-Z0-9_$-]+$/, /^[A-Z][a-z0-9]+[A-Z]\w*$/, KEY_NAMES, /\d(?:px|em|rem|ms|deg|%)\b/, /^(?:rgba?|hsla?|url|translate\w*|scale\w*|rotate\w*|calc|var)\(/, /:\w+\(|\[[\w-]+(?:[~|^$*]?=[^\]]*)?\]/, /^#[0-9a-f]{3,8}$/i,
  /^[.#\[][\w-]/, /^\.{0,2}\//, /^[MmLlHhVvCcSsQqTtAaZz][\d\s.,\-MmLlHhVvCcSsQqTtAaZzeE]+$/, /^[\w-]+(?:\s+[\w-]+)*\s*\{/,
  /^(?:bold|italic|normal|[1-9]00)\s/, /^[a-z-]+:\s*[^ ]+;?$/, /(?:^|, )(?:serif|sans-serif|system-ui)$/,
];

function shown(text) {
  const parts = [];
  // Markup, the tail of a tag, or a bare run of attributes (role="img" aria-label="...").
  const attrs = /^\s*(?:[a-z-]+="[^"]*"\s*)+$/.test(text);
  if (attrs || /<[a-zA-Z!/]/.test(text) || /^[^<]*>/.test(text) && /[a-z-]+=["']/.test(text)) {
    for (const m of text.matchAll(SHOWN_ATTR)) parts.push(m[1] ?? m[2]);
    let body = text.replace(/<style[\s\S]*?<\/style>/g, " ");
    const firstClose = body.indexOf(">"), firstOpen = body.indexOf("<");
    if (firstClose >= 0 && (firstOpen < 0 || firstClose < firstOpen)) body = body.slice(firstClose + 1);
    body = body.replace(/<[^>]*>/g, " ").replace(/<[^>]*$/, " ");
    if (!attrs) parts.push(body);
    return { html: true, parts };
  }
  return { html: false, parts: [text] };
}

const clean = (s) => s.replace(/\u0001/g, " ").replace(/&[a-z]+;|&#\d+;/g, " ");

function isInterfaceText(lit) {
  const { html, parts } = shown(lit.text);
  for (const raw of parts) {
    const s = clean(raw);
    if (HANGUL.test(s)) return true;
    const words = (s.match(/[A-Za-z][A-Za-z'’-]*/g) || []).filter((w) => w.length >= 2 && !NEUTRAL.has(w));
    if (!words.length) continue;
    if (html) return true;
    if (CODE_BEFORE.test(lit.before) || CODE_TEXT.some((re) => re.test(s))) continue;
    if (CLASS_LIST.test(s.trim())) continue;
    if (/^[A-Z][a-z]+(?:-[a-z]+)*\W*$/.test(s.trim()) || /^[A-Z][a-z]+\s/.test(s.trim()) || /[A-Za-z]{2,}[^A-Za-z\s]*\s+(?:[^A-Za-z\s]+\s+)?[A-Za-z(]/.test(s)) return true;
  }
  return false;
}

// --- run ------------------------------------------------------------------------------------------------------------

const findings = [];
for (const f of files) {
  const src = readFileSync(f, "utf8");
  const lines = src.split("\n");
  for (const lit of literals(src)) {
    if (/i18n-ok/.test(lines[lit.line - 1]) || /i18n-ok/.test(lines[lit.line - 2] ?? "")) continue;
    if (isInterfaceText(lit)) findings.push(`${relative(web, f)}:${lit.line}: ${lit.text.replace(/\s+/g, " ").replace(/\u0001/g, "${}").slice(0, 110)}`);
  }
}

// index.html: text and shown attributes in <body> come from the dictionary (data-i18n, data-i18n-<attr>); a literal
// there would stay in one language. The <head> is written in both languages on purpose (a crawler runs no script).
const page = readFileSync(join(web, "index.html"), "utf8");
const body = page.slice(page.indexOf("<body")).replace(/<(script|noscript)[\s\S]*?<\/\1>/g, " ");
const hasWords = (x) => WORD.test(clean(x)) || HANGUL.test(x);
for (const m of body.matchAll(SHOWN_ATTR)) if (hasWords(m[1] ?? m[2])) findings.push(`index.html: ${m[0].slice(0, 110)}`);
for (const text of body.replace(/<[^>]*>/g, "\n").split("\n")) if (hasWords(text)) findings.push(`index.html: ${text.trim().slice(0, 110)}`);

if (findings.length) {
  if (list) console.error(findings.join("\n"));
  else console.error(findings.slice(0, 40).join("\n") + (findings.length > 40 ? `\n… ${findings.length - 40} more (--list shows all)` : ""));
  console.error(`i18n: ${findings.length} literal(s) with interface text outside web/js/i18n/`);
  process.exit(1);
}
console.log(`i18n: ${files.length} modules and index.html hold no interface text outside the dictionaries`);
