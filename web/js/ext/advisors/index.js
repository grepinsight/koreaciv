// Advisors: Civ-style exploration dashboards docked beside the map, linked both ways with it.
//
//   app mode "advisor", params {id, ...}  (id = an advisor id, or none for the council picker)
//   URL hash: #advisor=<id> ("council" for the picker)
//   top-bar button "Advisors"
// Each advisor is a module in views/ exporting mount(ctx) → {onMapHover?, onMapClick?, onEscape?, destroy?}.
// ctx = {app, data, el, link, params, on(name, fn), bubbles(id, opts), tip, setResourceFilter, setShowResources,
//        switchTo(id, params)}: everything registered through ctx is undone when the view goes away.
import { buildData } from "./core/data.js";
import { createLinker, createBubbles, createMapTip } from "./core/link.js";
import { emblem } from "./core/emblems.js";
import { frameNation } from "./core/frame.js";
import { esc, el } from "./core/util.js";
import { icon } from "../../ui/icon.js";
import { tr } from "./core/words.js";

// `needs`: the data files an advisor is built on. One whose files are missing is not registered (no tab, no council
// card, no link from the top-bar reports), so a partial data build shows only the advisors it can fill.
// The dashboards built on cities also chart the 시군구 table (counties.json): density, age, income, land. They wait
// for it instead of opening with half their sections empty.
export const ADVISORS = [
  { id: "energy", needs: ["resources"], get name() { return tr("advisors.main_energy"); }, get role() { return tr("advisors.main_minister_of_power"); }, color: "#d98a2b", dark: "#3a1f08", get blurb() { return tr("advisors.main_where_the_power_comes"); }, load: () => import("./views/energy.js") },
  { id: "economy", needs: ["cities", "nation", "counties"], get name() { return tr("advisors.main_economy"); }, get role() { return tr("advisors.main_treasurer"); }, color: "#c9a43a", dark: "#3a2c08", get blurb() { return tr("advisors.main_who_makes_what_grdp"); }, load: () => import("./views/economy.js") },
  { id: "people", needs: ["cities", "nation", "counties"], get name() { return tr("advisors.main_people"); }, get role() { return tr("advisors.main_keeper_of_the_census"); }, color: "#c46a4f", dark: "#3a140c", get blurb() { return tr("advisors.main_where_people_live_which"); }, load: () => import("./views/people.js") },
  { id: "prosperity", needs: ["cities", "nation", "counties"], get name() { return tr("advisors.main_prosperity"); }, get role() { return tr("advisors.main_steward_of_the_hearth"); }, color: "#3f9c82", dark: "#082a22", get blurb() { return tr("advisors.main_what_each_place_produces"); }, load: () => import("./views/prosperity.js") },
  { id: "knowledge", needs: ["cities", "nation", "counties"], get name() { return tr("advisors.main_knowledge"); }, get role() { return tr("advisors.main_royal_scholar"); }, color: "#4a86d6", dark: "#0a1c3a", get blurb() { return tr("advisors.main_degrees_professional_occupations_and"); }, load: () => import("./views/knowledge.js") },
  { id: "land", needs: ["cities", "nation", "states", "counties"], get name() { return tr("advisors.main_land"); }, get role() { return tr("advisors.main_surveyor_general"); }, color: "#6e9a3c", dark: "#18280a", get blurb() { return tr("advisors.main_forest_farmland_and_city"); }, load: () => import("./views/land.js") },
  { id: "culture", needs: ["wonders"], get name() { return tr("advisors.main_culture"); }, get role() { return tr("advisors.main_keeper_of_wonders"); }, color: "#c25b9a", dark: "#2e0c22", get blurb() { return tr("advisors.main_national_parks_world_heritage"); }, load: () => import("./views/culture.js") },
  { id: "explorer", needs: ["cities", "nation", "states", "counties"], get name() { return tr("advisors.main_explorer"); }, get role() { return tr("advisors.main_cartographer"); }, color: "#9a7bc9", dark: "#1e1236", get blurb() { return tr("advisors.main_slice_and_dice_every"); }, load: () => import("./views/explorer.js") },
];
// The council picker groups its advisors (any advisor not listed here is added to the last group).
const COUNCIL = [
  { get label() { return tr("advisors.main_wealth_and_work"); }, ids: ["economy", "prosperity", "energy"] },
  { get label() { return tr("advisors.main_people_and_land"); }, ids: ["people", "knowledge", "culture", "land"] },
  { get label() { return tr("advisors.main_your_own_questions"); }, ids: ["explorer"] },
];
// 460 px, narrower below 1200 px wide so the whole country still fits beside the dock (matches advisors.css).
const dockW = () => (innerWidth >= 1200 ? 460 : Math.round(Math.min(460, Math.max(340, innerWidth * 0.38))));

