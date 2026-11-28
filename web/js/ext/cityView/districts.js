// City View "Districts": the city's real industry specialisation (districts.json: the economic census, KSIC codes)
// as strategy-game districts.
//
//   cityDistricts(ddata, id) → [district]        the city's districts, strongest first, each with what the dock and
//                                                the map plaques need ({id, name, short, color, icon, lq, emp, …})
//   badgeOf(ddata, id) → {label, text, color, icon, district} | null | undefined   the city-type badge
//   districtsHtml(m, ddata) → HTML               the section body
//   badgeHtml(m, ddata) → HTML                   the header badge
import { placeName } from "../../place.js";
import { esc, int, pct } from "../../format.js";
import { compact } from "./fmt.js";
import { icon } from "../../ui/icon.js";
import { hasIcon } from "../../icons.js";
import { t, hasKey } from "../../i18n.js";
import { categoryButton } from "../../ui/listingLinks.js";
import { badgeListing } from "../../app/listings.js";

// Icons the district catalog names (d-*) are not drawn yet; until they are, a near icon from the set stands in,
// and canvas plaques without any icon get the letter in `mark`.
const FALLBACK = {
  campus: ["y-science", "🎓"], commercial_hub: ["i-finance", "💰"], industrial_zone: ["i-manufacturing", "🏭"],
  harbor: ["i-transportation", "⚓"], theater_square: ["i-arts", "🎭"], entertainment_complex: ["i-accommodation", "🎡"],
  aerodrome: ["i-transportation", "✈️"], government_plaza: ["i-public_admin", "🏛"],
  aqueduct: ["i-utilities", "⚡"], granary: ["y-food", "🌾"],
};
// The short name on a map plaque (i18n/city.js dc_short_<id>); null for a district the dictionary does not know.
const shortName = (id) => (hasKey(`city.dc_short_${id}`) ? t(`city.dc_short_${id}`) : null);

const catCache = new WeakMap();
function catalog(ddata) {
  let m = catCache.get(ddata);
  if (!m) catCache.set(ddata, (m = new Map((ddata?.catalog || []).map((c) => [c.id, c]))));
  return m;
}

export function iconFor(id, cat) {
  if (cat?.icon && hasIcon(cat.icon)) return cat.icon;
  const f = FALLBACK[id]?.[0];
  return f && hasIcon(f) ? f : null;
}

/** The city's districts: districts.json entries, strongest first. */
export function cityDistricts(ddata, id) {
  const cat = catalog(ddata);
  const row = ddata?.cities?.[id] || null;
  const out = [];
  for (const d of row?.districts || []) {
    const c = cat.get(d.id) || {};
    const spec = d.via === "specialty" && d.sub;
    out.push({
      ...d, name: c.name || d.id, color: c.color || "#5a6a7a", icon: iconFor(d.id, c), emoji: FALLBACK[d.id]?.[1] || "◆",
      cat: c, subName: d.sub ? c.sub?.[d.sub] || ddata.industries?.[d.sub]?.title || d.sub : null,
      // The map plaque: a speciality-qualified district is labelled by that speciality (its own LQ is the reason).
      short: spec ? c.sub?.[d.sub] || shortName(d.id) : shortName(d.id) || c.name || d.id,
      mapLq: spec ? d.sub_lq : d.lq,
    });
  }
  return out;
}

/** The city-type badge; undefined while districts.json is loading, null when there is none. */
export function badgeOf(ddata, id) {
  if (!ddata) return ddata; // undefined (loading) or null (missing)
  const row = ddata.cities?.[id];
  if (!row) return null;
  if (!row.badge) return { label: t("city.dc_diversified"), text: t("city.dc_diversified_text"), color: "#6a7484", icon: null, district: null };
  const c = catalog(ddata).get(row.badge.district) || {};
  return { ...row.badge, color: c.color || "#6a7484", icon: iconFor(row.badge.district, c), emoji: FALLBACK[row.badge.district]?.[1] };
}

export function badgeHtml(m, ddata) {
  const b = badgeOf(ddata, m.city.id);
  if (!b) return "";
  // The badge is a button: it opens the list of cities that carry the same one (ui/listing.js).
  return categoryButton(badgeListing(ddata, m.city.id), b.label, `<span class="cv-type${b.district ? "" : " plain"}" style="--tc:${esc(b.color)}" title="${esc(t("city.dc_type_title", { text: b.text || b.label, vintage: ddata.vintage || "" }))}">
    <span class="cv-type-ic">${icon(b.icon, b.emoji || "◆", { size: 13 })}</span>${esc(b.label)}</span>`, "cv-type-btn");
}

const ge = (lb) => (lb ? "≥" : "");

function lqTag(lq, lb, tip) {
  if (lq == null) return "";
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip || t("city.dc_lq_title", { x: lq.toFixed(2) }))}">×${ge(lb)}${lq.toFixed(1)}</span>`;
}

