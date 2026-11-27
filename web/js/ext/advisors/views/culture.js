// Culture advisor ("Keeper of Wonders"): the wonders of wonders.json, each family chosen by a published rule
// (the most-visited national parks, every UNESCO World Heritage site, the largest universities). The map can be
// coloured by the religion lenses when lenses.json has them.
import { esc, fin, el as mk } from "../core/util.js";
import { int, count3 } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { focusPoint } from "../core/frame.js";

const KIND = {
  natural: { label: "National parks", color: "#6aa84f" },
  landmark: { label: "World Heritage", color: "#e0b54c" },
  university: { label: "Universities", color: "#4a86d6" },
};
const RULE_TITLE = { national_park: "National parks", world_heritage: "UNESCO World Heritage sites", university: "Universities" };
const LENS_OPTIONS = [{ value: "religious", label: "Religious share" }, { value: "religion", label: "Largest religion" }];

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const won = await app.loadData("wonders");
  if (!won) {
    el.innerHTML = `<p class="adv-empty pad">wonders.json is not built, so there is nothing to show here.</p>`;
    return {};
  }
  const wonders = (won.wonders || []).map((w) => ({ ...w, key: w.id }));
  const byRule = (id) => wonders.filter((w) => w.rule === id);
  const nat = won.national || {};

  // --- headline -------------------------------------------------------------------------------------------------
  const top = el.appendChild(mk("div"));
  top.innerHTML = tiles([
    { label: "Wonders", value: int(wonders.length), sub: `${byRule("national_park").length} parks · ${byRule("world_heritage").length} heritage sites · ${byRule("university").length} universities` },
    { label: "Park visitors", value: count3(nat.park_visits), sub: `all national parks, ${nat.park_visits_year ?? ""}` },
    { label: "World Heritage", value: int(nat.world_heritage_sites ?? byRule("world_heritage").length), sub: "UNESCO sites in South Korea" },
  ]);

  // --- map colour -----------------------------------------------------------------------------------------------
  const lenses = LENS_OPTIONS.filter((o) => app.lensById?.get(o.value));
  if (lenses.length) {
    const mapRow = mk("div", "adv-sec adv-mapsec");
    el.appendChild(mapRow);
    mapPicker(ctx, mapRow, {
      value: "terrain",
      options: [{ value: "terrain", label: "Terrain", lens: () => null }, ...lenses.map((o) => ({ ...o, lens: () => o.value }))],
    });
  }

  // --- wonders --------------------------------------------------------------------------------------------------
  let wonderBars = [];
  const bubbles = ctx.bubbles("wonders", {
    rMax: 9, minR: 9, alpha: 0.28,
    tip: (b) => `<b>${esc(b.it.name)}</b><br>${esc(RULE_TITLE[b.it.rule] || b.it.kind)} #${b.it.rank} · ${esc(metricText(b.it))}`,
    onHover: (b) => { for (const w of wonderBars) w.setHot(b ? b.key : null); },
    onClick: (b) => flyTo(b.it),
  });
  const wBody = section(el, { title: "Wonders", kicker: "Each chosen by a published rule", note: "Hover a wonder to find it on the map; click to fly there. Parks are ranked by visitors and universities by enrolled students; World Heritage sites are listed in the order UNESCO inscribed them. Nothing is hand-picked." });
  let kind = "all";
  segmented(wBody, {
    label: "Kind", value: kind,
    options: [{ value: "all", label: "All" }, ...Object.entries(KIND).filter(([k]) => wonders.some((w) => w.kind === k)).map(([k, v]) => ({ value: k, label: v.label }))],
    onChange: (v) => { kind = v; drawWonders(); },
  });
  const wHost = mk("div");
  wBody.appendChild(wHost);
  function drawWonders() {
    wHost.innerHTML = "";
    wonderBars = [];
    const vis = wonders.filter((w) => kind === "all" || w.kind === kind);
    for (const rule of won.rules || []) {
      const list = vis.filter((w) => w.rule === rule.id);
      if (!list.length) continue;
      wHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">${esc(RULE_TITLE[rule.id] || rule.id)}</h4><p class="adv-note adv-rule">${esc(rule.text)}</p>`);
      const host = mk("div");
      wHost.appendChild(host);
      wonderBars.push(barList(host, {
        rank: true, compact: true, ariaLabel: RULE_TITLE[rule.id] || rule.id,
        rows: list.map((w) => ({ key: w.key, label: w.short || w.name, full: w.name, sub: w.place || w.state, value: metricValue(w), text: metricText(w), color: KIND[w.kind]?.color })),
        onHover: (r) => {
          const w = r ? wonders.find((x) => x.key === r.key) : null;
          link.hover(w ? { cells: new Set(w.cell != null ? [w.cell] : []), label: w.short || w.name } : null);
          bubbles.setHot(w ? w.key : null);
        },
        onClick: (r) => flyTo(wonders.find((x) => x.key === r.key)),
      }));
      const missing = won.unplaced?.[rule.id] || [];
      if (missing.length) wHost.insertAdjacentHTML("beforeend", `<p class="adv-note">Named in the source but not drawn: ${esc(missing.map((u) => u.name).join(", "))}.</p>`);
      const capped = won.capped?.[rule.id] || [];
      if (capped.length) wHost.insertAdjacentHTML("beforeend", `<p class="adv-note">Larger than the last one shown, but left out by the per-city cap: ${esc(capped.join(", "))}.</p>`);
    }
    bubbles.set(vis.filter((w) => fin(w.x) && fin(w.y)).map((w) => ({ key: w.key, x: w.x, y: w.y, value: 1, color: KIND[w.kind]?.color || "#ccc", it: w })), { vMax: 1 });
  }
  drawWonders();
  wBody.insertAdjacentHTML("beforeend", `<p class="adv-note">Map markers: ${Object.values(KIND).map((k) => `<i class="dot" style="background:${k.color}"></i>${esc(k.label.toLowerCase())}`).join(" · ")}.</p>`);
  function flyTo(w) {
    if (!w) return;
    focusPoint(app, w.x, w.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, won.sources || [], [
    "A park or a heritage site made of many places is drawn at one point: the one Wikidata gives it. 조선왕릉 are forty tombs; the marker stands at one of them.",
    "Universities are ranked by enrolled students at the main campus, the only size measure published for every school. Research spending is not available without a key.",
    esc(won.notes || ""),
  ].filter(Boolean)));

  return {
    onMapHover(h) {
      if (h.item?.kind === "wonder") for (const w of wonderBars) w.setHot(h.item.data?.id ?? null);
    },
    onMapClick(ev) {
      if (ev.item?.kind !== "wonder") return false;
      flyTo(wonders.find((w) => w.id === ev.item.data?.id));
      return true;
    },
  };
}

function metricValue(w) {
  const m = w.metrics || {};
  return w.rule === "university" ? m.students : w.rule === "national_park" ? m.visits : null;
}

function metricText(w) {
  const m = w.metrics || {};
  if (w.rule === "university") return fin(m.students) ? `${int(m.students)} students` : "–";
  if (w.rule === "national_park") return fin(m.visits) ? `${count3(m.visits)} visitors` : "–";
  return fin(m.whs_id) ? `World Heritage no. ${m.whs_id}` : "–";
}
