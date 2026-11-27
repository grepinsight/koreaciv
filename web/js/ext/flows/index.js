// The migration layer: arcs between cities from flows.json, a switch in the Map menu, a tooltip and a card per arc,
// and the migration section of city and 시도 panels.
//
// Which arcs are on the map (model.js pickArcs):
//   * a selected city (or the city a "where people went" listing is about): its own arcs, drawn per frame as an
//     overlay so they lie above the City View's dimming, with each partner named;
//   * the whole-country view: the largest pairs (flows.home_rank), in the cached static map;
//   * zoomed in: the pairs with both ends inside the rendered view, the largest first.
// flows.json (about 115 kB) is fetched when the switch is first on, a place's panel opens, or a listing needs it.
import { pickArcs, layoutArcs, arcDistance, arcWidth, arcControl, arcPoint, HOME_ZOOM } from "./model.js";
import { drawFlowArcs } from "../../render/art/flows.js";
import { arcTip, arcCard, citySection, stateSection } from "./panel.js";
import { registerPlaceSection } from "../../app/placeSections.js";
import { mapCard } from "../../ui/mapCard.js";
import { compact } from "../../format.js";
import { SANS } from "../../fonts.js";
import { t, getLang } from "../../i18n.js";

export const MIGRATION_DEFAULT = false;

