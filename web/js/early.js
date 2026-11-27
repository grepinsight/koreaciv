// The three files the first frame is drawn from start downloading here, while the browser is still fetching the
// modules of js/main.js (which then picks these requests up: fetchJSON in main.js). This file imports nothing, so it
// runs as soon as the page is parsed. <link rel="preload" as="fetch"> did the same job in Chrome, but WebKit does
// not hand a preloaded response to fetch(): Safari downloaded world.json, cities.json and lenses2.json twice.
window.__early = Object.fromEntries(["world.json", "cities.json", "lenses2.json"].map((path) => [path, fetch(`data/${path}`)]));
// A failure belongs to whoever asks for the file; unclaimed, it must not surface as an unhandled rejection.
for (const p of Object.values(window.__early)) p.catch(() => {});
