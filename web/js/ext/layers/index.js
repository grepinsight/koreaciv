// Map-art extension: tile improvements (expressways and national highways, railways and high-speed rail, ports,
// airports) and wonders, each as a static layer drawn into the cached map (nothing animates; an idle map draws no
// frames), with a switch in the "Map" menu.
//
// Data: wonders.json (loaded by main.js right after the first frame) and infrastructure.json, which is fetched the
// first time the map is zoomed in to FETCH_RPX: its layers draw from the region view in (each layer's minRpx), so
// the national view never needs it. A missing file (null) leaves its layers off and their switches out of the menu.
// Defaults: everything on (roads, rail and hubs only from the region view in: see each layer's minRpx).
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";
import { installTransit } from "../transit/index.js";
import { installFlows } from "../flows/index.js";
import { installPanelSections } from "../../app/placeSections.js";
import { t } from "../../i18n.js";

const CSS_HREF = new URL("../../../css/moves.css", import.meta.url).href;
function injectCss() {
  if (document.getElementById("moves-css")) return;
  const l = document.createElement("link");
  l.id = "moves-css";
  l.rel = "stylesheet";
  l.href = CSS_HREF;
  document.head.appendChild(l);
}

const TOGGLES = [
  { id: "roads", data: "infrastructure", icon: "t-road", def: true },
  { id: "rail", data: "infrastructure", icon: "t-rail", def: true },
  { id: "hubs", data: "infrastructure", icon: "d-harbor", def: true },
  { id: "wonders", data: "wonders", icon: "w-landmark", def: true },
];
const DATA_FILES = ["infrastructure", "wonders"];
const FETCH_RPX = 6; // hex radius in px; the first infrastructure layer draws at 10

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((x) => [x.id, x.def]));
  const layers = makeLayers(model, on, { tips, app });
  for (const l of layers) app.registerStaticLayer(l);

  // A switch appears once its data file is known to exist: a layer with nothing to draw gets no switch.
  for (const x of TOGGLES) {
    app.hasData(x.data).then((ok) => ok && app.ui.addMapToggle({
      id: x.id, label: () => t(`layers.${x.id}`), icon: x.icon, title: () => t(`layers.${x.id}_title`), default: x.def,
      get: () => on[x.id],
      set: (v) => {
        on[x.id] = !!v;
        app.requestDraw();
      },
    }));
  }

  const apply = (name, data) => {
    model.setData(name, data);
    app.requestDraw();
  };
  const fetched = new Set();
  const fetchData = (name) => {
    if (fetched.has(name)) return;
    fetched.add(name);
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  };
  fetchData("wonders");
  const whenZoomed = () => { if (app.w.grid.R * app.cam.scale >= FETCH_RPX || app.cam.flight) fetchData("infrastructure"); };
  app.on("camera", whenZoomed);
  whenZoomed();

  // The subway and the migration arcs: their own files, switches, tooltips and panel sections. Both start off: at
  // the home view the subway is a knot in 수도권 and the arcs cover the map they explain, so each is a choice.
  // One of the two at a time: both are heavy linework that converges on 서울, and drawn together neither reads
  // (the capital region becomes a knot of lines under arcs). Switching one on switches the other off and says so.
  const LABEL = { subway: "transit.toggle", migration: "flows.toggle" };
  const only = (id) => {
    const other = id === "subway" ? "migration" : "subway";
    if (!on[other]) return;
    app.ui.setMapToggle(other, false);
    app.ui.toast(t("layers.one_at_a_time", { on: t(LABEL[id]), off: t(LABEL[other]) }), 3200);
  };
  injectCss();
  const transit = installTransit(app, { on, only, onData: (d) => apply("transit", d) });
  const flows = installFlows(app, { on, only });
  installPanelSections(app);

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers, transit, flows };
}
