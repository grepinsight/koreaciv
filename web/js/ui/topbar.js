import { esc } from "../format.js";
import { icon, glyph } from "./icon.js";
import { statDefs, fmtStat } from "./yieldReport.js";
import { t } from "../i18n.js";

// The national stats are buttons: each opens its report (ui/yieldReport.js, wired in main.js). Each number stands
// under its name. Gold comes before the four yields that are parts of it, and those four sit together in a bracket
// that says so: they are value added by industry inside GRDP (nation.yield_parts.note has the full account).
export function renderTopbar(nation) {
  const button = (d) => {
    const ic = d.yield ? glyph(d.yield, 17) : icon(d.iconId, d.emoji, { size: 17 });
    const value = fmtStat(d, d.value);
    const tip = t("topbar.stat_tip", { name: d.name, description: d.description });
    return `<button type="button" class="yield" data-report="${esc(d.key)}" aria-expanded="false" aria-haspopup="dialog" aria-controls="yield-report"
      title="${esc(tip)}" aria-label="${esc(t("topbar.stat_label", { name: d.name, value }))}" style="--yc:${esc(d.color)}">
      <span class="ico">${ic}</span><span class="yv"><span class="yl">${esc(d.label)}</span><span class="yn">${esc(value)}</span></span><span class="caret" aria-hidden="true"></span></button>`;
  };
  const defs = statDefs(nation);
  const whole = defs.find((d) => d.key === "gold");
  const parts = whole ? defs.filter((d) => d.yield && d !== whole) : [];
  const rest = defs.filter((d) => d !== whole && !parts.includes(d));
  const note = String(nation.yield_parts?.note || "").split(/(?<=\.)\s/)[0];
  const group = parts.length
    ? `<span class="yield-parts" role="group" aria-label="${esc(t("topbar.parts_label", { whole: whole.label }))}" title="${esc(note)}">
      <span class="yp-cap">${esc(t("topbar.parts_caption", { whole: whole.label }))}</span>${parts.map(button).join("")}</span>`
    : "";
  const el = document.getElementById("yields");
  el.innerHTML = rest.map(button).join("") + (whole ? button(whole) : "") + group;
  // When the row is too narrow for every number it scrolls on its own (search and buttons always fit); a fade on
  // the right edge shows there is more, and goes once the row is scrolled to its end.
  const check = () => el.classList.toggle("clipped", el.scrollWidth > el.clientWidth + 1 && el.scrollLeft < el.scrollWidth - el.clientWidth - 1);
  if (!el.dataset.watch) {
    el.dataset.watch = "1";
    el.addEventListener("scroll", check, { passive: true });
    if (typeof ResizeObserver === "function") new ResizeObserver(check).observe(el);
  }
  check();
  document.getElementById("turn").innerHTML = `${t("topbar.turn", { year: esc(nation.year ?? "") })}<span class="turn-src">${esc(nation.vintage || "")}</span>`;
}
