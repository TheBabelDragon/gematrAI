/**
 * Calculation engine tests against Rust/WASM (authoritative).
 * Run: node tests/test-gematria.js  (requires wasm/ artifacts)
 */
import { readFileSync, existsSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '..');
const WASM_DIR = join(ROOT, 'wasm');

const results = [];
let passed = 0;
let failed = 0;

function assert(name, condition, detail = '') {
  if (condition) { passed++; results.push({ name, ok: true }); console.log('  OK', name); }
  else { failed++; results.push({ name, ok: false, detail }); console.error('  FAIL', name, detail); }
}
function assertEq(name, actual, expected) {
  assert(name, actual === expected, 'got ' + actual + ', expected ' + expected);
}

async function loadWasm() {
  const jsPath = join(WASM_DIR, 'gematra_wasm.js');
  const wasmPath = join(WASM_DIR, 'gematra_wasm_bg.wasm');
  if (!existsSync(jsPath) || !existsSync(wasmPath)) {
    throw new Error('WASM artifacts missing under wasm/ — build gematra-wasm first');
  }
  const mod = await import(pathToFileURL(jsPath).href);
  await mod.default(readFileSync(wasmPath));
  if (mod.health() !== 'ok') throw new Error('WASM health failed');
  return mod;
}

function calc(mod, text, system) {
  return JSON.parse(mod.calculate_json(text, system, 'nfc'));
}

const mod = await loadWasm();

console.log('=== Hebrew Standard (WASM) ===');
assertEq('alef=1', calc(mod, '\u05D0', 'hebrew-standard').total, 1);
assertEq('chai=18', calc(mod, '\u05D7\u05D9', 'hebrew-standard').total, 18);
assertEq('ahava=13', calc(mod, '\u05D0\u05D4\u05D1\u05D4', 'hebrew-standard').total, 13);
assertEq('final kaf=20', calc(mod, '\u05DA', 'hebrew-standard').total, 20);
assertEq('final mem=40', calc(mod, '\u05DD', 'hebrew-standard').total, 40);

console.log('=== Hebrew Gadol (WASM) ===');
assertEq('final kaf gadol=500', calc(mod, '\u05DA', 'hebrew-gadol').total, 500);
assertEq('final mem gadol=600', calc(mod, '\u05DD', 'hebrew-gadol').total, 600);

console.log('=== Hebrew Katan (WASM) ===');
assertEq('yod katan=1', calc(mod, '\u05D9', 'hebrew-katan').total, 1);
assertEq('chai katan=9', calc(mod, '\u05D7\u05D9', 'hebrew-katan').total, 9);

console.log('=== English (WASM) ===');
assertEq('love ordinal=54', calc(mod, 'love', 'english-ordinal').total, 54);
assertEq('love reduction=18', calc(mod, 'love', 'english-reduction').total, 18);
assertEq('nothingness ordinal=144', calc(mod, 'nothingness', 'english-ordinal').total, 144);

console.log('=== Greek (WASM) ===');
assertEq('final sigma=200', calc(mod, '\u03C2', 'greek-isopsephy').total, 200);
assertEq('omega=800', calc(mod, '\u03C9', 'greek-isopsephy').total, 800);
assertEq('logos=373', calc(mod, '\u03BB\u03CC\u03B3\u03BF\u03C2', 'greek-isopsephy').total, 373);

console.log('=== Multi-system ===');
const all = JSON.parse(mod.calculate_all_json('\u05D0\u05D4\u05D1\u05D4', 'nfc'));
assert('hebrew systems present', all.filter(r => String(r.system_id).startsWith('hebrew')).length >= 3);

console.log('Passed:', passed, 'Failed:', failed);
if (failed) process.exit(1);
export { passed, failed, results };
