// The subway layer: lines and stations from transit.json as two static layers (drawn into the cached map), a switch
// in the Map menu, hover tooltips, a card on click or tap, and the subway section of city and 시도 panels.
//
// transit.json (about 350 kB) is fetched the first time something needs it: the map zoomed in to where the lines
// draw while the switch is on, a place's panel opening, or a subway listing.
//
//   installTransit(app, {on, onData, only}) → {load()}   on: the map-art switches (on.subway is written here);
//                                                   only(id): called when this layer is switched on (layers/index.js);
//                                                   onData(transit) hands the file to the map-art model, which
//                                                   leaves the covered railway links out while the subway is on
import { prepareTransit, hitStation, hitLine, LINES_MIN_RPX, STATIONS_MIN_RPX } from "./model.js";
import { prepareTransitArt, drawTransitLines, drawTransitStations, lineWidth } from "../../render/art/transit.js";
import { stationTip, stationCard, lineTip, lineCard, placeSection, lineName } from "./panel.js";
import { registerPlaceSection } from "../../app/placeSections.js";
import { mapCard } from "../../ui/mapCard.js";
import { t, getLang } from "../../i18n.js";
import { placeName } from "../../place.js";

/** Off until asked for: see the note on defaults in ext/layers/index.js. */
export const SUBWAY_DEFAULT = false;

export function installTransit(app, { on, onData, only = () => {} }) {
  let model = null;
  let focus = null; // a line index a listing brings out
  let loading = null;
  on.subway = SUBWAY_DEFAULT;

  const load = () => (loading ??= app.loadData("transit").then((data) => {
    if (!data) return null;
    model = prepareTransit(data);
    prepareTransitArt(model);
    onData?.(data);
    app.requestDraw();
    return data;
  }, (err) => { console.warn("subway: transit.json failed to load", err); return null; }));

  const grid = app.w.grid;
  const lens = (o) => (o.lens ? 0.85 : 1);
  const lines = {
    id: "subway", z: 62, minRpx: LINES_MIN_RPX,
    visible: () => !!on.subway && !!model,
    sig: () => `${focus ?? ""}`,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lens(o);
      drawTransitLines(ctx, model, vp, o, { focus });
    },
    hit(x, y, Rpx) {
      const ln = hitLine(model, x, y, (lineWidth(Rpx) / 2 + 4) / (Rpx / grid.R));
      return ln ? { kind: "line", data: ln.line, k: ln.k } : null;
    },
    tooltip: (it) => lineTip(model.data, it.data),
    click(it, ev) {
      showLine(it.data, ev);
      return true;
    },
  };
  const stations = {
    id: "stations", z: 63, minRpx: STATIONS_MIN_RPX,
    visible: () => !!on.subway && !!model,
    sig: () => `${focus ?? ""}|${getLang()}`,
    draw(ctx, vp, w, o) {
      ctx.globalAlpha = lens(o);
      drawTransitStations(ctx, model, vp, o, { focus });
    },
    hit(x, y, Rpx) {
      const it = hitStation(model, x, y, Rpx, Rpx / grid.R);
      return it ? { kind: "station", data: it.st, k: it.k } : null;
    },
    tooltip: (it) => stationTip(model.data, it.data),
    click(it, ev) {
      showStation(it.k, ev);
      return true;
    },
  };
  app.registerStaticLayer(lines);
  app.registerStaticLayer(stations);

  function showStation(k, at = null) {
    const st = model?.data.stations[k];
    if (st) mapCard(app).show(stationCard(model.data, st, k), { at, label: placeName(st), address: `station.s${k}` });
  }
  function showLine(line, at = null) {
    mapCard(app).show(lineCard(model.data, line), { at, label: lineName(line), address: `line.${line.id}` });
  }
  const onScreen = (x, y) => {
    const a = app.visibleArea(), [sx, sy] = app.cam.toScreen(x, y);
    return sx >= a.x0 + 30 && sx <= a.x1 - 30 && sy >= a.y0 + 30 && sy <= a.y1 - 30;
  };
  // A station named in a panel, a listing or a link: switch the layer on, go there, open its card. A link carries
  // its own camera, so a station already drawn on screen is not flown to.
  async function goStation(k, { fly = true } = {}) {
    await load();
    const st = model?.data.stations[k];
    if (!st) return;
    app.ui.setMapToggle("subway", true);
    const drawn = grid.R * app.cam.scale >= STATIONS_MIN_RPX;
    if (fly || !drawn || !onScreen(st.x, st.y)) app.flyTo(st.x, st.y, Math.max(app.cam.scale, (STATIONS_MIN_RPX * 2.6) / grid.R));
    showStation(k);
  }
  mapCard(app).resolve("station", (rest) => (/^s\d+$/.test(rest) ? goStation(+rest.slice(1), { fly: false }) : null));
  mapCard(app).resolve("line", async (id) => {
    await load();
    const line = model?.data.lines.find((l) => l.id === id);
    if (!line) return;
    app.ui.setMapToggle("subway", true);
    showLine(line);
  });
  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-station]");
    if (b) goStation(+b.dataset.station);
  });
  app.on("listrow", ({ row }) => { if (row.place === "station") showStation(row.index); });
  app.on("listing", (l) => {
    const next = l?.focus?.line ?? null;
    if (next !== focus) { focus = next; app.requestDraw(); }
  });

  app.hasData("transit").then((ok) => {
    if (!ok) return;
    app.ui.addMapToggle({
      id: "subway", label: () => t("transit.toggle"), icon: "l-subway_distance", title: () => t("transit.toggle_title"), default: SUBWAY_DEFAULT,
      get: () => on.subway,
      set: (v) => {
        on.subway = !!v;
        if (v) only("subway");
        if (v) whenZoomed();
        app.requestDraw();
      },
    });
    const section = (sum, origin) => load().then((tr) => placeSection(tr, sum(tr), { origin, sources: app.data.sources }));
    registerPlaceSection({
      key: "subway", order: 10, icon: "l-subway_distance", title: () => t("transit.section"),
      city: (city) => section((tr) => tr?.summary?.cities?.[city.id], city.id),
      state: (info) => section((tr) => tr?.summary?.states?.[info.abbr], null),
    });
  });

  // The lines draw from LINES_MIN_RPX in: fetch a little before the zoom gets there, or when a flight is under way.
  function whenZoomed() {
    if (on.subway && !loading && (grid.R * app.cam.scale >= LINES_MIN_RPX * 0.6 || app.cam.flight)) load();
  }
  app.on("camera", whenZoomed);
  whenZoomed();

  return { load, get model() { return model; } };
}
