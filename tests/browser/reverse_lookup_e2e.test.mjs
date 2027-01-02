/**
 * End-to-end reverse-lookup integration against real Rust-generated corpus.
 * Exercises shared lookup_core with filesystem-backed fetch of generated artifacts.
 * No hand-authored value maps — only corpus/generated from the build pipeline.
 */
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  createLookup,
  LookupOutcome,
  provenanceLabels,
} from '../../js/lookup_core.js';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '../..');
const GEN = join(ROOT, 'corpus/generated');

function loadJson(rel) {
  return JSON.parse(readFileSync(join(GEN, rel), 'utf8'));
}

const rawManifest = loadJson('manifest.json');
const manifest = {
  ...rawManifest,
  lowValuesUrl: './corpus/generated/values_low.json',
  midValuesUrl: './corpus/generated/values_mid.json',
  valuesBase: './corpus/generated/values/',
  phrasesBase: './corpus/generated/phrases/',
  bucketSize: rawManifest.bucketSize || 100,
};

/** Fetch that resolves relative corpus paths from disk (Pages-like static tree). */
function diskFetch(url) {
  const rel = String(url).replace(/^\.\//, '');
  const abs = join(ROOT, rel);
  if (!existsSync(abs)) {
    return Promise.resolve({
      ok: false,
      status: 404,
      json: async () => null,
    });
  }
  const body = JSON.parse(readFileSync(abs, 'utf8'));
  return Promise.resolve({
    ok: true,
    status: 200,
    json: async () => body,
  });
}

let failed = 0;
async function check(name, fn) {
  try {
    await fn();
    console.log('OK:', name);
  } catch (e) {
    failed++;
    console.error('FAIL:', name, e.message);
  }
}

const { lookupValue } = createLookup(diskFetch);

await check('e2e: thirty three → english-reduction → 66 from clean rebuild', async () => {
  const r = await lookupValue('english-reduction', 66, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  const hit = r.hits.find((h) => (h.t || h.s) === 'thirty three');
  assert.ok(hit, 'missing thirty three: ' + JSON.stringify(r.hits));
  assert.ok((hit.n || 1) >= 2, 'expected phrase n-gram');
  assert.ok(hit.ref || hit.r, 'expected provenance ref');
});

await check('e2e: Hebrew חי → hebrew-standard → 18', async () => {
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  const hit = r.hits.find((h) => (h.t || h.s) === 'חי');
  assert.ok(hit);
  const labels = provenanceLabels(hit);
  assert.ok(labels.includes('seed') || labels.includes('text') || labels.includes('lexicon'));
});

await check('e2e: Hebrew שלום → hebrew-standard → 376', async () => {
  const r = await lookupValue('hebrew-standard', 376, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(r.hits.some((h) => (h.t || h.s) === 'שלום'));
});

await check('e2e: Greek λόγος → greek-isopsephy → 373', async () => {
  const r = await lookupValue('greek-isopsephy', 373, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(
    r.hits.some(
      (h) =>
        (h.t || '').includes('λογ') ||
        (h.s || '').includes('λόγ') ||
        (h.s || '').includes('λογ')
    )
  );
});

await check('e2e: multiple matches + overlapping provenance (love @ 18 reduction)', async () => {
  const r = await lookupValue('english-reduction', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  const love = r.hits.find((h) => (h.t || h.s) === 'love');
  assert.ok(love);
  assert.ok((love.c || 0) >= 1);
  assert.ok(provenanceLabels(love).length >= 1);
});

await check('e2e: empty results', async () => {
  const r = await lookupValue('hebrew-standard', 7, manifest);
  assert.equal(r.outcome, LookupOutcome.EMPTY);
  assert.equal(r.hits.length, 0);
});

await check('e2e: phrase + term merge for value with both (if any)', async () => {
  const r = await lookupValue('english-reduction', 47, manifest);
  if (r.outcome === LookupOutcome.MATCHES) {
    assert.ok(r.hits.some((h) => (h.n || 1) >= 2 || (h.t || '').includes(' ')));
  }
});

console.log(failed ? `FAILED ${failed}` : 'ALL E2E REVERSE LOOKUP TESTS PASSED');
process.exit(failed ? 1 : 0);
