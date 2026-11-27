// City View "Citizens" rows: the city's people as rows of small figures (citizens.json: occupation survey, registered
// residents, census).
//
//   citizensHtml(m, data) → HTML      the rows (placeholders for the figure canvases)
//   mountCitizens(host, m, data)       paints the figures and wires the hover / focus read-out
//
// Each row: N figures (workforce 20, ages 10, commute 10 from the file; education and religion 10, rounded here with
// the same largest-remainder method), a caption ("each figure ≈ 72K workers"), a read-out line that a hovered or
// focused figure fills ("1 in 3 workers in 서울 is a manager or professional (KR: 1 in 4)"), and a thin national bar
// for comparison. A row the tables do not cover is said so, never drawn as zeros.
import { placeName } from "../../place.js";
import { esc, int, pct } from "../../format.js";
import { compact } from "./fmt.js";
import { CATEGORY_COLOR, figureCanvas, loadPainter } from "./figures.js";
import { t, hasKey } from "../../i18n.js";
import { NATION } from "../../locale.js";

// Each row's title, sub-line and noun are in i18n/city.js (cz_row_<id>, cz_sub_<id>, cz_noun_<id>); so are the
// sentence for a category (cz_p_<row>_<key>) and its short legend label (cz_s_<row>_<key>).
const ROWS = [
  { id: "workforce", n: null },
  { id: "age", n: null },
  { id: "commute", n: null },
  { id: "education", n: 10 },
  { id: "religion", n: 10 },
];
const rowTitle = (id) => t(`city.cz_row_${id}`);
const rowNoun = (id) => t(`city.cz_noun_${id}`);
const short = (row, k) => (hasKey(`city.cz_s_${row}_${k}`) ? t(`city.cz_s_${row}_${k}`) : k);

/** Largest-remainder rounding of counts into n figures (the pipeline's method, for rows without figures). */
export function largestRemainder(counts, keys, n) {
  const tot = keys.reduce((a, k) => a + (counts[k] || 0), 0);
  if (!(tot > 0)) return null;
  const raw = keys.map((k) => ((counts[k] || 0) / tot) * n);
  const out = raw.map(Math.floor);
  let left = n - out.reduce((a, v) => a + v, 0);
  const order = raw.map((v, j) => [v - Math.floor(v), j]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; k < left; k++) out[order[k][1]]++;
  return Object.fromEntries(keys.map((k, j) => [k, out[j]]));
}

/** "1 in 7", "3 in 10", "fewer than 1 in 1,000": {text, plural} (plural picks the English verb form). */
export function oneIn(share) {
  if (share == null || !Number.isFinite(share)) return null;
  if (share <= 0) return { text: t("city.cz_frac_none"), plural: true };
  if (share < 0.001) return { text: t("city.cz_frac_tiny"), plural: false };
  if (share >= 0.3) {
    const k = Math.round(share * 10);
    return k >= 10 ? { text: t("city.cz_frac_all"), plural: true } : { text: t("city.cz_frac_tenths", { k }), plural: k !== 1 };
  }
  return { text: t("city.cz_frac_one_in", { n: int(Math.round(1 / share)) }), plural: false };
}

function sentence(rowId, key, share, natShare, cityName) {
  const a = oneIn(share);
  if (!a) return "";
  const id = `city.cz_p_${rowId}_${key}`;
  const phrase = t(hasKey(id) ? id : "city.cz_p_default", { n: a.plural ? 2 : 1 });
  const nat = oneIn(natShare);
  const frac = a.text.charAt(0).toUpperCase() + a.text.slice(1);
  const params = { frac, noun: rowNoun(rowId), city: cityName, phrase, nfrac: nat?.text };
  return t(nat ? "city.cz_sentence_nat" : "city.cz_sentence", params);
}

function rowModel(rowDef, row, nat, groups, figuresN) {
  const keys = (groups[rowDef.id] || []).map((g) => g.key);
  const n = figuresN[rowDef.id] ?? rowDef.n ?? 10;
  const figs = row.figures || largestRemainder(row.counts || {}, keys, n);
  const natFigs = nat?.figures || (nat ? largestRemainder(nat.counts || {}, keys, n) : null);
  return { keys, n, figs, natFigs };
}

// Specialists by row/key from the file (ratios from unrounded shares).
function specMap(city) {
  const m = new Map();
  for (const s of city?.specialists || []) m.set(`${s.row}|${s.key}`, s);
  return m;
}

// The standout card names the category furthest above its national share, among categories that hold at least a
// tenth of their row here. Without the floor 울산 headlined "Bicycle, scooter, taxi & other" (7% of commuters).
const STANDOUT_MIN_SHARE = 0.1;