export function installFlows(app, { on, only = () => {} }) {
  let flows = null;
  let loading = null;
  let listed = null; // the city a partners listing is about
  let drawn = []; // the arcs on screen now, for hover and clicks
  on.migration = MIGRATION_DEFAULT;
  const grid = app.w.grid;
  const pos = new Map(app.data.cities.filter((c) => c.cell != null).map((c) => [c.id, [grid.cx(c.cell), grid.cy(c.cell)]]));
  const byId = app.cityById;

  const load = () => (loading ??= app.loadData("flows").then((d) => {
    flows = d || null;
    app.requestDraw();
    return flows;
  }, (err) => { console.warn("migration: flows.json failed to load", err); return null; }));

  const focusId = () => listed ?? app.state.selectedCity?.id ?? null;
  const topCount = () => flows?.flows?.[0]?.count || 1;

  const layer = {
    id: "migration", z: 85, minRpx: 0,
    visible: () => !!on.migration && !!flows,
    sig: () => `${focusId() ?? ""}`,
    draw(ctx, vp, w, o) {
      if (focusId() != null) return; // the overlay draws a city's own arcs
      const home = vp.fit ? vp.s <= vp.fit * HOME_ZOOM : false;
      const arcs = layoutArcs(pickArcs(flows, { home, view: vp, pos }), pos);
      if (!o.snapshot) drawn = arcs;
      drawFlowArcs(ctx, arcs, vp.s, o.Rpx, topCount(), { alpha: o.lens ? 0.8 : 0.92 });
    },
    hit(x, y, Rpx) {
      const s = Rpx / grid.R;
      const top = focusId() != null ? drawn[0]?.top : topCount();
      let best = null, bestD = Infinity;
      for (const a of drawn) {
        const d = arcDistance(a, x, y) - (arcWidth(a.count, Rpx, top) / 2 + 3) / s;
        if (d <= 0 && d < bestD) { best = a; bestD = d; }
      }
      return best ? { kind: "flow", data: best } : null;
    },
    tooltip: (it) => arcTip(flows, it.data, byId),
    click(it, ev) {
      showArc(it.data, ev);
      return true;
    },
  };
  app.registerStaticLayer(layer);

  function showArc(f, at = null) {
    mapCard(app).show(arcCard(flows, f, byId), { at, label: `${byId.get(f.from).name} → ${byId.get(f.to).name}`, address: `flow.${f.from}-${f.to}` });
  }
  mapCard(app).resolve("flow", async (pair) => {
    await load();
    const [from, to] = pair.split("-");
    const f = flows?.flows.find((x) => x.from === from && x.to === to);
    if (!f || !byId.has(from) || !byId.has(to)) return;
    app.ui.setMapToggle("migration", true);
    showArc(f);
  });

  // A city's own arcs, with the partner named at the far end (or where the arc leaves the screen).
  let own = { id: null, arcs: [] };
  function ownArcs(id) {
    if (own.id !== id || own.flows !== flows) {
      const arcs = layoutArcs(pickArcs(flows, { selected: id, pos }), pos);
      const top = Math.max(1, ...arcs.map((a) => a.count));
      for (const a of arcs) a.top = top;
      own = { id, flows, arcs };
    }
    return own.arcs;
  }
  app.registerOverlay({
    id: "migration-city", z: 60, space: "world", snapshot: true,
    draw(ctx, cam) {
      const id = focusId();
      if (!on.migration || !flows || id == null) return;
      const arcs = ownArcs(id);
      drawn = arcs;
      if (!arcs.length) return;
      const s = cam.scale, Rpx = grid.R * s;
      drawFlowArcs(ctx, arcs, s, Rpx, arcs[0].top, { alpha: 0.95 });
      labels(ctx, cam, arcs, id);
    },
  });

  function labels(ctx, cam, arcs, id) {
    const s = cam.scale;
    const a0 = app.visibleArea();
    const inset = 26;
    const inside = (x, y) => x >= a0.x0 + inset && x <= a0.x1 - inset && y >= a0.y0 + inset && y <= a0.y1 - inset;
    ctx.save();
    ctx.setTransform(ctx.getTransform().a / s, 0, 0, ctx.getTransform().d / s, 0, 0); // css px
    ctx.font = `600 11.5px ${SANS}`;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    const placed = [];
    for (const a of arcs) {
      const partner = a.from === id ? a.to : a.from;
      const city = byId.get(partner);
      if (!city) continue;
      // The partner's end; when that is off screen, the last point of the arc still on it.
      const towards = a.from === id ? 1 : 0;
      const c = arcControl(a);
      let at = null;
      for (let k = 0; k <= 24 && !at; k++) {
        const tt = towards ? 1 - k / 24 : k / 24;
        const [x, y] = arcPoint(a, tt, c);
        const [sx, sy] = cam.toScreen(x, y);
        if (inside(sx, sy)) at = [sx, sy, k === 0];
      }
      if (!at) continue;
      const text = `${a.from === id ? "→ " : "← "}${getLang() === "en" && city.name_en ? city.name_en : city.name} ${compact(a.count)}`;
      const w = ctx.measureText(text).width + 10, h = 17;
      const x0 = Math.max(a0.x0 + 4, Math.min(a0.x1 - w - 4, at[0] - w / 2));
      const y0 = at[2] ? at[1] + grid.R * s * 0.55 + 4 : at[1] - h / 2;
      const box = [x0, y0, x0 + w, y0 + h];
      if (placed.some((p) => box[0] < p[2] && p[0] < box[2] && box[1] < p[3] && p[1] < box[3])) continue;
      placed.push(box);
      ctx.fillStyle = "rgba(16,25,35,.9)";
      ctx.strokeStyle = a.from === id ? "#f08a24" : "#3fa9f5";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.roundRect(x0, y0, w, h, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#efe4c6";
      ctx.fillText(text, x0 + 5, y0 + h / 2 + 0.5);
    }
    ctx.restore();
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-city]");
    if (b && b.closest(".mv-sec, .map-card, .cv-moves")) {
      mapCard(app).hide();
      app.selectCity(b.dataset.city, { fly: true });
      return;
    }
    const st = e.target.closest?.("[data-state-index]");
    if (st && st.closest(".mv-sec")) app.selectState({ index: +st.dataset.stateIndex }, { fly: true });
  });
  app.on("listing", (l) => {
    const next = l?.select ?? null;
    if (next !== listed) { listed = next; app.requestDraw(); }
    if (l?.layer === "migration") load();
  });
  app.on("listrow", ({ row }) => {
    if (row.place !== "pair" || !flows) return;
    const f = flows.flows.find((x) => x.from === row.from && x.to === row.to);
    if (f) showArc(f);
  });
  app.on("select", () => { if (on.migration) app.requestDraw(); });

  app.hasData("flows").then((ok) => {
    if (!ok) return;
    app.ui.addMapToggle({
      id: "migration", label: () => t("flows.toggle"), icon: "l-net_migration", title: () => t("flows.toggle_title"), default: MIGRATION_DEFAULT,
      get: () => on.migration,
      set: (v) => {
        on.migration = !!v;
        if (v) only("migration");
        if (v) load();
        app.requestDraw();
      },
    });
    registerPlaceSection({
      key: "migration", order: 20, icon: "l-net_migration", title: () => t("flows.section"),
      city: (city) => load().then((f) => citySection(f, city, app.data.cities)),
      state: (info) => load().then((f) => stateSection(f, info, app.w.raw.states)),
    });
  });

  return { load, get flows() { return flows; } };
}
