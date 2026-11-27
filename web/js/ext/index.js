// Extension loader. Each entry is a folder under web/js/ext/ whose index.js exports install(app) (sync or async).
// `app` is the API object built in main.js (also window.__app). A missing folder is fine: it is reported with
// console.info and skipped, so an extension can be left out without breaking the app. A failing install() is logged
// as an error and does not stop the others. Modules are fetched in parallel and installed in list order.
// layers/: static map layers (roads, rail, ports, forts, wonders, trade routes) and their toggles.
// `needs` lists the data files an extension cannot work without: when one is missing (app.hasData) the extension is
// not installed, so its buttons and modes never appear.
// The City View draws a city's districts and citizens: without those two files it is a frame around empty rows, and
// it would take over every click on a city. It stays off until the pipeline builds them.
const MODULES = [
  { spec: "./cityView/index.js", needs: ["cities", "nation", "districts", "citizens"] },
  { spec: "./advisors/index.js", needs: [] },
  { spec: "./layers/index.js", needs: [] },
];

export async function installExtensions(app, list = MODULES) {
  const loads = list.map(({ spec }) => import(spec).then((m) => ({ m }), (err) => ({ err })));
  const installed = [];
  for (let k = 0; k < list.length; k++) {
    const { spec, needs = [] } = list[k];
    const absent = (await Promise.all(needs.map((n) => app.hasData(n)))).flatMap((ok, i) => (ok ? [] : [needs[i]]));
    if (absent.length) {
      console.info(`extension ${spec} not installed (no ${absent.join(", ")} data)`);
      continue;
    }
    const { m, err } = await loads[k];
    if (err) {
      console.info(`extension ${spec} not loaded (${err.message || err})`);
      continue;
    }
    if (typeof m.install !== "function") {
      console.info(`extension ${spec} has no install(app); skipped`);
      continue;
    }
    try {
      await m.install(app);
      installed.push(spec);
    } catch (e) {
      console.error(`extension ${spec} failed to install`, e);
    }
  }
  app.extensions = installed;
  app.emit?.("extensions", installed);
  return installed;
}