/** The Citizens rows. data = citizens.json (or null / undefined while loading). */
export function citizensHtml(m, data) {
  const c = m.city;
  if (data === undefined) return `<p class="muted cv-note">${t("city.cz_loading")}</p>`;
  if (!data || !data.cities) return `<p class="muted cv-note">${t("city.cz_unavailable")}</p>`;
  const row0 = data.cities[c.id];
  if (!row0) {
    return `<p class="muted cv-note">${t("city.cz_no_row", { city: esc(placeName(c)) })}</p>`;
  }
  const nat = data.national || {};
  const groups = data.groups || {};
  const specs = specMap(row0);
  const label = Object.fromEntries(Object.entries(groups).map(([r, gs]) => [r, Object.fromEntries(gs.map((g) => [g.key, g.label]))]));

  // Headline: elders, degrees, religion, and the "great person" call-out (the strongest specialist).
  const old = row0.age?.shares?.elder, natOld = nat.age?.shares?.elder;
  const ba = row0.education?.bachelors_plus, usBa = nat.education?.bachelors_plus;
  const rel = row0.religion?.religious, natRel = nat.religion?.religious;
  const chip = (v, us, fmt, lbl, tip) => (v == null ? "" : `<div class="cv-cz-chip" title="${esc(tip)}"><b>${fmt(v)}</b><span>${esc(lbl)}</span>${us != null ? `<small>${t("city.nation_value", { nation: NATION.abbr, value: fmt(us) })}</small>` : ""}</div>`);
  const top = (row0.specialists || []).find((s) => s.ratio >= (data.rule?.specialist_high ?? 1.5) && s.share >= STANDOUT_MIN_SHARE);
  const topRow = ROWS.find((r) => r.id === top?.row);
  const great = top && topRow ? `<div class="cv-great" style="--fc:${esc(CATEGORY_COLOR[top.row]?.[top.key] || "#c9a45c")}">
      <span class="cv-great-fig" data-great="${esc(top.row)}|${esc(top.key)}" aria-hidden="true"></span>
      <div><small>${t("city.cz_standout")}</small><b>${esc(label[top.row]?.[top.key] || top.key)}</b>
      <span>${t("city.cz_standout_line", { share: pct(top.share, 1), noun: rowNoun(topRow.id), national: pct(top.national, 1), ratio: top.ratio.toFixed(1) })}</span></div></div>` : "";

  const rows = ROWS.map((rd) => {
    const row = row0[rd.id];
    const head = `<div class="cv-cz-h"><b>${rowTitle(rd.id)}</b><span>${t(`city.cz_sub_${rd.id}`)}</span></div>`;
    if (!row) {
      return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}
        <p class="muted cv-note">${t("city.cz_missing_row", { table: esc(data.rows?.[rd.id] || t("city.cz_this_table")), city: esc(placeName(c)) })}</p></div>`;
    }
    const { keys, n, figs, natFigs } = rowModel(rd, row, nat[rd.id], groups, data.figures || {});
    if (!figs) return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}<p class="muted cv-note">${t("city.cz_no_counts")}</p></div>`;
    const per = row.total / n;
    const cells = [];
    for (const k of keys) {
      for (let j = 0; j < (figs[k] || 0); j++) {
        const sp = specs.get(`${rd.id}|${k}`);
        const mark = sp ? (sp.ratio >= 1 ? "up" : "down") : "";
        // One tab stop per category (its first figure), not one per figure.
        cells.push(`<span class="cv-fig${mark ? ` ${mark}` : ""}" tabindex="${j ? -1 : 0}" role="img" data-k="${esc(k)}" aria-label="${esc(label[rd.id]?.[k] || k)}"></span>`);
      }
    }
    // Legend: every category, with its share, the national share and a chevron for specialists. Categories that
    // round to no figure are still listed (greyed), so nothing silently disappears.
    const legend = keys.map((k) => {
      const sh = row.shares?.[k], us = nat[rd.id]?.shares?.[k];
      const sp = specs.get(`${rd.id}|${k}`);
      const chev = sp ? `<em class="${sp.ratio >= 1 ? "up" : "down"}" title="${t("city.cz_ratio_title", { x: sp.ratio.toFixed(1) })}">${sp.ratio >= 1 ? "▲" : "▼"}</em>` : "";
      const tip = t(us != null ? "city.cz_leg_nat" : "city.cz_leg", { label: label[rd.id]?.[k] || k, share: sh != null ? pct(sh, 1) : "–", nation: NATION.abbr, nshare: us != null ? pct(us, 1) : "" });
      return `<span class="cv-cz-k${figs[k] ? "" : " zero"}" data-k="${esc(k)}" title="${esc(figs[k] ? tip : `${tip}. ${t("city.cz_rounds_none")}`)}"><i style="background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}"></i>${esc(short(rd.id, k))} <small>${sh != null ? pct(sh, 0) : "–"}</small>${chev}</span>`;
    }).join("");
    // National comparison bar (shares), aligned with the figures' order.
    const usBar = nat[rd.id]?.shares ? `<div class="cv-cz-us" title="${t("city.cz_nat_mix")}"><span>${NATION.abbr}</span><div>${keys.map((k) => {
      const s = nat[rd.id].shares[k] || 0;
      return s > 0 ? `<i style="flex:${s};background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}" title="${esc(t("city.cz_nat_seg", { label: short(rd.id, k), share: pct(s, 1) }))}"></i>` : "";
    }).join("")}</div></div>` : "";
    const cap = t(rd.n && !row.figures ? "city.cz_caption_rounded" : "city.cz_caption", { per: compact(per), noun: rowNoun(rd.id), total: compact(row.total) });
    const extra = "";
    return `<div class="cv-cz-row" data-row="${rd.id}" style="--n:${n}">${head}
      <div class="cv-figs" role="group" aria-label="${esc(t("city.cz_figs_label", { title: rowTitle(rd.id), list: keys.filter((k) => figs[k]).map((k) => t("city.cz_figs_item", { k: figs[k], n, label: short(rd.id, k) })).join(", ") }))}">${cells.join("")}</div>
      ${usBar}
      <div class="cv-cz-out" aria-live="polite" data-default="${esc(cap + extra)}">${esc(cap + extra)}</div>
      <div class="cv-cz-legend">${legend}</div>
    </div>`;
  }).join("");

  const unreliable = row0.reliable === false
    ? `<p class="cv-warn">${t("city.cz_unreliable", { n: int(data.rule?.reliable_from ?? 50000) })}</p>` : "";
  return `
    <div class="cv-cz-top">
      ${chip(old, natOld, (v) => pct(v, 0), t("city.cz_chip_old"), data.rows?.age || t("city.cz_chip_old_tip"))}
      ${chip(ba, usBa, (v) => pct(v, 0), t("city.cz_chip_ba"), data.rows?.education || t("city.cz_chip_ba_tip"))}
      ${chip(rel, natRel, (v) => pct(v, 0), t("city.cz_chip_rel"), data.rows?.religion || t("city.cz_chip_rel_tip"))}
    </div>
    ${great}
    ${unreliable}
    <div class="cv-cz${row0.reliable === false ? " unreliable" : ""}">${rows}</div>
    <p class="cv-note">${t("city.cz_note", { rows: esc(Object.values(data.rows || {}).join(". ")) })}</p>`;
}

