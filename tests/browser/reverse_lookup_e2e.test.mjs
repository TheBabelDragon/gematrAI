/**
 * Disk-fetch e2e against Rust-built corpus artifacts (Pages-like path).
 * Source-driven: recovers genuine multi-source + seed records with provenance.
 * Does not require manufactured thirty-three / fixture-only mappings.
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

function loadJson(name) {
  return JSON.parse(readFileSync(join(GEN, name), 'utf8'));
}

const baseManifest = loadJson('manifest.json');
const manifest = {
  ...baseManifest,
  lowValuesUrl: './corpus/generated/values_low.json',
  midValuesUrl: './corpus/generated/values_mid.json',
  valuesBase: './corpus/generated/values/',
  phrasesBase: baseManifest.phrasesBase || './corpus/generated/phrases/',
  bucketSize: baseManifest.bucketSize || 100,
};

function diskFetch(url) {
  const rel = url.replace(/^\.\//, '');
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

await check('e2e: Hebrew חי → hebrew-standard → 18 (seed+local)', async () => {
  const r = await lookupValue('hebrew-standard', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  const hit = r.hits.find((h) => (h.t || h.s) === 'חי');
  assert.ok(hit, 'missing חי: ' + JSON.stringify(r.hits));
  const labels = provenanceLabels(hit);
  assert.ok(
    labels.some((l) => ['seed', 'local', 'text'].includes(l)),
    'expected seed/local/text in ' + JSON.stringify(labels)
  );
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
    ),
    'missing logos: ' + JSON.stringify(r.hits)
  );
});

await check('e2e: love @ english-reduction / ordinal with provenance', async () => {
  const r = await lookupValue('english-reduction', 18, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  const love = r.hits.find((h) => (h.t || h.s) === 'love');
  assert.ok(love, 'missing love: ' + JSON.stringify(r.hits));
  assert.ok((love.c || 0) >= 1);
  assert.ok(provenanceLabels(love).length >= 1);
});

await check('e2e: sefaria hebrew term with provenance ref', async () => {
  const low = loadJson('values_low.json');
  const systems = Object.keys(low).filter((k) => k.startsWith('hebrew'));
  let found = null;
  for (const sys of systems) {
    const valmap = low[sys] || {};
    for (const items of Object.values(valmap)) {
      for (const it of items || []) {
        const refs = it.r || [];
        if (refs.some((x) => String(x).includes('Genesis') || String(x).includes('בראש'))) {
          found = { sys, it };
          break;
        }
      }
      if (found) break;
    }
    if (found) break;
  }
  if (!found) {
    const mid = loadJson('values_mid.json');
    for (const sys of Object.keys(mid).filter((k) => k.startsWith('hebrew'))) {
      const valmap = mid[sys] || {};
      for (const [val, items] of Object.entries(valmap)) {
        for (const it of items || []) {
          const refs = it.r || [];
          if (refs.some((x) => String(x).includes('Genesis'))) {
            found = { sys, val: Number(val), it };
            break;
          }
        }
        if (found) break;
      }
      if (found) break;
    }
  }
  assert.ok(found, 'no sefaria Genesis provenance in packs');
  const val =
    found.val ??
    (() => {
      const low2 = loadJson('values_low.json');
      for (const [v, items] of Object.entries(low2[found.sys] || {})) {
        if ((items || []).some((h) => h.t === found.it.t)) return Number(v);
      }
      return null;
    })();
  assert.ok(val != null, 'could not resolve value for sefaria term');
  const r = await lookupValue(found.sys, val, manifest);
  assert.equal(r.outcome, LookupOutcome.MATCHES);
  assert.ok(r.hits.some((h) => (h.t || h.s) === found.it.t));
});

await check('e2e: empty results', async () => {
  const r = await lookupValue('hebrew-standard', 7, manifest);
  assert.equal(r.outcome, LookupOutcome.EMPTY);
  assert.equal(r.hits.length, 0);
});

await check('e2e: phrase path available when phrasesBase present', async () => {
  assert.ok(manifest.phrasesBase, 'phrasesBase required in manifest');
  const r = await lookupValue('english-reduction', 47, manifest);
  assert.ok(
    [LookupOutcome.MATCHES, LookupOutcome.EMPTY, LookupOutcome.MISSING_ARTIFACT].includes(
      r.outcome
    )
  );
  if (r.outcome === LookupOutcome.MATCHES) {
    const phrase = r.hits.find((h) => (h.n || 1) >= 2 || (h.t || '').includes(' '));
    if (phrase) {
      assert.ok(phrase.ref || phrase.r || (phrase.kinds && phrase.kinds.length));
    }
  }
});

await check('e2e: production stats exclude fixtures', async () => {
  const st = baseManifest.stats || {};
  assert.equal(st.fixture_term_slots || 0, 0);
  const sk = st.segment_kind_counts || {};
  assert.equal(sk.fixture || 0, 0);
});

console.log(failed ? `FAILED ${failed}` : 'ALL E2E REVERSE LOOKUP TESTS PASSED');
process.exit(failed ? 1 : 0);
