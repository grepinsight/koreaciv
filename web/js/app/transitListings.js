// Subway listings (see app/listings.js for the listing view's contract). Addresses, the value of `list=`:
//   line.<line id>          the stations of one line (transit.json lines[].id, e.g. line.capital-2)
//   stations.<origin>       every station with a figure, busiest first; <origin> is optional: a city id marks that
//                           city's stations, s<index> marks one station
//   system.<system id>      the lines of one system with their passengers in the latest year
// transit.json gives no order of stations along a line, so a line's stations are listed by riders.
// Nothing here touches the DOM (web/dev/transit.test.mjs runs it with plain node).

export const DATA = ["transit"];

export function parse(p) {
  if (p[0] === "line" && p[1]) return { kind: "line", line: p[1] };
  if (p[0] === "stations") return { kind: "stations", origin: p[1] || null };
  if (p[0] === "system" && p[1]) return { kind: "system", system: p[1] };
  return null;
}

export function format(s) {
  if (s.kind === "line") return `line.${s.line}`;
  if (s.kind === "stations") return s.origin ? `stations.${s.origin}` : "stations";
  if (s.kind === "system") return `system.${s.system}`;
  return "";
}

const named = (o) => ({ ko: o.name, en: o.name_en || o.name });
const stationRow = (tr, st, k, value) => ({
  place: "station", id: `s${k}`, index: k, name: st.name, name_en: st.name_en, sub: st.place, value,
  cell: st.cell, x: st.x, y: st.y, colors: (st.lines || []).map((i) => tr.lines[i]?.color).filter(Boolean),
});
// Stations with a figure by that figure, then the ones without, by name: a missing figure is never a zero.
const ranked = (rows) => {
  const have = rows.filter((r) => r.value != null).sort((a, b) => b.value - a.value);
  const none = rows.filter((r) => r.value == null).sort((a, b) => a.name.localeCompare(b.name, "ko"));
  return [...have, ...none].map((r, i) => ({ ...r, rank: i + 1 }));
};

/** The riders a station books to one line (boardings plus alightings a day), or null when no file covers it there. */
export function ridersOnLine(st, lineIndex) {
  const row = (st.by_line || []).find((r) => r[0] === lineIndex);
  return row ? row[1] + row[2] : null;
}

export function build(spec, { transit: tr }) {
  if (!tr) return null;
  if (spec.kind === "line") {
    const k = tr.lines.findIndex((l) => l.id === spec.line);
    if (k < 0) return null;
    const line = tr.lines[k];
    const rows = ranked(tr.stations.flatMap((st, i) => (st.lines.includes(k) ? [stationRow(tr, st, i, ridersOnLine(st, k))] : [])));
    return {
      spec, kind: "line", ranked: false, label: named(line), text: null, rule: tr.rules?.ridership ?? null, vintage: null,
      title: "transit.list_line", note: line.counted ? "transit.list_line_note" : "transit.list_line_uncounted", kindLabel: "transit.kind_line",
      noteParams: { period: tr.periods?.[tr.systems[line.system]?.period]?.label ?? "" },
      format: "riders", layer: "subway", zoom: 14, focus: { line: k }, color: line.color, rows, origin: -1,
    };
  }
  if (spec.kind === "stations") {
    const o = spec.origin;
    const here = (st, i) => (o == null ? false : o[0] === "s" ? `s${i}` === o : st.cbsa === o);
    const rows = ranked(tr.stations.flatMap((st, i) => (st.riders == null ? [] : [{ ...stationRow(tr, st, i, st.riders), here: here(st, i) }])));
    return {
      spec, kind: "stations", ranked: true, label: null, text: tr.notes?.[2] ?? null, rule: tr.rules?.ridership ?? null, vintage: null,
      title: "transit.list_stations", note: "transit.list_stations_note", kindLabel: "list.kind_rank",
      format: "riders", layer: "subway", rows, origin: rows.findIndex((r) => r.here),
    };
  }
  if (spec.kind === "system") {
    const sys = tr.systems.find((s) => s.id === spec.system);
    if (!sys) return null;
    const year = tr.years?.at(-1) ?? null;
    const rows = sys.lines.map((k) => {
      const line = tr.lines[k];
      const first = tr.stations.find((st) => st.lines.includes(k));
      const cells = tr.stations.flatMap((st) => (st.lines.includes(k) ? [st.cell] : []));
      return {
        place: "line", id: line.id, name: line.name, name_en: line.name_en, sub: line.operator, value: line.yearly?.at(-1) ?? null,
        list: format({ kind: "line", line: line.id }), colors: [line.color], cell: first?.cell, cells,
      };
    });
    return {
      spec, kind: "system", ranked: false, label: named(sys), text: null, rule: tr.rules?.yearly ?? null, vintage: tr.vintage?.yearly ?? null,
      title: "transit.list_system", note: "transit.list_system_note", noteParams: { year }, kindLabel: "transit.kind_system",
      format: "boardings", layer: "subway", zoom: 6, rows: ranked(rows), origin: -1,
    };
  }
  return null;
}
