// Map-art extension: tile improvements (expressways and national highways, railways and high-speed rail, ports,
// airports) and wonders, each as a static layer drawn into the cached map (nothing animates; an idle map draws no
// frames), with a switch in the "Map" menu.
//
// Data: infrastructure.json and wonders.json (loaded eagerly by main.js right after the first frame; app.loadData
// returns the same promise). A missing file (null) leaves its layers off and their switches out of the menu.
// Defaults: everything on (roads, rail and hubs only from the region view in: see each layer's minRpx).
import { createModel } from "./model.js";
import { makeLayers } from "./layers.js";
import { tips } from "./tips.js";
import { t } from "../../i18n.js";

const TOGGLES = [
  { id: "roads", data: "infrastructure", icon: "t-road", def: true },
  { id: "rail", data: "infrastructure", icon: "t-rail", def: true },
  { id: "hubs", data: "infrastructure", icon: "d-harbor", def: true },
  { id: "wonders", data: "wonders", icon: "w-landmark", def: true },
];
const DATA_FILES = ["infrastructure", "wonders"];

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
  for (const name of DATA_FILES) {
    if (app.data[name] !== undefined) apply(name, app.data[name]);
    else app.loadData(name).then((d) => apply(name, d), (err) => console.warn(`map layers: ${name} failed to load`, err));
  }

  // For debugging and the gallery: the model and switches.
  app.mapArt = { model, on, layers };
}
