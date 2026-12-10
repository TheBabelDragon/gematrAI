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
    './corpus/generated/values/hebrew-standard/1000-1099.json': {
      status: 404,
      body: null,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 1000, {
    bucketSize: 100,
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
    './corpus/generated/values_low.json': { throw: true },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.FETCH_ERROR);
});

await checkAsync('malformed JSON', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: null,
      invalidJson: true,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('invalid artifact structure (array root)', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 200, body: [1, 2, 3] },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('manifest unavailable', async () => {
  const { lookupValue } = createLookup(makeFetch({}));
  const r = await lookupValue('hebrew-standard', 18, null);
  assert.equal(r.outcome, LookupOutcome.FETCH_ERROR);
});

await checkAsync('successful cache reuse', async () => {
  let calls = 0;
  const fetchImpl = async () => {
    calls++;
    return { ok: true, status: 200, json: async () => low };
  };
  const { lookupValue } = createLookup(fetchImpl);
  const r1 = await lookupValue('hebrew-standard', 18, manifest);
  const r2 = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r1.outcome, LookupOutcome.MATCHES);
  assert.equal(r2.outcome, LookupOutcome.MATCHES);
  assert.equal(calls, 1);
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
  assert.ok(
    r.outcome === LookupOutcome.EMPTY ||
      r.outcome === LookupOutcome.MATCHES ||
      r.outcome === LookupOutcome.MISSING_ARTIFACT,
    'unexpected outcome ' + r.outcome
  );
  assert.notEqual(r.outcome, LookupOutcome.FETCH_ERROR, '404 low must not surface as FETCH_ERROR');
  assert.notEqual(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('low 404 + empty mid falls through to shard (value<=99)', async () => {
  // Regression: previously a valid mid pack with no entry for value 18 returned
  // EMPTY and never consulted the shard. When low is missing, empty mid must
  // continue to the shard path.
  const emptyMid = { 'hebrew-standard': {} }; // valid pack shape, no value 18
  const shardBody = {
    '18': [{ t: 'חי', s: 'חי', c: 3, kinds: ['tower'] }],
  };
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 200, body: emptyMid },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 200,
      body: shardBody,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    bucketSize: 100,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(
    r.outcome,
    LookupOutcome.MATCHES,
    'expected MATCHES from shard after low 404 + empty mid; got ' + r.outcome
  );
  assert.ok(r.hits.some((h) => (h.t || h.s) === 'חי'));
});

await checkAsync('mid empty is definitive EMPTY for value 100-999', async () => {
  // When mid is primary (value > 99) and present but empty, do not fall to shard.
  const emptyMid = { 'hebrew-standard': {} };
  const map = {
    './corpus/generated/values_mid.json': { status: 200, body: emptyMid },
    './corpus/generated/values/hebrew-standard/0100-0199.json': {
      status: 200,
      body: { '150': [{ t: 'ghost', s: 'ghost', c: 1 }] },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 150, {
    bucketSize: 100,
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.EMPTY, 'mid primary empty must be EMPTY, not shard');
  assert.equal(r.hits.length, 0);
});

await checkAsync('missing low and mid packs fall through to shard path', async () => {
  const shardBody = {
    '18': [{ t: 'חי', s: 'חי', c: 3, kinds: ['tower'] }],
  };
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 404, body: null },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 200,
      body: shardBody,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    bucketSize: 100,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  });
  assert.equal(r.outcome, LookupOutcome.MATCHES, 'expected MATCHES from shard after missing packs');
  assert.ok(r.hits.some((h) => (h.t || h.s) === 'חי'));
});

await checkAsync('missing low and mid with no shard yields MISSING_ARTIFACT', async () => {
  const map = {
    './corpus/generated/values_low.json': { status: 404, body: null },
    './corpus/generated/values_mid.json': { status: 404, body: null },
    './corpus/generated/values/hebrew-standard/0000-0099.json': {
      status: 404,
      body: null,
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, {
    bucketSize: 100,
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
      body: { 'hebrew-standard': null },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('malformed term array (string instead of array)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: { 'hebrew-standard': { '18': 'not-an-array' } },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('invalid occurrence count (negative)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: {
        'hebrew-standard': {
          '18': [{ t: 'חי', s: 'חי', c: -1 }],
        },
      },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

await checkAsync('malformed provenance kinds (not array)', async () => {
  const map = {
    './corpus/generated/values_low.json': {
      status: 200,
      body: {
        'hebrew-standard': {
          '18': [{ t: 'חי', s: 'חי', c: 1, kinds: 'seed' }],
        },
      },
    },
  };
  const { lookupValue } = createLookup(makeFetch(map));
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.INVALID_ARTIFACT);
});

check('fromPack exact', () => {
  const hit = fromPack(low, 'hebrew-standard', 18);
  assert.ok(hit.some((h) => h.t === 'חי'));
});

check('imports production module path', () => {
  assert.ok(LookupOutcome.MATCHES === 'MATCHES');
});

console.log(failed ? `FAILED ${failed}` : 'ALL PRODUCTION LOOKUP TESTS PASSED');
process.exit(failed ? 1 : 0);
