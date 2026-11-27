// Static check of the browser modules, run by `just lint`: every relative import (static or dynamic) names a file
// that exists, and every name imported from it is one that file exports. Node never loads the modules, so DOM-only
// code is fine. Run: node web/dev/imports.check.mjs
import { readFileSync, existsSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve, relative } from "node:path";
import { fileURLToPath } from "node:url";

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) { if (name !== "data") walk(p); } else if (/\.(js|mjs)$/.test(name)) files.push(p);
  }
})(WEB);

const stripComments = (s) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`\\])\/\/.*$/gm, "$1");
const exportsOf = new Map();
function exported(file) {
  let names = exportsOf.get(file);
  if (names) return names;
  names = new Set();
  const src = stripComments(readFileSync(file, "utf8"));
  for (const m of src.matchAll(/export\s+(?:async\s+)?(?:function\*?|const|let|var|class)\s+([A-Za-z_$][\w$]*)/g)) names.add(m[1]);
  for (const m of src.matchAll(/export\s*\{([^}]*)\}/g)) for (const part of m[1].split(",")) {
    const name = part.trim().split(/\s+as\s+/).pop();
    if (name) names.add(name);
  }
  if (/export\s+default\b/.test(src)) names.add("default");
  exportsOf.set(file, names);
  return names;
}

const problems = [];
for (const file of files) {
  const src = stripComments(readFileSync(file, "utf8"));
  const here = relative(WEB, file);
  const target = (spec) => (spec.startsWith(".") ? resolve(dirname(file), spec) : null);
  for (const m of src.matchAll(/import\s+(?:([A-Za-z_$][\w$]*)\s*,?\s*)?(?:\{([^}]*)\}|\*\s+as\s+[\w$]+)?\s*from\s*["']([^"']+)["']/g)) {
    const to = target(m[3]);
    if (!to) continue;
    if (!existsSync(to)) { problems.push(`${here}: imports ${m[3]}, which does not exist`); continue; }
    const have = exported(to);
    const wanted = (m[2] || "").split(",").map((p) => p.trim().split(/\s+as\s+/)[0]).filter(Boolean);
    if (m[1]) wanted.push("default");
    for (const name of wanted) if (!have.has(name)) problems.push(`${here}: imports { ${name} } from ${m[3]}, which does not export it`);
  }
  for (const m of src.matchAll(/import\(\s*["']([^"']+)["']\s*\)/g)) {
    const to = target(m[1]);
    if (to && !existsSync(to)) problems.push(`${here}: loads ${m[1]}, which does not exist`);
  }
}

if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`imports: ${files.length} modules, every relative import resolves`);
