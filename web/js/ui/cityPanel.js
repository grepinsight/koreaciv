import { css } from "../color.js";
import { esc } from "../format.js";
import { isCapital } from "../world.js";
import { t } from "../i18n.js";
import { cityFull, placeAlt, placeHtml, placeName, stateShort } from "../place.js";
import { yieldGrid, amenities, economyRows, industries, gdpRow, popLine, growthSpan, sourceLine, showPanel, hidePanel } from "./infoPanel.js";

/**
 * ctx: {w, nation, onClose, onPedia, onState(stateIndex)}
 */
export function openCityPanel(city, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const owner = city.cell != null ? w.raw.owner[city.cell] : -1;
  const col = css(w.stateColor[owner] || [190, 190, 190]);

  // The city's states as links to their state panels.
  const states = (city.states || [])
    .map((abbr) => ({ abbr, i: w.raw.states.findIndex((s) => s.abbr === abbr) }))
    .map(({ abbr, i }) => (i >= 0 && ctx.onState
      ? `<button class="chip" data-state="${i}" title="${esc(t("panel.open_state", { name: placeName(w.raw.states[i]) }))}">${esc(stateShort(w.raw.states[i]))}</button>`
      : `<span class="chip">${esc(abbr)}</span>`))
    .join("");

  const growth = growthSpan(city, n);
  const ranked = (ctx.cities || []).filter((c) => c.ranks?.gold != null).length;

  showPanel({
    kind: "city",
    kindLabel: t(city.metro === false ? "panel.kind_gun" : "panel.kind_city"),
    stripe: col,
    title: placeName(city),
    titleHtml: `${isCapital(city) ? `<span class="cap" title="${t("panel.capital")}">★</span> ` : ""}${placeHtml(city)}`,
    sub: `${esc(cityFull(city))}${placeAlt(city) && city.full && city.full !== city.name ? ` <span class="alt-name" lang="ko">${esc(city.full)}</span>` : ""}${states ? `<div class="chips">${states}</div>` : ""}`,
    headExtra: popLine(city, growth),
    sections: [
      { title: ranked ? t("panel.sec_yields_rank_city", { n: ranked }) : t("panel.sec_yields"), html: `<div class="yield-grid">${yieldGrid(nation, city.yields, city.ranks, ranked, { set: "city", origin: city.id })}</div>` },
      { title: t("panel.sec_economy"), html: gdpRow(city) + economyRows(city, n) + amenities(city, n) },
      { key: "jobs", title: t("panel.sec_jobs_city"), html: industries(city, nation) },
    ],
    foot: `${sourceLine(nation)} ${t("panel.foot_lq")}`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => ctx.onState(+b.dataset.state)));
    },
  });
}

export const closeCityPanel = hidePanel;
