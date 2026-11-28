// The national figures of the top bar: which ones there are and how each is written. The top bar draws them on the
// first screen; the report behind each (ui/yieldReport.js) loads when one is opened.
import { compact, isMoney, money, pct } from "../format.js";
import { t } from "../i18n.js";

const fin = Number.isFinite;
export const signedPct = (g, d = 1) => (fin(g) ? `${g >= 0 ? "+" : "−"}${Math.abs(g * 100).toFixed(d)}%` : "–");

// Formats a value of a stat (a currency unit → money, "rate" → %, anything else → compact count).
export function fmtStat(def, v) {
  if (!fin(v)) return "–";
  if (isMoney(def.unit)) return money(v, def.unit);
  if (def.unit === "rate") return pct(v);
  return compact(v);
}

// Every yield is value added from the regional accounts, so each cites the GRDP vintage.
export const yieldSource = (nation) => nation.gdp_vintage || nation.vintage || "";

// Every top-bar stat in display order: population, the yields from nation.json, and unemployment when the data
// build has a labour-force table (none yet: the stat is then left out, not shown as a dash).
export function statDefs(nation) {
  const n = nation?.nation || {};
  const yields = (nation?.yields || []).map((y) => ({
    key: y.key,
    label: y.label,
    name: y.key === "gold" ? t("panel.gdp_paren", { label: y.label }) : y.label,
    color: y.color,
    yield: y,
    unit: y.unit,
    description: y.description || "",
    source: yieldSource(nation),
    value: y.key === "gold" ? n.gdp ?? n.yields?.gold ?? null : n.yields?.[y.key] ?? null,
  }));
  const unemployment = {
    key: "unemployment", label: t("topbar.stat_unemployment"), name: t("topbar.stat_unemployment_name"), color: "#e8dcc0", iconId: "unemployment", emoji: "😐",
    unit: "rate", description: t("topbar.stat_unemployment_desc"), source: nation?.vintage || "", value: n.unemployment ?? null,
  };
  return [
    {
      key: "population", label: t("topbar.stat_population"), name: t("topbar.stat_population"), color: "#e8dcc0", iconId: "pop", emoji: "👥", unit: "people",
      description: t("topbar.stat_population_desc"),
      source: nation?.vintage || "", value: n.population ?? null,
    },
    ...yields,
    ...(Number.isFinite(n.unemployment) ? [unemployment] : []),
  ];
}
