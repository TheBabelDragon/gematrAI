/**
 * Simulates the browser calculation path:
 *   app.js → engine-adapter.initEngine → WASM calculate_all_json
 * and asserts systems.js cannot silently supply authoritative totals.
 */
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '../..');
const WASM_DIR = join(ROOT, 'wasm');

async function loadWasm() {
  const jsPath = join(WASM_DIR, 'gematra_wasm.js');
  const wasmPath = join(WASM_DIR, 'gematra_wasm_bg.wasm');
  assert.ok(existsSync(jsPath), 'wasm/gematra_wasm.js missing');
  assert.ok(existsSync(wasmPath), 'wasm/gematra_wasm_bg.wasm missing');
  const mod = await import(pathToFileURL(jsPath).href);
  await mod.default(readFileSync(wasmPath));
  assert.equal(mod.health(), 'ok');
  return mod;
}

// Mirror engine-adapter.calculateAllForDashboard shape
function calculateAllForDashboard(mod, text) {
  const results = JSON.parse(mod.calculate_all_json(text, 'nfc'));
  const systems = JSON.parse(mod.list_systems_json());
  const byId = Object.fromEntries(systems.map((s) => [s.id, s]));
  return results.map((r) => {
    const meta = byId[r.system_id] || { id: r.system_id, name: r.system_name };
    return {
      system: meta,
      result: {
        total: r.total,
        breakdown: (r.characters || []).map((c) => ({
          char: c.original,
          value: c.value === undefined ? null : c.value,
        })),
        _engine: {
          engine_version: r.engine_version,
          cipher_registry_version: r.cipher_registry_version,
          unicode_policy_version: r.unicode_policy_version,
        },
      },
    };
  });
}

const mod = await loadWasm();

// Path: user text → dashboard shape → totals + provenance stamps
const dash = calculateAllForDashboard(mod, 'nothingness');
assert.ok(dash.length >= 1);
const ordinal = dash.find((r) => r.system.id === 'english-ordinal');
assert.ok(ordinal, 'english-ordinal must be returned for Latin text');
assert.equal(ordinal.result.total, 144);
assert.equal(ordinal.result._engine.engine_version, '0.1.0');
assert.ok(ordinal.result.breakdown.every((b) => b.char && (b.value === null || typeof b.value === 'number')));
console.log('OK: browser-shaped nothingness via WASM', ordinal.result.total);

const logos = calculateAllForDashboard(mod, 'λόγος');
const greek = logos.find((r) => r.system.id === 'greek-isopsephy');
assert.equal(greek.result.total, 373);
console.log('OK: browser-shaped logos via WASM', greek.result.total);

// systems.js must refuse authoritative calculation
const systemsUrl = pathToFileURL(join(ROOT, 'gematria/systems.js')).href;
const systems = await import(systemsUrl);
assert.throws(() => systems.calculateAll('love'), /not the calculation authority/);
assert.throws(() => systems.calculateOne('love', 'english-ordinal'), /not the calculation authority/);
console.log('OK: systems.js calculateAll/One throw (no silent JS authority)');

// Fixture isolation: nothingness not in production packs
for (const name of ['values_low.json', 'values_mid.json']) {
  const path = join(ROOT, 'corpus/generated', name);
  if (!existsSync(path)) continue;
  const pack = JSON.parse(readFileSync(path, 'utf8'));
  for (const valmap of Object.values(pack)) {
    for (const items of Object.values(valmap)) {
      for (const it of items) {
        assert.notEqual(it.t, 'nothingness');
        assert.notEqual(it.s, 'nothingness');
      }
    }
  }
}
console.log('OK: nothingness absent from production packs');
console.log('BROWSER_PIPELINE_OK');
