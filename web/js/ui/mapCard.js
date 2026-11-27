// The map card: what a click or a tap on something a map layer draws (a station, a line, an arc) opens. It holds the
// tooltip's facts plus buttons, stays until it is closed, and is a bottom sheet on phones, where there is no hover.
// One card per app: opening another replaces it.
import { icon } from "./icon.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";

export function createMapCard(app) {
  let el = null;
  let onClose = null;

  function ensure() {
    if (el) return;
    el = document.createElement("aside");
    el.id = "map-card";
    el.className = "panel map-card";
    el.hidden = true;
    el.setAttribute("role", "dialog");
    document.body.appendChild(el);
    el.addEventListener("click", (e) => {
      if (e.target.closest(".mc-close")) return hide();
      // a button that opens a listing or flies somewhere has done the card's job
      if (e.target.closest("[data-list]")) hide();
    });
  }

  /** html: the body (escaped by the caller). at: {x, y} screen css px of the thing, or null to centre the card. */
  function show(html, { at = null, label = "", closed = null } = {}) {
    ensure();
    hide();
    onClose = closed;
    el.setAttribute("aria-label", label);
    el.innerHTML = `<button type="button" class="icon-btn mc-close" aria-label="${esc(t("transit.card_close"))}" title="${esc(t("transit.card_close"))}">${icon("close", "✕", { size: 12 })}</button><div class="mc-body">${html}</div>`;
    el.hidden = false;
    el.style.left = el.style.top = "";
    if (!app.isMobile()) {
      const r = el.getBoundingClientRect();
      const a = app.visibleArea();
      const x = at ? at.x + 18 : (a.x0 + a.x1) / 2 + 24, y = at ? at.y + 14 : (a.y0 + a.y1) / 2 + 24;
      el.style.left = `${Math.max(8, Math.min(innerWidth - r.width - 8, x))}px`;
      el.style.top = `${Math.max(48, Math.min(innerHeight - r.height - 64, y))}px`;
    }
    document.body.classList.add("map-card-open");
  }

  function hide() {
    if (!el || el.hidden) return false;
    el.hidden = true;
    el.innerHTML = "";
    document.body.classList.remove("map-card-open");
    const fn = onClose;
    onClose = null;
    fn?.();
    return true;
  }

  app.on("escape", () => hide());
  app.on("select", () => { hide(); });
  app.on("mode", () => { hide(); });
  // A tap on bare map closes the card without also selecting what lies under it.
  app.on("mapclick", (ev) => hide() && !ev.layer && app.isMobile());
  return { show, hide, get isOpen() { return !!el && !el.hidden; } };
}

/** The app's one card. */
export const mapCard = (app) => (app.mapCard ??= createMapCard(app));
