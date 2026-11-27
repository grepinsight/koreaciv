// The map card: what a click or a tap on something a map layer draws (a station, a line, an arc) opens. It holds the
// tooltip's facts plus buttons, stays until it is closed, and is a bottom sheet on phones, where there is no hover.
// One card per app: opening another replaces it. A card has an address, `card=` in the URL hash, in the form the
// listings use (card=station.s247, card=line.capital-2, card=flow.11000-28000): a link opens it again and the
// browser's Back closes it. The layer that draws the thing registers how to open its kind (resolve()).
import { icon } from "./icon.js";
import { esc } from "../format.js";
import { t } from "../i18n.js";

export function createMapCard(app) {
  let el = null;
  let onClose = null;
  let address = null; // the open card's address, or null for a card without one
  let under = null; // the listing the card was opened under: it closes when another listing takes over
  let wanted = null; // an address from the URL whose kind has no resolver yet
  const resolvers = new Map(); // kind → open(rest of the address)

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
  function show(html, { at = null, label = "", closed = null, address: addr = null } = {}) {
    ensure();
    hide(false);
    onClose = closed;
    address = addr;
    wanted = null;
    under = app.listing?.address ?? app.hash.value("list");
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
    app.hash.update();
  }

  function hide(write = true) {
    wanted = null;
    if (!el || el.hidden) return false;
    el.hidden = true;
    el.innerHTML = "";
    address = null;
    document.body.classList.remove("map-card-open");
    const fn = onClose;
    onClose = null;
    fn?.();
    if (write) app.hash.update();
    return true;
  }

  function open(addr) {
    const dot = addr.indexOf(".");
    const fn = resolvers.get(dot < 0 ? addr : addr.slice(0, dot));
    if (!fn) { wanted = addr; return; }
    wanted = null;
    Promise.resolve(fn(dot < 0 ? "" : addr.slice(dot + 1))).catch((err) => console.warn(`map card ${addr} did not open`, err));
  }
  /** kind: the first part of an address ("station"); fn(rest) opens that card (it may be async) or does nothing. */
  function resolve(kind, fn) {
    resolvers.set(kind, fn);
    if (wanted && (wanted === kind || wanted.startsWith(`${kind}.`))) open(wanted);
  }
  app.hash.register("card", {
    get: () => address ?? wanted,
    set(v) {
      if (v === (address ?? wanted)) return;
      if (v) open(v);
      else hide(false);
    },
  });

  app.on("escape", () => hide());
  app.on("select", () => { hide(); });
  app.on("mode", () => { hide(); });
  // A card opened from a listing's row belongs to that listing.
  app.on("listing", (l) => { if ((l ? app.listing?.address : null) !== under) hide(); });
  // A tap on bare map closes the card without also selecting what lies under it.
  app.on("mapclick", (ev) => hide() && !ev.layer && app.isMobile());
  return { show, hide, resolve, get isOpen() { return !!el && !el.hidden; }, get address() { return address; } };
}

/** The app's one card. */
export const mapCard = (app) => (app.mapCard ??= createMapCard(app));
