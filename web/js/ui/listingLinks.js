// The buttons that open a listing (ui/listing.js): a rank figure, a category label. The panels of the first screen
// draw them; the listing view itself loads when one is pressed.
import { esc } from "../format.js";
import { t, L } from "../i18n.js";

/** The address of a ranking: "rank.city.gold.11000" (app/listings.js reads it). */
export const rankAddress = (set, key, origin) => ["rank", set, key, ...(origin ? [origin] : [])].join(".");

const RANK_LABEL = { population: "panel.rank_population", gdp: "panel.rank_gdp", gdp_per_capita: "panel.rank_gdp_per", growth: "panel.rank_growth" };

/** The words for a rank's measure: the yield's own label from the data, or the dictionary's for the other four. */
export const rankLabel = (key, nation) => {
  const y = (nation?.yields || []).find((x) => x.key === key);
  return y ? (key === "gold" ? t("panel.rank_gdp") : L(y.label)) : RANK_LABEL[key] ? t(RANK_LABEL[key]) : key;
};

/**
 * A rank figure as a button that opens its full ranking: rankButton("city", "gold", city.id, 3, 161, nation, html).
 * Returns `inner` unchanged when there is no rank, so a place without one shows no button.
 */
export function rankButton(set, key, origin, rank, n, nation, inner, cls = "") {
  if (rank == null) return inner;
  const spec = rankAddress(set, key, origin);
  return `<button type="button" class="ls-open ${cls}" data-list="${esc(spec)}" aria-label="${esc(t("panel.open_rank", { label: rankLabel(key, nation), rank, n }))}">${inner}</button>`;
}

/** A category label as a button that opens the listing at `spec` (null: `inner` unchanged). */
export function categoryButton(spec, label, inner, cls = "") {
  if (!spec) return inner;
  return `<button type="button" class="ls-open ${cls}" data-list="${esc(spec)}" aria-label="${esc(t("panel.open_category", { label }))}">${inner}</button>`;
}