/** Paint the figure canvases and wire the read-outs. */
export function mountCitizens(host, m, data) {
  if (!host || !data?.cities?.[m.city.id]) return;
  const row0 = data.cities[m.city.id];
  const nat = data.national || {};
  const dpr = Math.min(3, Math.max(1, Math.round((devicePixelRatio || 1) * 2) / 2));
  const paintAll = () => {
    host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
      const rid = rowEl.dataset.row;
      rowEl.querySelectorAll(".cv-fig").forEach((el) => {
        const src = figureCanvas(rid, el.dataset.k, 36, dpr);
        const cv = document.createElement("canvas");
        cv.width = src.width;
        cv.height = src.height;
        cv.getContext("2d").drawImage(src, 0, 0);
        el.replaceChildren(cv);
      });
    });
    const g = host.querySelector("[data-great]");
    if (g) {
      const [rid, k] = g.dataset.great.split("|");
      const src = figureCanvas(rid, k, 36, dpr);
      const cv = document.createElement("canvas");
      cv.width = src.width;
      cv.height = src.height;
      cv.getContext("2d").drawImage(src, 0, 0);
      g.replaceChildren(cv);
    }
  };
  paintAll();
  // Once the citizen painter (render/art/people.js) loads, repaint the figures.
  loadPainter().then(() => { if (host.isConnected) paintAll(); });

  host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
    const rid = rowEl.dataset.row;
    const row = row0[rid];
    const out = rowEl.querySelector(".cv-cz-out");
    if (!row || !out) return;
    const show = (k) => {
      rowEl.querySelectorAll("[data-k]").forEach((el) => el.classList.toggle("lit", el.dataset.k === k));
      rowEl.classList.toggle("focus", !!k);
      if (!k) {
        out.textContent = out.dataset.default;
        out.classList.remove("on");
        return;
      }
      const sh = row.shares?.[k], us = nat[rid]?.shares?.[k];
      const facts = [
        t("city.cz_here", { share: sh != null ? pct(sh, 1) : "–" }),
        us != null ? t("city.cz_in_nation", { share: pct(us, 1) }) : "",
        row.counts?.[k] != null ? t("city.cz_about_people", { n: compact(row.counts[k]) }) : "",
      ].filter(Boolean).join(", ");
      out.innerHTML = `${esc(sentence(rid, k, sh, us, placeName(m.city)))}<small>${facts}</small>`;
      out.classList.add("on");
    };
    let pinned = null;
    rowEl.addEventListener("pointerover", (e) => {
      const el = e.target.closest("[data-k]");
      if (el && rowEl.contains(el)) show(el.dataset.k);
    });
    rowEl.addEventListener("pointerleave", () => show(pinned));
    rowEl.addEventListener("focusin", (e) => {
      const el = e.target.closest("[data-k]");
      if (el) show(el.dataset.k);
    });
    rowEl.addEventListener("focusout", () => show(pinned));
    // A tap pins the category (phones have no hover); another tap on it lets go.
    rowEl.addEventListener("click", (e) => {
      const el = e.target.closest("[data-k]");
      if (!el) return;
      pinned = pinned === el.dataset.k ? null : el.dataset.k;
      show(pinned);
    });
  });
}
