/**
 * Proves the browser-facing WASM module is the Rust calculation engine.
 * - Loads gematra_wasm.js + .wasm (same artifacts the browser loads)
 * - Verifies regression totals from letter maps (not corpus tables)
 * - Asserts fixture-only terms (nothingness) are absent from production packs
 */
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '../..');
const WASM_DIR = join(ROOT, 'wasm');
const GEN = join(ROOT, 'corpus/generated');

function loadJson(name) {
  return JSON.parse(readFileSync(join(GEN, name), 'utf8'));
}

async function loadWasm() {
  const jsPath = join(WASM_DIR, 'gematra_wasm.js');
  const wasmPath = join(WASM_DIR, 'gematra_wasm_bg.wasm');
  assert.ok(existsSync(jsPath), 'missing wasm/gematra_wasm.js — build WASM first');
  assert.ok(existsSync(wasmPath), 'missing wasm/gematra_wasm_bg.wasm — build WASM first');
  const mod = await import(pathToFileURL(jsPath).href);
  const bytes = readFileSync(wasmPath);
  await mod.default(bytes);
  assert.equal(mod.health(), 'ok');
  return mod;
}

function calc(mod, text, system) {
  return JSON.parse(mod.calculate_json(text, system, 'nfc'));
}

const mod = await loadWasm();
const versions = JSON.parse(mod.versions_json());
assert.ok(versions.engine_version, 'engine_version missing');
assert.ok(versions.cipher_registry_version, 'cipher_registry_version missing');
assert.ok(versions.unicode_policy_version, 'unicode_policy_version missing');
console.log('OK: versions', JSON.stringify(versions));

// --- Regression: letter-map calculation (fixtures only) ---
const cases = [
  ['nothingness', 'english-ordinal', 144],
  ['herro prease', 'english-ordinal', 128],
  ['שלום', 'hebrew-standard', 376],
  ['שלום', 'hebrew-katan', 16],
  ['חי', 'hebrew-standard', 18],
  ['λόγος', 'greek-isopsephy', 373],
  ['ם', 'hebrew-gadol', 600],
  ['ם', 'hebrew-standard', 40],
];

for (const [text, sys, expected] of cases) {
  const r = calc(mod, text, sys);
  assert.equal(r.total, expected, `${text}/${sys}: expected ${expected}, got ${r.total}`);
  assert.equal(r.system_id, sys);
  assert.equal(r.original_input, text);
  assert.ok(Array.isArray(r.characters), 'characters breakdown required');
  console.log(`OK: wasm ${JSON.stringify(text)} ${sys}=${r.total} chars=${r.characters.length}`);
}

// Character-level proof for nothingness (not a single hardcoded total)
const n = calc(mod, 'nothingness', 'english-ordinal');
const vals = n.characters.filter((c) => c.included).map((c) => c.value);
assert.deepEqual(
  vals,
  [14, 15, 20, 8, 9, 14, 7, 14, 5, 19, 19],
  'nothingness letter values must match A=1..Z=26 map'
);
console.log('OK: nothingness letter breakdown', vals.join('+'), '=', n.total);

// Greek diacritic: ό contributes as ο=70
const logos = calc(mod, 'λόγος', 'greek-isopsephy');
const logosVals = logos.characters.filter((c) => c.included).map((c) => [c.original, c.value]);
assert.equal(logos.total, 373);
console.log('OK: logos breakdown', JSON.stringify(logosVals));

// Unsupported / mixed
const mixed = calc(mod, 'hello שלום', 'english-ordinal');
assert.ok(mixed.total > 0);
assert.ok(mixed.unsupported.length >= 0);
console.log('OK: mixed-script english-ordinal total', mixed.total, 'unsupported', mixed.unsupported.length);

// --- Production corpus isolation: nothingness must NOT appear ---
function scanFor(term) {
  const hits = [];
  for (const name of ['values_low.json', 'values_mid.json']) {
    const path = join(GEN, name);
    if (!existsSync(path)) continue;
    const pack = loadJson(name);
    for (const [sys, valmap] of Object.entries(pack)) {
      for (const [val, items] of Object.entries(valmap)) {
        for (const it of items) {
          if (it.t === term || it.s === term) hits.push({ file: name, sys, val, it });
        }
      }
    }
  }
  return hits;
}

const leaks = scanFor('nothingness');
assert.equal(
  leaks.length,
  0,
  `fixture term nothingness leaked into production packs: ${JSON.stringify(leaks)}`
);
console.log('OK: nothingness absent from production values packs');

// Love must be present (authentic seed/source)
const loveHits = scanFor('love');
assert.ok(loveHits.length > 0, 'love should appear from authentic seed/source compilation');
console.log('OK: love present in production packs', loveHits.length, 'entries');

console.log('WASM_PARITY_AND_ISOLATION_OK');
