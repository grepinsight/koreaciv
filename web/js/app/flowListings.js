// Migration listings (see app/listings.js for the listing view's contract). Addresses, the value of `list=`:
//   moves.to.<city id>          where the people who left a city went, every partner the file links it with
//   moves.from.<city id>        where its arrivals came from
//   migration.rate.<origin>     every city by net migration per 1,000 residents (<origin> optional: a city id)
//   migration.net.<origin>      the same cities by net migration in people
//   flows.count / flows.net     the pairs of cities in flows.json, by people moved or by the difference
// Nothing here touches the DOM (web/dev/flows.test.mjs runs it with plain node).
import { cityPartners } from "../ext/flows/model.js";

export const DATA = ["flows"];

export function parse(p) {
  if (p[0] === "moves" && (p[1] === "to" || p[1] === "from") && p[2]) return { kind: "moves", dir: p[1], city: p[2] };
  if (p[0] === "migration" && (p[1] === "rate" || p[1] === "net")) return { kind: "migration", by: p[1], origin: p[2] || null };
  if (p[0] === "flows" && (p[1] === "count" || p[1] === "net" || !p[1])) return { kind: "flows", by: p[1] || "count" };
  return null;
}

export function format(s) {
  if (s.kind === "moves") return `moves.${s.dir}.${s.city}`;
  if (s.kind === "migration") return ["migration", s.by, ...(s.origin ? [s.origin] : [])].join(".");
  if (s.kind === "flows") return `flows.${s.by}`;
  return "";
}

const cityRow = (c) => ({ place: "city", id: c.id, name: c.name, name_en: c.name_en, sub: c.full, cell: c.cell, footprint: c.footprint });
const number = (rows) => rows.map((r, i) => ({ ...r, rank: i + 1 }));
const named = (o) => ({ ko: o.name, en: o.name_en || o.name });

export function build(spec, { flows, cities }) {
  if (!flows) return null;
  const byId = new Map((cities || []).map((c) => [c.id, c]));
  const year = flows.year;
  const common = { spec, text: flows.rules?.caveat ?? null, vintage: flows.vintage?.flows ?? null, layer: "migration", noteParams: { year } };
  if (spec.kind === "moves") {
    const city = byId.get(spec.city);
    if (!city || !flows.cities?.[spec.city]) return null;
    const out = spec.dir === "to";
    const rows = cityPartners(flows, spec.city).filter((p) => byId.has(p.id))
      .map((p) => ({ ...cityRow(byId.get(p.id)), value: out ? p.out : p.in, back: out ? p.in : p.out }))
      .filter((r) => r.value > 0)
      .sort((a, b) => b.value - a.value);
    if (!rows.length) return null;
    return {
      ...common, kind: "moves", ranked: false, label: named(city), title: out ? "flows.list_to" : "flows.list_from",
      note: out ? "flows.list_to_note" : "flows.list_from_note", kindLabel: "flows.kind_partners", format: "movers",
      backKey: out ? "flows.came_back" : "flows.went_back", select: spec.city, zoom: 5, rows: number(rows), origin: -1,
      sorts: [{ spec: format({ ...spec, dir: "to" }), label: "flows.tab_to", on: out }, { spec: format({ ...spec, dir: "from" }), label: "flows.tab_from", on: !out }],
    };
  }
  if (spec.kind === "migration") {
    const rate = spec.by === "rate";
    const rows = (cities || []).filter((c) => flows.cities?.[c.id])
      .map((c) => ({ ...cityRow(c), value: rate ? flows.cities[c.id].net_rate : flows.cities[c.id].net, here: c.id === spec.origin }))
      .sort((a, b) => b.value - a.value);
    if (!rows.length) return null;
    return {
      ...common, kind: "migration", ranked: true, label: null, title: rate ? "flows.list_rate" : "flows.list_net",
      note: rate ? "flows.list_rate_note" : "flows.list_net_note", kindLabel: "list.kind_rank", format: rate ? "netrate" : "netcount",
      rule: flows.rules?.city ?? null, rows: number(rows), origin: rows.findIndex((r) => r.here),
      sorts: [{ spec: format({ ...spec, by: "rate" }), label: "flows.sort_rate", on: rate }, { spec: format({ ...spec, by: "net" }), label: "flows.sort_net", on: !rate }],
    };
  }
  if (spec.kind === "flows") {
    const net = spec.by === "net";
    const rows = (flows.flows || []).filter((f) => byId.has(f.from) && byId.has(f.to)).map((f) => {
      const a = byId.get(f.from), b = byId.get(f.to);
      return {
        place: "pair", id: `${f.from}-${f.to}`, from: f.from, to: f.to, name: `${a.name} → ${b.name}`,
        name_en: a.name_en && b.name_en ? `${a.name_en} → ${b.name_en}` : null, value: net ? f.net : f.count, back: net ? null : f.back,
        cities: [f.from, f.to], cells: [a.cell, b.cell],
      };
    }).sort((p, q) => q.value - p.value);
    if (!rows.length) return null;
    return {
      ...common, kind: "flows", ranked: true, label: null, title: "flows.list_pairs", note: net ? "flows.list_pairs_net_note" : "flows.list_pairs_note",
      kindLabel: "flows.kind_pairs", format: net ? "netcount" : "movers", backKey: "flows.came_back", rule: flows.rules?.flows ?? null,
      rows: number(rows), origin: -1,
      sorts: [{ spec: "flows.count", label: "flows.sort_count", on: !net }, { spec: "flows.net", label: "flows.sort_pair_net", on: net }],
    };
  }
  return null;
}
