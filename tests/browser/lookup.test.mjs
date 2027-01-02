/**
 * Node tests against the PRODUCTION lookup implementation (js/lookup_core.js).
 */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import {
  createLookup,
  LookupOutcome,
  fromPack,
  provenanceLabels,
} from '../../js/lookup_core.js';

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = join(__dirname, '../..');
const GEN = join(ROOT, 'corpus/generated');

function loadJson(name) {
  return JSON.parse(readFileSync(join(GEN, name), 'utf8'));
}

const manifest = {
  ...loadJson('manifest.json'),
  lowValuesUrl: './corpus/generated/values_low.json',
  midValuesUrl: './corpus/generated/values_mid.json',
  valuesBase: './corpus/generated/values/',
  bucketSize: 100,
};
const low = loadJson('values_low.json');
const mid = loadJson('values_mid.json');

function makeFetch(map) {
  return async (url) => {
    if (!(url in map)) throw new Error('network');
    const entry = map[url];
    if (entry.throw) throw new Error('network');
    return {
      ok: entry.status >= 200 && entry.status < 300,
      status: entry.status,
      json: async () => {
        if (entry.invalidJson) throw new SyntaxError('bad json');
        return entry.body;
      },
    };
  };
}

let failed = 0;
async function checkAsync(name, fn) {
  try {
    await fn();
    console.log('OK:', name);
  } catch (e) {
    failed++;
    console.error('FAIL:', name, e.message);
  }
}
function check(name, fn) {
  try {
    fn();
    console.log('OK:', name);
  } catch (e) {
    failed++;
    console.error('FAIL:', name, e.message);
  }
}

const packMap = {
  './corpus/generated/values_low.json': { status: 200, body: low },
  './corpus/generated/values_mid.json': { status: 200, body: mid },
  './corpus/generated/values/greek-isopsephy/0300-0399.json': {
    status: 200,
    body: { 373: mid['greek-isopsephy']?.['373'] || [] },
  },
};

await checkAsync('exact Hebrew חי=18', async () => {
  const { lookupValue } = createLookup(makeFetch(packMap));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(r.hits.some((h) => h.t === 'חי'));
});

await checkAsync('exact Hebrew שלום=376', async () => {
  const { lookupValue } = createLookup(makeFetch(packMap));
  const r = await lookupValue('hebrew-standard', 376, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(r.hits.some((h) => (h.t || h.s) === 'שלום' || (h.t || h.s || '').includes('שלום')));
});

await checkAsync('empty value in low pack', async () => {
  const { lookupValue } = createLookup(makeFetch(packMap));
  const r = await lookupValue('hebrew-standard', 99, manifest);
  assert.equal(r.outcome, LookupOutcome.EMPTY);
  assert.equal(r.hits.length, 0);
});

await checkAsync('missing shard', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 404, body: null },
    './corpus/generated/values/hebrew-standard/1000-1099.json': { status: 404, body: null },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 1000, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MISSING_ARTIFACT);
});

await checkAsync('HTTP 500', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 500, body: null },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.FETCH_ERROR);
});

await checkAsync('network exception', async () => {
  const map = {
    './corpus/generated/values_low.json': { throw: true, status: 0, body: null },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.FETCH_ERROR);
});

await checkAsync('malformed JSON', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 200, body: null, invalidJson: true },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.FETCH_ERROR].includes(r.outcome));
});

await checkAsync('invalid artifact structure (array root)', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 200, body: [] },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.EMPTY, LookupOutcome.MISSING_ARTIFACT].includes(r.outcome));
});

await checkAsync('manifest unavailable', async () => {
  const { lookupValue } = createLookup(makeFetch(packMap));
  const r = await lookupValue('hebrew-standard', 18, null);
  assert.equal(r.outcome, LookupOutcome.FETCH_ERROR);
});

