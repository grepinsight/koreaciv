// The migration layer: arcs between cities from flows.json, a switch in the Map menu, a tooltip and a card per arc,
// and the migration section of city and 시도 panels.
//
// Which arcs are on the map (model.js pickArcs):
//   * a selected city (or the city a "where people went" listing is about): its own arcs, drawn per frame as an
//     overlay so they lie above the City View's dimming, with each partner named;
//   * the whole-country view: the largest pairs (flows.home_rank), in the cached static map, except the pairs inside
//     the capital region: at that scale they are a knot under the city plates, so one mark above the plates says
//     what they add up to (서울 to 경기 and 인천, from the 시도 matrix) and the arcs wait for a closer view;
//   * zoomed in: the pairs with both ends inside the rendered view, the largest first.
// flows.json (about 115 kB) is fetched when the switch is first on, a place's panel opens, or a listing needs it.
import { pickArcs, layoutArcs, arcDistance, arcWidth, arcControl, arcPoint, ringStory, HOME_ZOOM } from "./model.js";
import { drawFlowArcs, FLOW_COLORS } from "../../render/art/flows.js";
import { arcTip, arcCard, citySection, stateSection } from "./panel.js";
import { registerPlaceSection } from "../../app/placeSections.js";
import { mapCard } from "../../ui/mapCard.js";
import { compact, int, esc } from "../../format.js";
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
    syncLegend();
    return flows;
  }, (err) => { console.warn("migration: flows.json failed to load", err); return null; }));

  const focusId = () => listed ?? app.state.selectedCity?.id ?? null;
  const topCount = () => flows?.flows?.[0]?.count || 1;

  // The whole-country headline (model.js ringStory) with what drawing it needs: the cities of its 시도, the city the
  // mark stands on (the largest of the losing 시도) and how far the others lie from it.
  const states = app.w.raw.states;
  const fipsOf = new Map(states.map((st) => [st.abbr, st.fips]));
  let ring; // undefined until asked for, then {story, cities: Set, hub: [x, y], r} or null
  function ringOf() {
    if (ring !== undefined || !flows) return ring ?? null;
    const story = ringStory(flows);
    ring = null;
    if (!story) return null;
    const codes = new Set([story.from, ...story.to]);
    const members = app.data.cities.filter((c) => pos.has(c.id) && (c.states || []).length && c.states.every((a) => codes.has(fipsOf.get(a))));
    const hubCity = members.filter((c) => c.states.every((a) => fipsOf.get(a) === story.from)).sort((a, b) => (b.population || 0) - (a.population || 0))[0];
    if (!hubCity) return null;
    const hub = pos.get(hubCity.id);
    // The mark's circle reaches the furthest city that has a summarised arc, not the far corners of the 시도.
    const linked = new Set((flows.flows || []).filter((f) => f.rank <= flows.home_rank).flatMap((f) => [f.from, f.to]));
    const r = Math.max(grid.R * 2, ...members.filter((c) => linked.has(c.id)).map((c) => Math.hypot(pos.get(c.id)[0] - hub[0], pos.get(c.id)[1] - hub[1]))) + grid.R;
    ring = { story, cities: new Set(members.map((c) => c.id)), hub, r };
    return ring;
  }
  const isHome = (scale = app.cam.scale) => scale <= app.cam.fitScale * HOME_ZOOM;
  const stateName = (code) => {
    const st = states.find((x) => x.fips === code);
    return getLang() === "en" ? st?.name_en || st?.abbr || code : st?.abbr || code;
  };
  const ringNames = (story) => ({ from: stateName(story.from), to: story.to.map(stateName).join(", ") });

  const layer = {
    id: "migration", z: 85, minRpx: 0,
    visible: () => !!on.migration && !!flows,
    sig: () => `${focusId() ?? ""}`,
    draw(ctx, vp, w, o) {
      if (focusId() != null) return; // the overlay draws a city's own arcs
      // The share image is drawn for its own camera: it shows the set the screen shows.
      const home = o.snapshot ? isHome() : vp.fit ? vp.s <= vp.fit * HOME_ZOOM : false;
      const arcs = layoutArcs(pickArcs(flows, { home, view: vp, pos, summarised: home ? ringOf()?.cities : null }), pos);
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

  // The whole-country mark, above the city plates: a circle round the capital region and a plate that says what
  // its arcs add up to (the legend carries the full sentence).
  app.registerOverlay({
    id: "migration-ring", z: 110, space: "screen", snapshot: true,
    draw(ctx, cam) {
      const live = cam === app.cam; // otherwise the share image's camera
      if (!on.migration || !flows || focusId() != null || !isHome()) return;
      const rg = ringOf();
      if (!rg) return;
      const [cx, cy] = cam.toScreen(rg.hub[0], rg.hub[1]);
      const r = rg.r * cam.scale;
      ctx.save();
      ctx.lineWidth = 1.6;
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = "rgba(247,244,238,.85)";
      ctx.shadowColor = "rgba(0,0,0,.7)";
      ctx.shadowBlur = 3;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      const n = ringNames(rg.story);
      const head = `${n.from} → ${n.to}`, body = t("flows.ring_chip", { net: compact(rg.story.net), year: flows.year });
      ctx.font = `700 12px ${SANS}`;
      const wHead = ctx.measureText(head).width;
      ctx.font = `600 11.5px ${SANS}`;
      const w = Math.max(wHead, ctx.measureText(body).width) + 18, h = 38;
      const a = live ? app.visibleArea() : { x0: 0, y0: 0, x1: cam.w, y1: cam.h };
      // Below the top bar, and below the starting points where they lie across the top (narrow screens).
      const strip = live ? document.getElementById("start") : null;
      const sr = strip && !strip.hidden ? strip.getBoundingClientRect() : null;
      const top = Math.max(a.y0, sr && sr.width > cam.w * 0.8 ? sr.bottom : 0) + 6;
      // West of the circle, over the sea; where the screen has no room there (a phone), above it, over the land
      // north of the border, which carries no figures.
      const west = cx - r - 26 - w >= a.x0 + 6;
      const x0 = west ? cx - r - 26 - w : Math.max(a.x0 + 6, Math.min(a.x1 - w - 6, cx - w / 2));
      const y0 = Math.max(top, west ? cy - h / 2 - r * 0.5 : cy - r - h - 8);
      {
        if (west) {
          ctx.strokeStyle = "rgba(247,244,238,.85)";
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.moveTo(x0 + w, y0 + h / 2);
          ctx.lineTo(cx - r * Math.cos(0.35), cy - r * Math.sin(0.35));
          ctx.stroke();
        }
        ctx.shadowBlur = 6;
        ctx.fillStyle = "rgba(16,25,35,.94)";
        ctx.strokeStyle = FLOW_COLORS.leave;
        ctx.beginPath();
        ctx.roundRect(x0, y0, w, h, 5);
        ctx.fill();
        ctx.shadowBlur = 0;
        ctx.stroke();
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "#efe4c6";
        ctx.font = `700 12px ${SANS}`;
        ctx.fillText(head, x0 + 9, y0 + 12.5);
        ctx.fillStyle = "#f5b56a";
        ctx.font = `600 11.5px ${SANS}`;
        ctx.fillText(body, x0 + 9, y0 + 27);
      }
      ctx.restore();
    },
  });

  // The legend: what an arc's width, colours and head mean, and at the whole-country view the sentence the mark
  // stands for. It sits in the lens area above the lens legend, so the two stack and never overlap.
  const legend = document.createElement("details");
  legend.className = "panel flow-legend";
  legend.open = !app.isMobile();
  legend.hidden = true;
  document.getElementById("lens-area")?.prepend(legend);
  const sw = (kind) => {
    const { leave, arrive, even } = FLOW_COLORS;
    if (kind === "dir") return `<svg viewBox="0 0 64 14" width="64" height="14" aria-hidden="true"><defs><linearGradient id="fl-g"><stop offset=".1" stop-color="${leave}"/><stop offset=".5" stop-color="${even}"/><stop offset=".9" stop-color="${arrive}"/></linearGradient></defs>
      <path d="M2 6 L50 3.5 L50 0.5 L62 7 L50 13.5 L50 10.5 L2 8 Z" fill="url(#fl-g)" stroke="rgba(16,12,8,.7)" stroke-width=".8"/></svg>`;
    if (kind === "width") return `<svg viewBox="0 0 64 14" width="64" height="14" aria-hidden="true"><rect x="2" y="6" width="26" height="2" rx="1" fill="${even}"/><rect x="34" y="3" width="28" height="8" rx="2" fill="${even}"/></svg>`;
    return `<svg viewBox="0 0 64 14" width="64" height="14" aria-hidden="true"><rect x="2" y="4" width="60" height="6" rx="2" fill="${even}" stroke="rgba(16,12,8,.7)" stroke-width=".8"/></svg>`;
  };
  let legendSig = "";
  function syncLegend() {
    const show = !!on.migration && !!flows && !app.mode;
    legend.hidden = !show;
    if (!show) return;
    const rg = isHome() && focusId() == null ? ringOf() : null;
    const sig = `${getLang()}|${rg ? 1 : 0}`;
    if (sig === legendSig) return;
    legendSig = sig;
    const n = rg ? ringNames(rg.story) : null;
    legend.innerHTML = `<summary>${esc(t("flows.legend_title", { year: flows.year }))}</summary>
      ${rg ? `<p class="fl-ring">${esc(t("flows.legend_ring", { ...n, out: int(rg.story.out), back: int(rg.story.in), net: int(rg.story.net) }))}</p>` : ""}
      <ul class="fl-keys"><li>${sw("dir")}<span>${esc(t("flows.legend_dir"))}</span></li>
        <li>${sw("width")}<span>${esc(t("flows.legend_width"))}</span></li>
        <li>${sw("even")}<span>${esc(t("flows.legend_even"))}</span></li></ul>`;
  }
  app.on("camera", syncLegend);
  app.on("mode", syncLegend);
  app.on("lang", syncLegend);
  app.on("select", syncLegend);
  app.on("listing", () => queueMicrotask(syncLegend));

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
        syncLegend();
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
