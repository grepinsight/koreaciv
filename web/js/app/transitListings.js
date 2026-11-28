// Subway listings (see app/listings.js for the listing view's contract). Addresses, the value of `list=`:
//   line.<line id>          the stations of one line (transit.json lines[].id, e.g. line.capital-2)
//   stations.<origin>       every station with a figure, busiest first; <origin> is optional: a city id marks that
//                           city's stations, s<index> marks one station
//   system.<system id>      the lines of one system with their passengers in the latest year
// A line's stations follow the line (transit.json lines[].order: the trunk, then each branch from where it leaves);
// a file without that order lists them by riders.
// Nothing here touches the DOM (web/dev/transit.test.mjs runs it with plain node).
import { placeLabel, placeName } from "../place.js";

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

const stationRow = (tr, st, k, value) => ({
  place: "station", id: `s${k}`, index: k, name: st.name, name_en: st.name_en, sub: st.place, county: st.county, state: st.state, value,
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

/**
 * A line's stations in travelling order, from `order`: a list of runs, each a list of station indices from one end
 * to the other (a bare list of indices is one run). The first run is listed whole; of each later run only the
 * stations not listed yet, as a branch that starts at the listed station it leaves from (or arrives at).
 * Returns [{index, branch: null | {from, to}}] (from, to: station indices), or null when the line carries no order.
 * A loop names its first station again at the end; a station is listed once.
 */
export function lineSequence(line) {
  const o = line?.order;
  if (!Array.isArray(o) || !o.length) return null;
  const runs = Array.isArray(o[0]) ? o : [o];
  const seen = new Set();
  const out = [];
  runs.forEach((run, r) => {
    for (let i = 0; i < run.length; i++) {
      if (seen.has(run[i])) continue;
      // The stretch of unlisted stations that starts here: one branch.
      let j = i;
      while (j + 1 < run.length && !seen.has(run[j + 1])) j++;
      const junction = i > 0 ? run[i - 1] : j + 1 < run.length ? run[j + 1] : null;
      const far = i > 0 || junction == null ? run[j] : run[i];
      const branch = r === 0 ? null : { from: junction ?? run[i], to: far };
      // A stretch that joins the listed line at its far end is walked from that junction outwards.
      const stretch = i === 0 && junction != null ? run.slice(i, j + 1).reverse() : run.slice(i, j + 1);
      for (const index of stretch) {
        if (seen.has(index)) continue; // a loop passes its first station twice
        seen.add(index);
        out.push({ index, branch });
      }
      i = j;
    }
  });
  return out;
}

export function build(spec, { transit: tr }) {
  if (!tr) return null;
  if (spec.kind === "line") {
    const k = tr.lines.findIndex((l) => l.id === spec.line);
    if (k < 0) return null;
    const line = tr.lines[k];
    const row = (i) => stationRow(tr, tr.stations[i], i, ridersOnLine(tr.stations[i], k));
    const members = tr.stations.flatMap((st, i) => (st.lines.includes(k) ? [i] : []));
    const seq = lineSequence(line)?.filter((x) => tr.stations[x.index]?.lines.includes(k));
    // The order is trusted only when it names every station of the line; a partial one would drop stations.
    const along = seq && members.every((i) => seq.some((x) => x.index === i)) ? seq : null;
    const stop = (i) => placeLabel(tr.stations[i]);
    const rows = along
      ? along.map((x, n) => ({ ...row(x.index), rank: n + 1, group: x.branch ? { key: "transit.list_branch", id: `${x.branch.from}-${x.branch.to}`, from: stop(x.branch.from), to: stop(x.branch.to) } : null }))
      : ranked(members.map(row));
    const xs = members.map((i) => tr.stations[i].x), ys = members.map((i) => tr.stations[i].y);
    return {
      spec, kind: "line", ranked: false, label: placeLabel(line), text: null, rule: tr.rules?.ridership ?? null, vintage: null,
      title: "transit.list_line", kindLabel: "transit.kind_line",
      note: along ? (line.counted ? "transit.list_line_along" : "transit.list_line_along_uncounted") : line.counted ? "transit.list_line_note" : "transit.list_line_uncounted",
      noteParams: { period: tr.periods?.[tr.systems[line.system]?.period]?.label ?? "" },
      // The camera frames the stations themselves (map units), not the few hexes they stand on: 2호선's loop is
      // three hexes wide, and at a hex-sized fit the city plates lay over it.
      bounds: members.length ? { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) } : null,
      format: "riders", layer: "subway", zoom: 56, focus: { line: k }, color: line.color, rows, origin: -1,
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
        place: "line", id: line.id, name: line.name, name_en: line.name_en, sub: placeName({ name: line.operator, name_en: line.operator_en }), value: line.yearly?.at(-1) ?? null,
        list: format({ kind: "line", line: line.id }), colors: [line.color], cell: first?.cell, cells,
      };
    });
    return {
      spec, kind: "system", ranked: false, label: placeLabel(sys), text: null, rule: tr.rules?.yearly ?? null, vintage: tr.vintage?.yearly ?? null,
      title: "transit.list_system", note: "transit.list_system_note", noteParams: { year }, kindLabel: "transit.kind_system",
      format: "boardings", layer: "subway", zoom: 6, rows: ranked(rows), origin: -1,
    };
  }
  return null;
}
