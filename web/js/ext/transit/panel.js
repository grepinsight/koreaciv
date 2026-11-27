// What the subway layer says in words: the hover tooltips, the cards a click opens, and the subway section of a
// city or 시도 panel. HTML strings; every data value is escaped. Facts that are not numbers (what a rider figure
// counts, which lines have none) are quoted from transit.json's own rule and note texts.
import { esc, int, count3 } from "../../format.js";
import { t, getLang } from "../../i18n.js";
import { icon } from "../../ui/icon.js";
import { miniLine } from "../../ui/miniChart.js";
import { stationPeriods, lineSeries } from "./model.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const english = () => getLang() === "en";
export const lineName = (l) => (english() && l.name_en ? l.name_en : l.name);
const stationName = (st) => `${esc(st.name)}${english() && st.name_en && st.name_en !== st.name ? ` ${muted(esc(st.name_en))}` : ""}`;

// Black or white text, whichever reads on the line's colour.
function inkOn(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55 ? "#1b1815" : "#fff";
}
/** A line's name on its colour; `open` makes it a button that opens the listing of its stations. */
export function lineChip(l, { open = false } = {}) {
  const style = `background:${esc(l.color)};color:${inkOn(l.color)}`;
  return open
    ? `<button type="button" class="tr-chip" style="${style}" data-list="line.${esc(l.id)}" title="${esc(t("transit.open_line", { line: lineName(l) }))}">${esc(lineName(l))}</button>`
    : `<span class="tr-chip" style="${style}">${esc(lineName(l))}</span>`;
}

const perDay = (n) => t("transit.per_day", { n: `<b>${int(n)}</b>` });
const periodText = (list) => list.map((p) => esc(p.label)).join(", ");
const sourceTitle = (sources, id) => (sources || []).find((s) => s.id === id)?.title || id;

function stationLines(tr, st, open) {
  const lines = [`<div class="tr-chips">${st.lines.map((k) => lineChip(tr.lines[k], { open })).join("")}</div>`];
  if (st.riders != null) {
    lines.push(`${perDay(st.riders)} ${muted(t("transit.on_off", { on: int(st.on), off: int(st.off) }))}`);
    lines.push(muted(t("transit.period", { period: periodText(stationPeriods(tr, st)) })));
    if (st.uncounted?.length) lines.push(`<span class="tr-warn">${t("transit.uncounted", { lines: st.uncounted.map((k) => esc(lineName(tr.lines[k]))).join(", ") })}</span>`);
  } else lines.push(muted(t("transit.station_no_figure")));
  return lines;
}

export function stationTip(tr, st) {
  return [`<b>${stationName(st)}</b> ${muted(esc(st.place || ""))}`, ...stationLines(tr, st, false)].join("<br>");
}

/** The card: the tooltip's facts, the split by line where the figure has one, and the way to the ranking. */
export function stationCard(tr, st, k) {
  const split = (st.by_line || []).length > 1
    ? `<div class="tr-split">${st.by_line.map(([li, on, off]) => `<div><span>${lineChip(tr.lines[li])}</span><span>${t("transit.per_day", { n: int(on + off) })}</span></div>`).join("")}</div>` : "";
  const rank = st.riders == null ? null : tr.stations.filter((x) => x.riders != null && x.riders > st.riders).length + 1;
  const n = tr.stations.filter((x) => x.riders != null).length;
  return `<h3 class="mc-title">${stationName(st)}</h3><p class="mc-sub">${esc(st.place || "")}</p>
    ${stationLines(tr, st, true).map((l) => `<div class="mc-line">${l}</div>`).join("")}${split}
    <div class="mc-actions">${rank != null ? `<button type="button" class="chip" data-list="stations.s${k}">${esc(t("transit.rank_of", { rank, n }))}</button>` : ""}</div>
    <p class="mc-note">${esc(tr.rules?.ridership?.split(/(?<=[.。])\s/)[0] || "")}</p>`;
}

function lineFacts(tr, l) {
  const kind = (tr.kinds || []).find((x) => x.id === l.kind)?.name || "";
  const year = tr.years?.at(-1);
  const latest = l.yearly?.at(-1);
  const out = [
    `${esc(kind)}${l.opened ? `, ${t("transit.opened", { year: l.opened })}` : ""}, ${t("transit.km", { km: l.km.toFixed(1) })}, ${t("transit.n_stations", { n: l.stations })}`,
    muted(esc(l.operator || "")),
  ];
  if (latest != null) out.push(`<b>${t("transit.yearly", { year, n: count3(latest) })}</b>`);
  else out.push(muted(t("transit.no_yearly")));
  if (l.riders != null) out.push(`${perDay(l.riders)} ${muted(t("transit.at_stations"))}`);
  else out.push(muted(t("transit.line_no_figure")));
  return out;
}