function districtCard(d, row, ddata, cityId) {
  const c = d.cat || {};
  const lb = !!d.lower_bound;
  const farm = c.basis === "farm";
  const unit = t(farm ? "city.dc_unit_workers" : "city.dc_unit_jobs");
  const supTip = lb ? ` ${t("city.dc_lower_bound", { n: d.suppressed })}` : "";
  const facts = [];
  if (d.emp != null) {
    facts.push(`<div><span>${t(farm ? "city.dc_farm_workers" : "city.dc_jobs")}</span><b>${ge(lb)}${compact(d.emp)}</b><small>${d.share != null ? t(farm ? "city.dc_share_farm" : "city.dc_share_jobs", { share: pct(d.share, 1) }) : ""}</small></div>`);
  }
  if (d.strength != null) {
    facts.push(`<div title="${t(farm ? "city.dc_above_workers_title" : "city.dc_above_jobs_title")}"><span>${t("city.dc_above")}</span><b>${ge(lb)}${compact(Math.max(0, d.strength))}</b><small>${unit}</small></div>`);
  }
  let spec = "";
  if (d.sub && d.subName) {
    spec = `<p class="cv-dc-sub">${t(d.via === "specialty" ? "city.dc_qualifies" : "city.dc_strongest", { name: categoryButton(`specialty.${d.sub}.${cityId}`, d.subName, esc(d.subName)) })} ${lqTag(d.sub_lq, false)}${
      d.sub_emp != null ? ` <small>${t("city.dc_sub_jobs", { n: compact(d.sub_emp) })}</small>` : ""}${
      d.via === "specialty" && d.lq != null ? `<br><small>${t("city.dc_whole", { x: d.lq.toFixed(2) })}</small>` : ""}</p>`;
  }
  const caveat = c.caveat ? `<p class="cv-dc-cav">${esc(c.caveat)}</p>` : "";
  return `<div class="cv-dc" style="--dc:${esc(d.color)}" title="${esc(c.description || "")}${esc(supTip)}">
    <div class="cv-dc-h"><span class="cv-dc-hex">${icon(d.icon, d.emoji, { size: 18 })}</span>
      <div class="cv-dc-t">${categoryButton(`district.${d.id}.${cityId}`, d.name, `<b>${esc(d.name)}</b>`)}<small>${esc(c.description || "")}</small></div>
      ${d.lq != null ? lqTag(d.lq, lb, `${t(farm ? "city.dc_lq_workers" : "city.dc_lq_jobs", { x: d.lq.toFixed(2) })}${supTip}`) : ""}</div>
    ${facts.length ? `<div class="cv-dc-f">${facts.join("")}</div>` : ""}
    ${spec}${caveat}
  </div>`;
}

function topTable(row, ddata) {
  const top = row?.top || [];
  if (!top.length) return "";
  const max = Math.max(...top.map((x) => x.lq || 0), 1);
  return `<h4 class="cv-h4">${t("city.dc_top")} <span class="muted">${t("city.dc_top_note")}</span></h4>
  <div class="cv-top cv-top-3" role="table" aria-label="${t("city.dc_top")}">
    <div class="cv-top-r cv-top-hd" role="row"><span role="columnheader">${t("city.dc_th_industry")}</span><span role="columnheader">${t("city.dc_th_jobs")}</span><span role="columnheader">${t("city.dc_th_lq")}</span></div>
    ${top.map((x) => {
      const code = `KSIC ${x.ksic}`; // i18n-ok: a classification code
      const title = ddata.industries?.[x.ksic]?.title || code;
      return `<div class="cv-top-r" role="row" title="${esc(title)} (${esc(code)})">
        <span role="cell" class="cv-top-n">${esc(title)}<i style="width:${((Math.log(1 + (x.lq || 0)) / Math.log(1 + max)) * 100).toFixed(1)}%"></i></span>
        <span role="cell">${compact(x.emp)}</span>
        <span role="cell"><b>${x.lq != null ? x.lq.toFixed(1) : "–"}</b></span></div>`;
    }).join("")}
  </div>`;
}

/** The Districts section body. ddata: districts.json (undefined while loading, null when missing). */
export function districtsHtml(m, ddata) {
  if (ddata === undefined) return `<p class="muted cv-note">${t("city.dc_loading")}</p>`;
  if (!ddata) return `<p class="muted cv-note">${t("city.dc_unavailable")}</p>`;
  const id = m.city.id;
  const row = ddata.cities?.[id] || null;
  const list = cityDistricts(ddata, id);
  const b = badgeOf(ddata, id);
  let lead;
  if (!row) {
    lead = `<p class="cv-lead">${t("city.dc_no_row", { city: esc(placeName(m.city)) })}</p>`;
  } else {
    lead = `<p class="cv-lead">${b?.district ? `<b class="cv-type-l" style="--tc:${esc(b.color)}">${esc(b.label)}</b>: ${esc(b.text || "")}. ` : ""}${
      row.farm != null ? t("city.dc_lead_farm", { n: int(row.emp), farm: int(row.farm) }) : t("city.dc_lead", { n: int(row.emp) })}</p>`;
  }
  const cards = list.length
    ? `<div class="cv-dcs">${list.map((d) => districtCard(d, row, ddata, id)).join("")}</div>`
    : row ? `<p class="muted cv-note">${t("city.dc_none")}</p>` : "";
  return `${lead}
    ${cards}
    ${topTable(row, ddata)}
    <div class="cv-schematic">
      <p>${t("city.dc_on_map")}</p>
    </div>
    <details class="cv-more cv-rule"><summary>${t("city.dc_how")}</summary>
      <p>${esc(ddata.rule?.text || "")}</p>
      <p>${t("city.dc_how_p")}</p>
    </details>
    <p class="cv-note">${t("city.dc_note", { vintage: esc(ddata.vintage || "") })}</p>`;
}
