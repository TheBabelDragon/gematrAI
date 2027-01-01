/**
 * Integration test for the real app calculation path:
 *   js/engine-adapter.js → WASM (same path app.js uses after initEngine)
 *
 * Imports the real adapter module — does not hand-build its output shape.
 * Node lacks file:// fetch for WASM; we polyfill only that so initEngine
 * still runs the production adapter code path.
 */
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '../..');
const WASM_DIR = join(ROOT, 'wasm');
const WASM_JS = join(WASM_DIR, 'gematra_wasm.js');
const WASM_BIN = join(WASM_DIR, 'gematra_wasm_bg.wasm');

assert.ok(existsSync(WASM_JS), 'wasm JS missing');
assert.ok(existsSync(WASM_BIN), 'wasm binary missing');

// Polyfill fetch for file:// so wasm-bindgen's default init works under Node
const _origFetch = globalThis.fetch;
globalThis.fetch = async (input, init) => {
  const url = typeof input === 'string' ? input : input?.url || String(input);
  if (url.startsWith('file://') && url.endsWith('.wasm')) {
    const buf = readFileSync(fileURLToPath(url));
    return new Response(buf, {
      status: 200,
      headers: { 'Content-Type': 'application/wasm' },
    });
  }
  if (_origFetch) return _origFetch(input, init);
  throw new Error('fetch not available for: ' + url);
};

const adapter = await import(pathToFileURL(join(ROOT, 'js/engine-adapter.js')).href);

assert.equal(adapter.engineReady(), false, 'not ready before init');

const wasmBase = pathToFileURL(WASM_DIR + '/').href;
await adapter.initEngine(wasmBase);
assert.equal(adapter.engineReady(), true, 'engineReady after initEngine');
assert.equal(adapter.engineError(), null);

const versions = adapter.versions();
assert.equal(versions.engine_version, '0.1.0');
assert.ok(versions.cipher_registry_version);
assert.ok(versions.unicode_policy_version);

// Dashboard path: calculateAllForDashboard
const dash = adapter.calculateAllForDashboard('nothingness');
assert.ok(Array.isArray(dash) && dash.length >= 1);
const ordinal = dash.find((r) => r.system.id === 'english-ordinal');
assert.ok(ordinal, 'english-ordinal present');
assert.equal(ordinal.result.total, 144);
assert.ok(ordinal.result._engine);
assert.equal(ordinal.result._engine.engine_version, '0.1.0');
assert.ok(Array.isArray(ordinal.result.breakdown));
assert.equal(ordinal.result.breakdown.length, 11);

const one = adapter.calculateOne('λόγος', 'greek-isopsephy');
assert.equal(one.total, 373);
assert.equal(one.system_id, 'greek-isopsephy');

// systems.js still non-authoritative
const systems = await import(pathToFileURL(join(ROOT, 'gematria/systems.js')).href);
assert.throws(() => systems.calculateAll('x'), /not the calculation authority/);

// Clean-built corpus packs present
const low = join(ROOT, 'corpus/generated/values_low.json');
const mid = join(ROOT, 'corpus/generated/values_mid.json');
const man = join(ROOT, 'corpus/generated/manifest.json');
const meta = join(ROOT, 'corpus/generated/metadata/build.json');
assert.ok(existsSync(low) && existsSync(mid) && existsSync(man) && existsSync(meta));
const manifest = JSON.parse(readFileSync(man, 'utf8'));
assert.ok(manifest.lowValuesUrl && manifest.midValuesUrl && manifest.valuesBase);
assert.ok(manifest.engine_version, 'engine_version stamped by Rust');
assert.ok(Array.isArray(manifest.systems) && manifest.systems.length >= 1);
assert.ok(manifest.stats && typeof manifest.stats.unique_terms === 'number');

console.log('OK: real engine-adapter initEngine + calculateAllForDashboard');
console.log('OK: nothingness=144 via adapter; logos=373 via calculateOne');
console.log('OK: systems.js still non-authoritative');
console.log('OK: clean corpus manifest has lookup fields + engine_version');
console.log('DASHBOARD_ADAPTER_INTEGRATION_OK');
