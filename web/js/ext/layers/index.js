// Map-art extension: tile improvements (expressways and national highways, railways and high-speed rail, ports,
// airports) and wonders, each as a static layer drawn into the cached map (nothing animates; an idle map draws no
// frames), with a switch in the "Map" menu.
//
// Data: infrastructure.json and wonders.json (loaded eagerly by main.js right after the first frame; app.loadData
// returns the same promise). A missing file (null) leaves its layers off and their switches out of the menu.
// Defaults: everything on (roads, rail and hubs only from the region view in: see each layer's minRpx).
//
// layers.js and model.js can also draw military sites and trade routes. Korea has no data for either (no builder
// writes military.json or trade.json), so those layers are not registered here and have no switch.
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";

const TOGGLES = [
  { id: "roads", data: "infrastructure", label: "Roads", icon: "t-road", def: true, title: "Expressways (고속도로) and national highways (국도), from OpenStreetMap" },
  { id: "rail", data: "infrastructure", label: "Railways", icon: "t-rail", def: true, title: "Main-line railways and the high-speed lines (KTX, SRT), from OpenStreetMap" },
  { id: "hubs", data: "infrastructure", label: "Ports & airports", icon: "d-harbor", def: true, title: "Trade ports by cargo and airports by passengers" },
  { id: "wonders", data: "wonders", label: "Wonders", icon: "w-landmark", def: true, title: "Most-visited national parks, World Heritage sites and the largest universities" },
];
const DATA_FILES = ["infrastructure", "wonders"];
const LAYER_IDS = new Set(["roads", "rail", "protected", "hubs", "wonders", "plates"]);

export function install(app) {
  const model = createModel(app.w);
  const on = Object.fromEntries(TOGGLES.map((t) => [t.id, t.def]));
  const layers = makeLayers(model, on, { tips, app }).filter((l) => LAYER_IDS.has(l.id));
  for (const l of layers) app.registerStaticLayer(l);

  // A switch appears once its data file is known to exist: a layer with nothing to draw gets no switch.
  for (const t of TOGGLES) {
    app.hasData(t.data).then((ok) => ok && app.ui.addMapToggle({
      id: t.id, label: t.label, icon: t.icon, title: t.title, default: t.def,
      get: () => on[t.id],
      set: (v) => {
        on[t.id] = !!v;
        app.requestDraw();
      },
    }));
  }

  const apply = (name, data) => {
    model.setData(name, data);
    app.requestDraw();
  };
  for (const name of DATA_FILES) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