const spark = (tr, l) => {
  const series = lineSeries(tr, l);
  if (series.length < 2) return "";
  return `<div class="tr-spark">${miniLine(series, { color: "#ecd08e", fmt: count3, label: t("transit.spark_label", { line: lineName(l), from: series[0].year, to: series.at(-1).year }) })}
    <span class="muted">${series[0].year}–${series.at(-1).year}</span></div>`;
};

export function lineTip(tr, l) {
  return [`${lineChip(l)} ${muted(esc(tr.systems[l.system] ? (english() ? tr.systems[l.system].name_en : tr.systems[l.system].name) : ""))}`, ...lineFacts(tr, l)].join("<br>")
    + spark(tr, l) + `<span class="muted">${esc(tr.vintage?.yearly || "")}</span>`;
}

export function lineCard(tr, l) {
  const sys = tr.systems[l.system];
  return `<h3 class="mc-title">${lineChip(l)}</h3>
    ${lineFacts(tr, l).map((x) => `<div class="mc-line">${x}</div>`).join("")}${spark(tr, l)}
    <div class="mc-actions"><button type="button" class="chip" data-list="line.${esc(l.id)}">${esc(t("transit.stations_of", { line: lineName(l) }))}</button>
      ${sys ? `<button type="button" class="chip" data-list="system.${esc(sys.id)}">${esc(t("transit.lines_of", { system: english() ? sys.name_en : sys.name }))}</button>` : ""}</div>
    <p class="mc-note">${esc(tr.vintage?.yearly || "")}</p>`;
}

/**
 * The subway section of a panel: stations, lines, riders a day and the five busiest stations of a city
 * (summary.cities[id]) or a 시도 (summary.states[abbr]). "" when the place has no station.
 * origin: the address part that marks this place in the national station ranking (a city id), or null.
 */
export function placeSection(tr, sum, { origin = null, sources = null } = {}) {
  if (!tr || !sum || !sum.stations) return "";
  const lines = sum.lines.map((k) => tr.lines[k]);
  const systems = [...new Set(lines.map((l) => l.system))].map((i) => tr.systems[i]);
  const periods = [...new Set(systems.flatMap((s) => s.periods))].map((i) => tr.periods[i]).filter(Boolean);
  const top = (sum.top || []).map((k) => ({ k, st: tr.stations[k] })).filter((x) => x.st);
  const max = Math.max(1, ...top.map((x) => x.st.riders || 0));
  const row = (label, value, ic) => `<div class="stat-row"><span class="sl">${icon(ic, "•", { size: 14 })}${esc(label)}</span><span>${value}</span></div>`;
  // Of this place's lines, the ones no station file covers: the data's general note names all six in the country.
  const missing = lines.filter((l) => l.counted === false);
  const listSpec = origin ? `stations.${origin}` : "stations";
  return `
    ${row(t("transit.sec_stations"), `<b>${t("transit.n_stations", { n: int(sum.stations) })}</b>${sum.counted < sum.stations ? ` ${muted(t("transit.n_counted", { n: int(sum.counted) }))}` : ""}`, "t-rail")}
    ${row(t("transit.sec_lines"), `<b>${t("transit.n_lines", { n: lines.length })}</b>`, "layers")}
    ${sum.riders ? row(t("transit.sec_riders"), perDay(sum.riders), "pop") : ""}
    <div class="tr-chips tr-chips-wrap">${lines.map((l) => lineChip(l, { open: true })).join("")}</div>
    <div class="tr-systems">${systems.map((s) => `<button type="button" class="chip" data-list="system.${esc(s.id)}">${esc(t("transit.lines_of", { system: english() ? s.name_en : s.name }))}</button>`).join("")}</div>
    ${top.length ? `<h4 class="mv-h4"><button type="button" class="mv-open" data-list="${esc(listSpec)}" title="${esc(t("transit.open_ranking"))}">${esc(t("transit.busiest"))}<span aria-hidden="true"> ›</span></button></h4>
    <ol class="mv-list">${top.map(({ k, st }) => `<li><button type="button" class="mv-row" data-station="${k}" title="${esc(t("transit.go_station", { name: st.name }))}">
      <span class="mv-nm"><span class="ls-dots" aria-hidden="true">${st.lines.map((i) => `<i style="background:${esc(tr.lines[i].color)}"></i>`).join("")}</span>${stationName(st)}</span>
      <span class="mv-v">${t("transit.per_day", { n: int(st.riders) })}</span>
      <span class="mv-track"><i style="width:${((st.riders / max) * 100).toFixed(1)}%"></i></span></button></li>`).join("")}</ol>` : ""}
    <p class="mv-note">${t("transit.period", { period: periodText(periods) })} ${missing.length ? t("transit.place_uncounted", { lines: missing.map((l) => esc(lineName(l))).join(", ") }) : ""}
      ${t("transit.source", { files: [sourceTitle(sources, "seoul_subway_card"), sourceTitle(sources, "korail_metro"), sourceTitle(sources, "metro_operators")].map(esc).join("; "), lines: esc(tr.vintage?.lines || "") })}</p>`;
}
