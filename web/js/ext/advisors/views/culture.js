// Culture advisor ("Keeper of Wonders"): the wonders of wonders.json, each family chosen by a published rule
// (the most-visited national parks, every UNESCO World Heritage site, the largest universities). The map can be
// coloured by the religion lenses when lenses.json has them.
import { esc, fin, el as mk } from "../core/util.js";
import { int, count3 } from "../core/fmt.js";
import { barList } from "../core/charts.js";
import { section, tiles, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { focusPoint } from "../core/frame.js";
import { tr } from "../core/words.js";

const KIND = {
  natural: { get label() { return tr("advisors.culture_national_parks"); }, color: "#6aa84f" },
  landmark: { get label() { return tr("advisors.culture_world_heritage"); }, color: "#e0b54c" },
  university: { get label() { return tr("advisors.culture_universities"); }, color: "#4a86d6" },
};
const RULE_TITLE = { get national_park() { return tr("advisors.culture_national_parks"); }, get world_heritage() { return tr("advisors.culture_unesco_world_heritage_sites"); }, get university() { return tr("advisors.culture_universities"); } };
const LENS_OPTIONS = [{ value: "religious", get label() { return tr("advisors.culture_religious_share"); } }, { value: "religion", get label() { return tr("advisors.culture_largest_religion"); } }];

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  const won = await app.loadData("wonders");
  if (!won) {
    el.innerHTML = `<p class="adv-empty pad">${tr("advisors.culture_not_built")}</p>`;
    return {};
  }
  const wonders = (won.wonders || []).map((w) => ({ ...w, key: w.id }));
  const byRule = (id) => wonders.filter((w) => w.rule === id);
  const nat = won.national || {};

  // --- headline -------------------------------------------------------------------------------------------------
  const top = el.appendChild(mk("div"));
  top.innerHTML = tiles([
    { label: tr("advisors.culture_wonders"), value: int(wonders.length), sub: tr("advisors.culture_parks_heritage_sites_universities", { parks: byRule("national_park").length, heritage: byRule("world_heritage").length, universities: byRule("university").length }) },
    { label: tr("advisors.culture_park_visitors"), value: count3(nat.park_visits), sub: tr("advisors.culture_all_national_parks", { park_visits_year: nat.park_visits_year ?? "" }) },
    { label: tr("advisors.culture_world_heritage"), value: int(nat.world_heritage_sites ?? byRule("world_heritage").length), sub: tr("advisors.culture_unesco_sites_in_south") },
  ]);

  // --- map colour -----------------------------------------------------------------------------------------------
  const lenses = LENS_OPTIONS.filter((o) => app.lensById?.get(o.value));
  if (lenses.length) {
    const mapRow = mk("div", "adv-sec adv-mapsec");
    el.appendChild(mapRow);
    mapPicker(ctx, mapRow, {
      value: "terrain",
      options: [{ value: "terrain", label: tr("advisors.culture_terrain"), lens: () => null }, ...lenses.map((o) => ({ ...o, lens: () => o.value }))],
    });
  }

  // --- wonders --------------------------------------------------------------------------------------------------
  let wonderBars = [];
  const bubbles = ctx.bubbles("wonders", {
    rMax: 9, minR: 9, alpha: 0.28,
    tip: (b) => `<b>${esc(b.it.name)}</b><br>${esc(RULE_TITLE[b.it.rule] || b.it.kind)} #${b.it.rank}, ${esc(metricText(b.it))}`,
    onHover: (b) => { for (const w of wonderBars) w.setHot(b ? b.key : null); },
    onClick: (b) => flyTo(b.it),
  });
  const wBody = section(el, { title: tr("advisors.culture_wonders"), kicker: tr("advisors.culture_each_chosen_by_a"), note: tr("advisors.culture_hover_a_wonder_to") });
  let kind = "all";
  segmented(wBody, {
    label: tr("advisors.culture_kind"), value: kind,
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
      if (missing.length) wHost.insertAdjacentHTML("beforeend", `<p class="adv-note">${tr("advisors.culture_missing", { list: esc(missing.map((u) => u.name).join(", ")) })}</p>`);
      const capped = won.capped?.[rule.id] || [];
      if (capped.length) wHost.insertAdjacentHTML("beforeend", `<p class="adv-note">${tr("advisors.culture_capped", { list: esc(capped.join(", ")) })}</p>`);
    }
    bubbles.set(vis.filter((w) => fin(w.x) && fin(w.y)).map((w) => ({ key: w.key, x: w.x, y: w.y, value: 1, color: KIND[w.kind]?.color || "#ccc", it: w })), { vMax: 1 });
  }
  drawWonders();
  wBody.insertAdjacentHTML("beforeend", `<p class="adv-note">${tr("advisors.culture_markers", { list: Object.values(KIND).map((k) => `<i class="dot" style="background:${k.color}"></i>${esc(k.label.toLowerCase())}`).join(", ") })}</p>`);
  function flyTo(w) {
    if (!w) return;
    focusPoint(app, w.x, w.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3.2)));
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, won.sources || [], [
    tr("advisors.culture_a_park_or_a"),
    tr("advisors.culture_universities_are_ranked_by"),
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
  if (w.rule === "university") return fin(m.students) ? tr("advisors.n_students", { n: int(m.students) }) : "–";
  if (w.rule === "national_park") return fin(m.visits) ? tr("advisors.n_visitors", { n: count3(m.visits) }) : "–";
  return fin(m.whs_id) ? tr("advisors.culture_world_heritage_no", { whs_id: m.whs_id }) : "–";
}