function injectCss() {
  if (document.getElementById("advisors-css")) return;
  const l = document.createElement("link");
  l.id = "advisors-css";
  l.rel = "stylesheet";
  l.href = new URL("../../../css/advisors.css", import.meta.url).href;
  document.head.appendChild(l);
}

export async function install(app) {
  const has = await Promise.all(ADVISORS.map((a) => Promise.all(a.needs.map((n) => app.hasData(n))).then((r) => r.every(Boolean))));
  const advisors = ADVISORS.filter((_, k) => has[k]);
  if (!advisors.length) return;
  const byId = new Map(advisors.map((a) => [a.id, a]));
  const council = COUNCIL.map((g) => ({ get label() { return g.label; }, list: g.ids.map((id) => byId.get(id)).filter(Boolean) }));
  const grouped = new Set(COUNCIL.flatMap((g) => g.ids));
  council.at(-1).list.push(...advisors.filter((a) => !grouped.has(a.id)));
  injectCss();
  let data = null, dataP = null;
  let dock = null;
  let active = null; // {adv, api, cleanup: [fn], bubbles: [b], token}
  let current = null; // advisor id or "council"
  let pendingTeardown = false;
  let token = 0;
  let lastId = null;
  let framedFor = null; // the advisor the map was last framed for
  let prevCam = null; // the camera when the advisors opened
  const link = createLinker(app);
  const tip = createMapTip();
  const canvas = document.getElementById("map");

  const ensureData = () => (dataP ??= app.loadCounties().catch(() => null).then(() => (data = buildData(app))));

  // --- top-bar button ---------------------------------------------------------------------------------------------
  const btn = app.ui.addTopButton({
    id: "btn-advisors", label: () => tr("advisors.main_advisors"), title: () => tr("advisors.main_advisors_explore_the_data"),
    onClick: () => (app.mode === "advisor" ? app.setMode(null) : app.setMode("advisor", { id: lastId })),
  });
  // The button keeps its own glyph (a hall with columns), drawn before whatever label the bar gives it.
  const HALL = `<svg class="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 2.5 3 7v2h18V7z" fill="currentColor"/><path d="M5 10.5h2.6v7H5zM10.7 10.5h2.6v7h-2.6zM16.4 10.5H19v7h-2.6zM3.5 19h17v2.5h-17z" fill="currentColor"/></svg>`;
  const paintBtn = () => { if (btn && !btn.querySelector("svg")) btn.insertAdjacentHTML("afterbegin", HALL); };
  paintBtn();
  btn?.setAttribute("aria-pressed", "false");
  app.on("mode", ({ name }) => btn?.setAttribute("aria-pressed", String(name === "advisor")));

  // --- dock shell -------------------------------------------------------------------------------------------------
  function shell() {
    dock = app.ui.dock("left", { width: dockW(), label: tr("advisors.main_advisors") });
    if (dock.querySelector(".adv-root")) return dock.querySelector(".adv-root");
    dock.innerHTML = "";
    dock.classList.add("adv-dock");
    const root = el("div", "adv-root");
    root.innerHTML = `
      <div class="adv-grip" aria-hidden="true"></div>
      <header class="adv-head">
        <button type="button" class="adv-council-btn" data-adv="council" title="${tr("advisors.main_all_advisors")}">${icon("g-people", "👥", { size: 14 })}<span>${tr("advisors.main_council")}</span></button>
        <nav class="adv-tabs" role="tablist" aria-label="${tr("advisors.main_advisors")}">${advisors.map((a) => `<button type="button" role="tab" data-adv="${a.id}" aria-selected="false" title="${esc(`${a.name}: ${a.role}`)}" style="--adv:${a.color}">${emblem(a, 30)}<span class="sr-only">${esc(a.name)}</span></button>`).join("")}</nav>
        <button type="button" class="icon-btn adv-close" aria-label="${tr("advisors.main_close_label")}" title="${tr("panel.close_title")}">${icon("close", "✕", { size: 12 })}</button>
      </header>
      <div class="adv-main" tabindex="-1"></div>`;
    dock.appendChild(root);
    root.addEventListener("click", (e) => {
      const t = e.target.closest("button");
      if (!t) return;
      if (t.classList.contains("adv-close")) return app.setMode(null);
      if (t.dataset.adv) return switchTo(t.dataset.adv === "council" ? null : t.dataset.adv);
      if (t.dataset.pedia) return app.pedia?.open?.(t.dataset.pedia);
      if (t.hasAttribute("data-frame")) return link.frame() || frameNation(app);
    });
    root.querySelector(".adv-tabs").addEventListener("keydown", (e) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      const tabs = [...root.querySelectorAll(".adv-tabs [role=tab]")];
      let i = tabs.indexOf(document.activeElement);
      i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
      e.preventDefault();
      tabs[i].focus();
      switchTo(tabs[i].dataset.adv);
    });
    return root;
  }

  function switchTo(id, params = {}) {
    if (app.mode === "advisor" && (id || "council") === current && !Object.keys(params).length) return;
    app.setMode("advisor", { ...params, id: id || null });
  }

  // --- views ------------------------------------------------------------------------------------------------------
  function teardownView() {
    if (!active) return;
    const a = active;
    active = null;
    try { a.api?.destroy?.(); } catch (err) { console.error("advisor destroy failed", err); }
    dispose(a);
    link.clear();
    tip.hide();
  }
  // Run (and forget) a view's cleanups and bubbles; safe to call again for anything registered later.
  function dispose(a) {
    const fns = a.cleanup.splice(0).reverse(), bs = a.bubbles.splice(0);
    for (const f of fns) { try { f(); } catch (err) { console.error(err); } }
    for (const b of bs) b.destroy();
  }

  async function show(id, params) {
    const my = ++token;
    const root = shell();
    const adv = id ? byId.get(id) : null;
    current = adv ? adv.id : "council";
    if (adv) lastId = adv.id;
    root.style.setProperty("--adv", adv?.color || "#c9a45c");
    root.querySelectorAll(".adv-tabs [role=tab]").forEach((b) => {
      const on = b.dataset.adv === current;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on || (!adv && b === root.querySelector(".adv-tabs [role=tab]")) ? 0 : -1;
    });
    root.querySelector(".adv-council-btn").setAttribute("aria-pressed", String(!adv));
    teardownView();
    // Every advisor is national in scope: frame the whole country beside the dock when one opens (or the council
    // first appears), not when the same advisor is re-shown with new parameters.
    if (current !== framedFor) {
      framedFor = current;
      requestAnimationFrame(() => { if (my === token && app.mode === "advisor") frameNation(app); });
    }
    const main = root.querySelector(".adv-main");
    main.scrollTop = 0;
    dock.scrollTop = 0;
    if (!adv) {
      main.innerHTML = councilHtml();
      main.querySelectorAll(".adv-card").forEach((c) => c.addEventListener("click", () => switchTo(c.dataset.adv)));
      return;
    }
    main.innerHTML = `${titleHtml(adv)}<div class="adv-body"><div class="adv-loading">${tr("advisors.main_loading", { role: esc(adv.role) })}</div></div>`;
    let mod;
    try {
      [mod] = await Promise.all([adv.load(), ensureData()]);
    } catch (err) {
      console.error(err);
      if (my === token) main.querySelector(".adv-body").innerHTML = `<p class="adv-empty pad">${tr("advisors.main_load_failed", { message: esc(err.message || err) })}</p>`;
      return;
    }
    if (my !== token || app.mode !== "advisor") return;
    const body = main.querySelector(".adv-body");
    // The loading line stays while an advisor that awaits its own files mounts; it is removed once the view is up.
    const loading = body.querySelector(".adv-loading");
    body.replaceChildren(...(loading ? [loading] : []));
    const a = { adv, api: null, cleanup: [], bubbles: [], token: my };
    active = a;
    const ctx = {
      app, data, el: body, link, tip, params: params || {}, advisor: adv,
      on(name, fn) { const off = app.on(name, fn); a.cleanup.push(off); return off; },
      bubbles(id, opts = {}) {
        const b = createBubbles(app, `adv-${adv.id}-${id}`, opts);
        b.handlers = opts;
        a.bubbles.push(b);
        return b;
      },
      setResourceFilter(f) {
        if (!a.savedFilter) { a.savedFilter = { f: app.state.resourceFilter }; a.cleanup.push(() => app.setResourceFilter(a.savedFilter.f)); }
        app.setResourceFilter(f);
      },
      setShowResources(on) {
        if (!a.savedShow) { a.savedShow = { v: app.state.showResources }; a.cleanup.push(() => app.setShowResources(a.savedShow.v)); }
        app.setShowResources(on);
      },
      /** Colour the map with a lens (a lenses.json id, a lens object, or null) while this view is open. The lens the
       *  viewer had is restored on exit, unless they have picked another one themselves since. */
      setLens(ref) {
        if (!a.lensSaved) {
          a.lensSaved = { lens: app.state.lens, ours: new Set() };
          a.cleanup.push(() => {
            const cur = app.state.lens;
            if (cur === a.lensSaved.lens || (cur && !a.lensSaved.ours.has(cur))) return;
            app.setLens(a.lensSaved.lens || null);
          });
        }
        app.setLens(ref);
        if (app.state.lens) a.lensSaved.ours.add(app.state.lens);
      },
      switchTo,
      cleanup: (fn) => a.cleanup.push(fn),
    };
    try {
      a.api = (await mod.mount(ctx)) || {};
    } catch (err) {
      console.error(`advisor "${adv.id}" failed`, err);
      body.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">${tr("advisors.main_draw_failed")}</p>`);
      a.api = {};
    }
    loading?.remove();
    // The view may have been switched away while it awaited its files: undo what it registered.
    if (active !== a) {
      try { a.api?.destroy?.(); } catch (err) { console.error(err); }
      dispose(a);
      return;
    }
    // Map hover → dashboard, only while a view that wants it is open (the app skips hover work without listeners).
    if (a.api.onMapHover && active === a) {
      a.cleanup.push(app.on("hover", (h) => {
        try { a.api.onMapHover(h); } catch (err) { console.error(err); }
      }));
    }
  }

  function titleHtml(adv) {
    return `<div class="adv-title" style="--adv:${adv.color}">
      ${emblem(adv, 64)}
      <div class="adv-titles"><div class="adv-kind">${esc(adv.role)}</div><h2>${esc(adv.name)}</h2><p>${esc(adv.blurb)}</p></div>
    </div>`;
  }

  function councilHtml() {
    return `<div class="adv-title council"><div class="adv-titles"><div class="adv-kind">${tr("advisors.main_council_kind")}</div><h2>${tr("advisors.main_advisors")}</h2>
      <p>${tr("advisors.main_council_p")}</p></div></div>
      ${council.filter((g) => g.list.length).map((g) => `<h4 class="adv-council-h">${esc(g.label)}</h4><div class="adv-council">${g.list.map((a) => `<button type="button" class="adv-card" data-adv="${a.id}" style="--adv:${a.color}">
        ${emblem(a, 48)}<span class="t"><span class="r">${esc(a.role)}</span><b>${esc(a.name)}</b><span class="d">${esc(a.blurb)}</span></span></button>`).join("")}</div>`).join("")}
      <p class="adv-note pad">${tr("advisors.main_council_note")}</p>`;
  }

  // --- map → dashboard --------------------------------------------------------------------------------------------
  let lastBubble = null;
  canvas?.addEventListener("pointermove", (e) => {
    if (app.mode !== "advisor" || !active || e.pointerType !== "mouse" || e.buttons) return;
    let hit = null, owner = null;
    for (const b of active.bubbles) {
      hit = b.hit(e.clientX, e.clientY);
      if (hit) { owner = b; break; }
    }
    if (hit !== lastBubble) {
      for (const b of active.bubbles) b.setHot(b === owner ? hit.key : null);
      lastBubble = hit;
      link.fromMap(() => {
        owner?.handlers.onHover?.(hit);
        if (!hit) for (const b of active.bubbles) b.handlers.onHover?.(null);
      });
    }
    if (hit && owner.handlers.tip) tip.show(e.clientX, e.clientY, owner.handlers.tip(hit));
    else tip.hide();
  });
  canvas?.addEventListener("pointerleave", () => {
    if (!lastBubble || !active) return;
    link.fromMap(() => { for (const b of active.bubbles) { b.setHot(null); b.handlers.onHover?.(null); } });
    lastBubble = null;
    tip.hide();
  });
  app.on("mapclick", (ev) => {
    if (app.mode !== "advisor" || !active) return false;
    for (const b of active.bubbles) {
      const hit = b.hit(ev.x, ev.y);
      if (hit && b.handlers.onClick) { b.handlers.onClick(hit); return true; }
    }
    return active.api?.onMapClick?.(ev) === true;
  });

  // --- mode -------------------------------------------------------------------------------------------------------
  app.registerMode("advisor", {
    enter(params) {
      // Remember where the camera was when the advisors opened (not on a switch between advisors), to fly back on exit.
      if (!pendingTeardown && !current) prevCam = { x: app.cam.x, y: app.cam.y, scale: app.cam.scale };
      pendingTeardown = false;
      show(params?.id && byId.has(params.id) ? params.id : null, params);
    },
    exit() {
      // A switch between advisors is exit() + enter() in one go: keep the dock and only rebuild its content.
      pendingTeardown = true;
      token++;
      queueMicrotask(() => {
        if (!pendingTeardown) return;
        pendingTeardown = false;
        teardownView();
        current = null;
        framedFor = null;
        // Back to the view the advisors were opened from (unless another mode, e.g. the City view, took over).
        const p = prevCam;
        prevCam = null;
        if (p && app.mode == null) {
          const fs = app.cam.fitScale;
          if (fs > 0 && Math.abs(p.scale / fs - 1) < 0.03) app.home();
          else { app.cam.flyTo(p.x, p.y, p.scale, 650); app.requestDraw(); }
        }
        // Leave the left dock alone if another mode has already put its own content there.
        const d = dock, root = d?.querySelector(".adv-root");
        dock = null;
        if (!d || !root) return;
        root.remove();
        d.classList.remove("adv-dock");
        if (!d.children.length) app.ui.undock("left");
      });
    },
    onEscape() {
      if (active?.api?.onEscape?.() === true) return true;
      return false;
    },
  });

  app.hash.register("advisor", {
    get: () => (app.mode === "advisor" ? current || "council" : null),
    set(v) {
      if (v) {
        const id = byId.has(v) ? v : null;
        if (app.mode !== "advisor" || (id || "council") !== current) app.setMode("advisor", { id });
      } else if (app.mode === "advisor") app.setMode(null);
    },
  });

  // Every word in the dock, and every label baked into the data model, is rebuilt in the new language.
  app.on("lang", () => {
    data = null;
    dataP = null;
    paintBtn();
    if (app.mode !== "advisor") return;
    dock?.querySelector(".adv-root")?.remove();
    show(current && current !== "council" ? current : null, {});
  });

  app.advisors = { list: advisors, open: (id, params) => switchTo(id, params), get current() { return current; }, data: () => data, ensureData };
}
