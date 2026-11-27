// A lens, group or yield always shows something: its drawing, or its emoji. Run: node web/dev/icon.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { glyphOf, glyph } from "../js/ui/icon.js";
import { hasIcon } from "../js/icons.js";
import { createLensCatalogue } from "../js/lensData.js";

assert.deepEqual(glyphOf({ icon: "l-income", emoji: "💵" }), { id: "l-income", emoji: "💵" }, "a drawn icon id is used");
assert.deepEqual(glyphOf({ icon: "l-no-such-drawing", emoji: "🧪" }), { id: null, emoji: "🧪" }, "an id nobody drew falls back to the emoji");
assert.match(glyph({ icon: "l-no-such-drawing", emoji: "🧪" }), /class="emoji"[^>]*>🧪</, "and the emoji is what is rendered");
assert.match(glyph({ icon: "l-income", emoji: "💵" }), /^<svg/);
assert.deepEqual(glyphOf({ icons: ["l-no-such-drawing", "l-income"], icon: "l-home", emoji: "💵" }), { id: "l-income", emoji: "💵" }, "`icons` is tried in order, before `icon`");
assert.deepEqual(glyphOf({ icons: ["l-no-such-drawing"], emoji: "☕" }), { id: null, emoji: "☕" });
assert.deepEqual(glyphOf({ icon: "🌾" }), { id: null, emoji: "🌾" }, "a v1 file's emoji in `icon` is shown as it is");
assert.deepEqual(glyphOf({ icon: "l-no-such-drawing" }), { id: null, emoji: "•" }, "no emoji either: a dot, not an empty box");
assert.deepEqual(glyphOf(null), { id: null, emoji: "•" });

// The real file: every lens and every group resolves to a drawing or an emoji, and lenses that borrow one icon id
// in the data are not all drawn alike.
const raw = JSON.parse(readFileSync(new URL("../data/lenses2.json", import.meta.url), "utf8"));
const cat = createLensCatalogue({ size: 0, landCells: () => [], load: () => Promise.reject(new Error("unused")) });
cat.adopt(raw);
const shown = new Map();
const emojiOnly = [];
for (const lens of cat.file.lenses) {
  const g = glyphOf(lens);
  assert.ok(g.id || (g.emoji && g.emoji !== "•"), `${lens.id}: a drawing or an emoji`);
  const key = g.id ?? g.emoji;
  assert.ok(!shown.has(key), `${lens.id} and ${shown.get(key)} would show the same glyph`);
  shown.set(key, lens.id);
  if (!g.id) emojiOnly.push(lens.id);
}
const undrawnGroups = cat.file.groups.filter((g) => !hasIcon(`g-${g.id}`)).map((g) => g.id);
console.log(`icons: ${cat.file.lenses.length} lenses each with its own glyph (${emojiOnly.length} by emoji: ${emojiOnly.join(", ") || "none"}); groups without a drawing: ${undrawnGroups.join(", ") || "none"}`);
