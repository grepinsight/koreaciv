// What the migration layer says in words: the arc tooltip and card, and the migration section of a city or 시도
// panel. HTML strings; every data value is escaped. The caveat and the note on what koreaciv computed are
// flows.json's own texts (rules.caveat, rules.derived).
import { esc, int } from "../../format.js";
import { t } from "../../i18n.js";
import { placeHtml, placeName } from "../../place.js";
import { icon } from "../../ui/icon.js";
import { miniBars } from "../../ui/miniChart.js";
import { netSeries, statePartners } from "./model.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const people = (n) => t("flows.people", { n: int(n) });
const signed = (n, text = int) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${text(Math.abs(n))}`;
const peopleSigned = (n) => t("flows.people", { n: signed(n) });
const tone = (n) => (n > 0 ? "mv-gain" : n < 0 ? "mv-loss" : "");
const row = (label, value, ic) => `<div class="stat-row"><span class="sl">${icon(ic, "•", { size: 14 })}${esc(label)}</span><span>${value}</span></div>`;

/** "서울 → 인천" with the two counts and the difference. byId: Map<city id, city>. */
export function arcTip(flows, a, byId) {
  const from = byId.get(a.from), to = byId.get(a.to);
  return [
    `<b>${esc(placeName(from))} → ${esc(placeName(to))}</b> ${muted(String(flows.year))}`,
    t("flows.tip_went", { n: `<b>${int(a.count)}</b>` }),
    t("flows.tip_back", { n: int(a.back) }),
    t("flows.tip_net", { to: esc(placeName(to)), n: int(a.net) }),
    muted(t("flows.tip_open")),
  ].join("<br>");
}

export function arcCard(flows, a, byId) {
  const from = byId.get(a.from), to = byId.get(a.to);
  const btn = (c) => `<button type="button" class="chip" data-city="${esc(c.id)}">${esc(t("flows.open_city", { city: placeName(c) }))}</button>`;
  return `<h3 class="mc-title">${esc(placeName(from))} → ${esc(placeName(to))}</h3><p class="mc-sub">${esc(t("flows.year_moves", { year: flows.year }))}</p>
    <div class="mc-line">${t("flows.tip_went", { n: `<b>${int(a.count)}</b>` })}</div>
    <div class="mc-line">${t("flows.tip_back", { n: int(a.back) })}</div>
    <div class="mc-line">${t("flows.tip_net", { to: esc(placeName(to)), n: int(a.net) })}</div>
    <div class="mc-actions">${btn(from)}${btn(to)}<button type="button" class="chip" data-list="flows.count">${esc(t("flows.all_pairs"))}</button></div>
    <p class="mc-note">${esc(flows.rules?.caveat || "")}</p>`;
}

function partnerList(rows, byId, dir, backKey) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  return `<ol class="mv-list">${rows.filter((r) => byId.has(r[0])).map(([id, n, back]) => {
    const c = byId.get(id);
    return `<li><button type="button" class="mv-row" data-city="${esc(id)}" title="${esc(t("flows.open_city", { city: placeName(c) }))}">
      <span class="mv-nm">${placeHtml(c)}</span>
      <span class="mv-v">${people(n)} ${muted(t(backKey, { n: int(back) }))}</span>
      <span class="mv-track mv-${dir}"><i style="width:${((n / max) * 100).toFixed(1)}%"></i></span></button></li>`;
  }).join("")}</ol>`;
}

const notes = (flows) => `<p class="mv-note">${esc(flows.rules?.caveat || "")}</p>
  <p class="mv-note">${esc(flows.rules?.derived || "")} ${esc(t("list.source", { vintage: flows.vintage?.flows || "" }))}</p>`;

/** The migration section of a city's panel. cities: cities.json; "" when the file has no row for the city. */
export function citySection(flows, city, cities) {
  const c = flows?.cities?.[city.id];
  if (!c) return "";
  const byId = new Map(cities.map((x) => [x.id, x]));
  const all = cities.filter((x) => flows.cities[x.id]);
  const rank = all.filter((x) => flows.cities[x.id].net_rate > c.net_rate).length + 1;
  const series = netSeries(flows, city.id);
  const head = (key, spec) => `<h4 class="mv-h4"><button type="button" class="mv-open" data-list="${esc(spec)}" title="${esc(t("flows.open_full"))}">${esc(t(key))}<span aria-hidden="true"> ›</span></button></h4>`;
  return `
    ${row(t("flows.arrivals"), `<b>${people(c.arrivals)}</b>`, "l-net_migration")}
    ${row(t("flows.departures"), `<b>${people(c.departures)}</b>`, "l-net_migration")}
    ${row(t("flows.net"), `<b class="${tone(c.net)}">${peopleSigned(c.net)}</b>`, "l-growth")}
    ${row(t("flows.net_rate"), `<b class="${tone(c.net)}">${signed(c.net_rate, (v) => v.toFixed(1))}</b>
      <button type="button" class="chip mv-rank" data-list="migration.rate.${esc(city.id)}" title="${esc(t("flows.open_rank"))}">${esc(t("flows.rank_of", { rank, n: all.length }))}</button>`, "pop")}
    ${row(t("flows.within"), `<b>${people(c.within)}</b>`, "l-developed")}
    ${series.length > 1 ? `<div class="mv-chart">${miniBars(series, { fmt: (v) => peopleSigned(v), label: t("flows.series_label", { city: placeName(city), from: series[0].year, to: series.at(-1).year }) })}
      <p class="mv-note">${esc(t("flows.series_note", { from: series[0].year, to: series.at(-1).year }))}</p></div>` : ""}
    ${head("flows.where_to", `moves.to.${city.id}`)}
    ${partnerList(c.to, byId, "out", "flows.came_back")}
    ${head("flows.where_from", `moves.from.${city.id}`)}
    ${partnerList(c.from, byId, "in", "flows.went_back")}
    ${notes(flows)}`;
}

/** The migration section of a 시도 panel, from the 17 × 17 matrix. states: world.json states ({fips, name, name_en}). */
export function stateSection(flows, info, states) {
  const s = statePartners(flows, info.fips);
  if (!s) return "";
  const byCode = new Map(states.map((x, index) => [x.fips, { ...x, index }]));
  const max = Math.max(1, ...s.partners.map((p) => Math.max(p.out, p.in)));
  return `
    ${row(t("flows.arrivals_state"), `<b>${people(s.arrivals)}</b>`, "l-net_migration")}
    ${row(t("flows.departures_state"), `<b>${people(s.departures)}</b>`, "l-net_migration")}
    ${row(t("flows.net"), `<b class="${tone(s.net)}">${peopleSigned(s.net)}</b>`, "l-growth")}
    ${row(t("flows.within_state"), `<b>${people(s.within)}</b>`, "l-developed")}
    <h4 class="mv-h4">${esc(t("flows.state_partners"))}</h4>
    <ol class="mv-list">${s.partners.filter((p) => byCode.has(p.code)).map((p) => {
      const st = byCode.get(p.code);
      return `<li><button type="button" class="mv-row" data-state-index="${st.index}" title="${esc(t("panel.open_state", { name: placeName(st) }))}">
        <span class="mv-nm">${placeHtml(st)}</span>
        <span class="mv-v">${t("flows.out_in", { out: int(p.out), in: int(p.in) })}</span>
        <span class="mv-track mv-out"><i style="width:${((p.out / max) * 100).toFixed(1)}%"></i></span>
        <span class="mv-track mv-in"><i style="width:${((p.in / max) * 100).toFixed(1)}%"></i></span></button></li>`;
    }).join("")}</ol>
    ${notes(flows)}`;
}
