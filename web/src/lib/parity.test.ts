// node --experimental-strip-types web/src/lib/parity.test.ts  (after `python -m stewards.model export`)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { predict, type Model } from "./engine.ts";

const here = new URL(".", import.meta.url).pathname;
const model = JSON.parse(readFileSync(`${here}../../public/data/model.json`, "utf8")) as Model;
const probes = JSON.parse(readFileSync(`${here}parity.json`, "utf8"));
for (const p of probes) {
  const out = predict(model, { session: p.session, text: p.text, offence: p.offence });
  assert.deepEqual(out.neighbours.slice(0, 5).map((n) => n.c.id), p.neighbours, `neighbours for: ${p.text}`);
  out.neighbours.slice(0, 5).forEach((n, i) => assert.ok(Math.abs(n.sim - p.sims[i]) < 2e-3, `sim ${i} for ${p.text}`));
  out.model.forEach((v, i) => assert.ok(Math.abs(v - p.model[i]) < 5e-3, `class ${i}: ${v} vs ${p.model[i]} for ${p.text}`));
}
console.log(`parity ok: ${probes.length} probes`);
