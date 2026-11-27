import { css } from "../color.js";
import { esc, popShort } from "../format.js";
import { isCapital } from "../world.js";
import { TERMS } from "../locale.js";
import { t, placeName } from "../i18n.js";
import { yieldGrid, amenities, economyRows, industries, gdpRow, popLine, growthSpan, sourceLine, showPanel } from "./infoPanel.js";

/**
 * Opens the panel for state `idx` (index into world.json states / states.json).
 * ctx: {w, nation, states (states.json or null), cities, onClose, onPedia, onCity(city)}
 */
export function openStatePanel(idx, ctx) {
  const { w, nation } = ctx;
  const n = nation.nation;
  const geo = w.raw.states[idx] || {};
  // states.json is in the same order as world.json states; fall back to matching by fips.
  let st = ctx.states?.[idx];
  if (st && geo.fips && st.fips && st.fips !== geo.fips) st = ctx.states.find((s) => s.fips === geo.fips);
  st = st || { ...geo };
  const name = st.name || geo.name || TERMS.state;
  const abbr = st.abbr || geo.abbr || "";
  const count = ctx.states?.length || w.raw.states.length;

  const cities = (ctx.cities || []).filter((c) => (c.states || []).includes(abbr)).slice(0, 8);
  const cityRows = cities.length
    ? `<div class="city-list">${cities
        .map((c) => {
          const multi = (c.states || []).length > 1 ? `<span class="muted"> (${esc(c.states.join("–"))})</span>` : "";
          return `<button class="city-row" data-city="${esc(c.id)}" title="${esc(c.full || c.name)}">
            <span class="cr-name">${isCapital(c) ? "★ " : ""}${esc(placeName(c))}${multi}</span>
            <span class="cr-pop">${popShort(c.population)}</span><span class="cr-go" aria-hidden="true">›</span></button>`;
        })
        .join("")}</div>`
    : `<p class="muted">${t("panel.no_cities")}</p>`;

  const hasEcon = st.population != null || st.yields;
  showPanel({
    kind: "state",
    stripe: css(w.stateColor[idx] || [190, 190, 190]),
    title: name,
    titleHtml: esc(placeName({ name, name_en: st.name_en || geo.name_en })),
    sub: geo.fips ? t("panel.state_sub", { abbr: esc(abbr), code: esc(geo.fips) }) : esc(abbr),
    headExtra: hasEcon ? popLine(st, growthSpan(st, n)) : "",
    sections: [
      st.yields && { title: t("panel.sec_yields_rank"), html: `<div class="yield-grid">${yieldGrid(nation, st.yields, st.ranks, count, { set: "state", origin: st.fips })}</div>` },
      hasEcon && { title: t("panel.sec_economy"), html: gdpRow(st) + economyRows(st, n) + amenities(st, n) },
      st.jobs && { title: t("panel.sec_jobs_state"), html: industries(st, nation, 8) },
      { title: t("panel.sec_cities"), html: cityRows },
      !hasEcon && { title: t("panel.sec_data"), html: `<p class="muted">${t("panel.no_state_data")}</p>` },
    ],
    foot: `${sourceLine(nation)} ${t("panel.foot_ranks", { count })}`,
    onClose: ctx.onClose,
    onPedia: ctx.onPedia,
    wire(panel) {
      panel.querySelectorAll("[data-city]").forEach((b) => {
        b.onclick = () => {
          const c = ctx.cities.find((x) => x.id === b.dataset.city);
          if (c) ctx.onCity(c);
        };
      });
    },
  });
}
