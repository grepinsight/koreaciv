// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";
import { esc } from "../format.js";
import { PRODUCT } from "../locale.js";
import { t, onLangChange } from "../i18n.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["group_move", [
    [["key_drag", "←↑→↓", "WASD"], "do_pan"],
    [["key_scroll", "+", "–"], "do_zoom"],
    [["key_double"], "do_zoom_spot"],
    [["key_fingers"], "do_pinch"],
    [["key_minimap"], "do_jump"],
  ]],
  ["group_explore", [
    [["key_city"], "do_city"],
    [["key_land"], "do_state"],
    [["/", `${MOD} K`], "do_search"],
    [["L", "Shift L"], "do_lens"],
    [["key_legend"], "do_legend"],
    [["R"], "do_resources"],
  ]],
  ["group_panels", [
    [["?"], "do_help"],
    [["Esc"], "do_esc"],
  ]],
];
// A key is either a dictionary id ("key_drag") or the key cap itself ("WASD").
const keyCap = (k) => (k.startsWith("key_") ? t(`help.${k}`) : k);

/** The version line: composed here from the stamp's fields, so it follows the language. */
export function buildLine(build) {
  if (!build?.version) return t("help.no_build");
  return t("help.build", { name: esc(build.name || PRODUCT), version: esc(build.version), commit: esc(build.commit || "?"), built: esc(build.built || build.built_at || "?") });
}

/**
 * build: the build stamp (data/build.json) or null; the version line under the credits comes from it.
 * onStart: called by the sheet's button that brings the starting points back (app/start.js).
 */
export function initHelp(build = null, { onStart = null } = {}) {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  const render = () => {
    card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="${t("help.close")}">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>${t("help.title")}</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${t(`help.${title}`)}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${keyCap(k)}</kbd>`).join("")}</span><span>${t(`help.${what}`)}</span></div>`).join("")}
      </section>`).join("")}</div>
    ${onStart ? `<p class="help-start"><button type="button" class="btn" data-start>${icon("terrain", "🗺️", { size: 15 })}<span>${t("start.reopen")}</span></button></p>` : ""}
    <p class="help-foot">${t("help.foot", { product: PRODUCT, credit: t("common.credit") })}</p>
    <p class="help-foot help-build" id="build-stamp">${buildLine(build)}</p>`;
  };
  render();
  onLangChange(render);

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target.closest("[data-start]")) {
      close();
      onStart();
    } else if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    e.preventDefault(); // two focusable controls at most: the close button and the starting-points button
    const stops = [...card.querySelectorAll("[data-close], [data-start]")];
    stops[(stops.indexOf(document.activeElement) + (e.shiftKey ? stops.length - 1 : 1)) % stops.length].focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