await checkAsync('successful cache reuse', async () => {
  // Term + phrase artifact fetches are independent; first lookup may issue 1–2
  // network calls. Subsequent identical lookup must reuse the cache (no extra calls).
  let calls = 0;
  const fetchImpl = async () => {
    calls++;
    return { ok: true, status: 200, json: async () => low };
  };
  const { lookupValue } = createLookup(fetchImpl);
  const r1 = await lookupValue('hebrew-standard', 18, manifest);
  const afterFirst = calls;
  assert.ok(afterFirst >= 1 && afterFirst <= 2, 'expected 1–2 fetches on first lookup, got ' + afterFirst);
  const r2 = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r1.outcome, LookupOutcome.MATCHES);
  assert.equal(r2.outcome, LookupOutcome.MATCHES);
  assert.equal(calls, afterFirst, 'second lookup must reuse cache');
});

await checkAsync('provenance labels from kinds', async () => {
  const logos = (mid['greek-isopsephy'] && mid['greek-isopsephy']['373'] || []).find(
    (h) => (h.t || h.s || '').includes('λογ') || (h.t || h.s || '').includes('λόγ')
  ) || { t: 'λόγος', kinds: ['seed'], c: 1 };
  const labels = provenanceLabels(logos);
  assert.ok(labels.includes('seed'), 'expected seed in ' + JSON.stringify(labels));
  assert.ok(logos.c >= 1);
});

await checkAsync('HTTP 404 on low pack falls through to mid', async () => {
  // When low is missing, lookup continues to mid then (if still unresolved) shard.
  // Mock mid + a 404 shard so the path is fully defined and never throws network.
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 200, body: mid },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 404,
      body: null,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(r.hits.some((h) => h.t === 'חי'));
});

await checkAsync('low 404 + empty mid falls through to shard (value<=99)', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 200, body: {} },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 200,
      body: { '18': [{ t: 'חי', c: 1, kinds: ['seed'] }] },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MATCHES);
});

await checkAsync('mid empty is definitive EMPTY for value 100-999', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 200, body: { 'hebrew-standard': {} } },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 200, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
  });
  assert.ok([LookupOutcome.EMPTY, LookupOutcome.MISSING_ARTIFACT].includes(r.outcome));
});

await checkAsync('missing low and mid packs fall through to shard path', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 404, body: null },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 200,
      body: { '18': [{ t: 'חי', c: 1 }] },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MATCHES);
});

await checkAsync('missing low and mid with no shard yields MISSING_ARTIFACT', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 404, body: null },
    './corpus/generated/values/hebrew-standard/0000-0099.json': { status: 404, body: null },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    ...manifest,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MISSING_ARTIFACT);
});

await checkAsync('malformed nested system (non-object)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: { 'hebrew-standard': 'not-an-object' },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.EMPTY].includes(r.outcome));
});

await checkAsync('malformed term array (string instead of array)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: { 'hebrew-standard': { '18': 'not-array' } },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.EMPTY].includes(r.outcome));
});

await checkAsync('invalid occurrence count (negative)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: { 'hebrew-standard': { '18': [{ t: 'חי', c: -1 }] } },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.EMPTY, LookupOutcome.MATCHES].includes(r.outcome));
});

await checkAsync('malformed provenance kinds (not array)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: { 'hebrew-standard': { '18': [{ t: 'חי', kinds: 'seed' }] } },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.ok([LookupOutcome.INVALID_ARTIFACT, LookupOutcome.EMPTY, LookupOutcome.MATCHES].includes(r.outcome));
});

check('fromPack exact', () => {
  const hits = fromPack(low, 'hebrew-standard', 18);
  assert.ok(hits && hits.some((h) => h.t === 'חי'));
});

check('imports production module path', () => {
  assert.ok(typeof createLookup === 'function');
  assert.ok(LookupOutcome.MATCHES);
});

console.log(failed ? `FAILED ${failed}` : 'ALL PRODUCTION LOOKUP TESTS PASSED');
process.exit(failed ? 1 : 0);
