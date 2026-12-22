/**
 * Dashboard UI — calculation authority is WASM via window.__gematra.
 * Reverse lookup uses shared js/lookup_core.js over Rust-generated artifacts only.
 */
import {
  LookupOutcome,
  createLookup,
  provenanceLabels,
} from './lookup_core.js';
import { esc } from './escape.js';

const {
  calculateAllForDashboard,
  getSystem,
  SYSTEMS,
  isHebrewLetter,
  isGreekLetter,
  isLatinLetter,
} = window.__gematra;

const $ = (s) => document.querySelector(s);
const queryInput = $('#query-input');
const resultsEl = $('#results');
const charCountEl = $('#char-count');
const scriptHintEl = $('#script-hint');
const equivPanel = $('#equivalence-panel');
const equivList = $('#equiv-list');
const aiContent = $('#ai-content');
const reverseValue = $('#reverse-value');
const reverseSystem = $('#reverse-system');
const reverseBtn = $('#reverse-btn');
const matchList = $('#match-list');
const corpusMatchesPanel = $('#corpus-matches-panel');
const corpusMatchesSummary = $('#corpus-matches-summary');
const corpusMatchesList = $('#corpus-matches-list');
const historyEl = $('#explore-history');

let currentText = '';
let currentResults = [];
let primarySystemId = null;
let towerManifest = null;
let exploreHistory = [];
const MAX_HISTORY = 12;
const INITIAL_TERMS = 25;
const HEBREW_SYS = ['hebrew-standard', 'hebrew-gadol', 'hebrew-katan'];
const SEED_SYS = ['english-ordinal', 'english-reduction', 'english-pythagorean', 'greek-isopsephy'];
const UI_SYS_ORDER = ['hebrew-standard', 'hebrew-gadol', 'hebrew-katan', 'greek-isopsephy', 'english-ordinal', 'english-reduction', 'english-pythagorean'];

function scriptClass(ch) {
  if (isHebrewLetter(ch)) return 'hebrew';
  if (isGreekLetter(ch)) return 'greek';
  if (isLatinLetter(ch)) return 'latin';
  return '';
}
function detectScripts(text) {
  let h = 0, g = 0, l = 0;
  for (const ch of text) {
    if (isHebrewLetter(ch)) h++;
    else if (isGreekLetter(ch)) g++;
    else if (isLatinLetter(ch)) l++;
  }
  const p = [];
  if (h) p.push('Hebrew×' + h);
  if (g) p.push('Greek×' + g);
  if (l) p.push('Latin×' + l);
  return p.length ? p.join(' · ') : '—';
}
function termDir(term) {
  for (const ch of term) {
    if (isHebrewLetter(ch)) return 'rtl';
    if (isGreekLetter(ch) || isLatinLetter(ch)) return 'ltr';
  }
  return 'auto';
}
function copyText(text) {
  navigator.clipboard.writeText(text).catch(() => {
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  });
}
function norm(t) { return (t || '').trim(); }
function sameTerm(a, b) { return norm(a) === norm(b); }

function encodeState() {
  const p = new URLSearchParams();
  if (currentText) p.set('q', currentText);
  if (primarySystemId) p.set('sys', primarySystemId);
  if (exploreHistory.length > 1) p.set('path', exploreHistory.slice(0, -1).join('\u001f'));
  const h = p.toString();
  history.replaceState(null, '', h ? '#' + h : location.pathname);
}
function restoreState() {
  const hash = location.hash.slice(1);
  if (!hash) return;
  const p = new URLSearchParams(hash);
  const q = p.get('q'), sys = p.get('sys'), path = p.get('path');
  if (path) exploreHistory = path.split('\u001f').filter(Boolean);
  if (q) {
    queryInput.value = q;
    if (sys && getSystem(sys)) primarySystemId = sys;
    runCalculation(q, { fromHistory: true });
  }
}
function towerSet(id, v) { const el = $(id); if (el) el.textContent = v; }
function defaultManifest() {
  return {
    systems: [...HEBREW_SYS, ...SEED_SYS],
    bucketSize: 100,
    lowValuesUrl: './corpus/generated/values_low.json',
    midValuesUrl: './corpus/generated/values_mid.json',
    valuesBase: './corpus/generated/values/',
  };
}

const browserFetch = (url) => fetch(url, { cache: 'no-cache' });
const lookupSession = createLookup(browserFetch);

async function loadTowerManifest() {
  try {
    const res = await fetch('./corpus/generated/manifest.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error('manifest ' + res.status);
    const m = await res.json();
    if (!m || typeof m !== 'object') throw new Error('invalid manifest');
    towerManifest = { ...defaultManifest(), ...m };
    const st = towerManifest.stats || {};
    towerSet('#tower-name', towerManifest.name || 'Corpus');
    towerSet('#tower-ver', towerManifest.tower || '0.3');
    towerSet('#tower-build', towerManifest.buildId || '—');
    towerSet('#tower-segments', st.segments != null ? String(st.segments) : '—');
    towerSet('#tower-tokens', st.unique_terms != null ? String(st.unique_terms) : '—');
    towerSet('#tower-books', st.n_books != null ? String(st.n_books) : '—');
    const scope = (towerManifest.systems || []).join(', ') || 'hebrew';
    towerSet('#tower-scope', scope + (st.seed_terms ? ' · seed ' + st.seed_terms : ''));
  } catch (e) {
    console.error('manifest load', e);
    towerSet('#tower-name', 'manifest unavailable');
    towerSet('#tower-ver', '—');
    towerSet('#tower-build', 'error');
    towerSet('#tower-segments', '—');
    towerSet('#tower-tokens', '—');
    towerSet('#tower-books', '—');
    towerSet('#tower-scope', '—');
    towerManifest = null;
  }
}

function systemInCorpus(sid) {
  if (HEBREW_SYS.includes(sid) || SEED_SYS.includes(sid)) return true;
  if (!towerManifest) return false;
  return (towerManifest.systems || []).includes(sid);
}

async function fetchShard(systemId, value) {
  if (!towerManifest) return [];
  const r = await lookupSession.lookupValue(systemId, value, towerManifest);
  return r.hits || [];
}

function pushHistory(term) {
  const t = norm(term);
  if (!t) return;
  if (exploreHistory.length && exploreHistory[exploreHistory.length - 1] === t) return;
  exploreHistory.push(t);
  if (exploreHistory.length > MAX_HISTORY) exploreHistory = exploreHistory.slice(-MAX_HISTORY);
  renderHistory();
}
function renderHistory() {
  if (!historyEl) return;
  if (exploreHistory.length <= 1) {
    historyEl.style.display = 'none';
    historyEl.innerHTML = '';
    return;
  }
  historyEl.style.display = 'flex';
  historyEl.innerHTML = exploreHistory.map((term, i) => {
    const last = i === exploreHistory.length - 1;
    const dir = termDir(term);
    return (i ? '<span class="hist-sep">→</span>' : '') +
      (last
        ? '<span class="hist-current" dir="' + dir + '">' + esc(term) + '</span>'
        : '<button type="button" class="hist-link" data-hist-idx="' + i + '" dir="' + dir + '">' + esc(term) + '</button>');
  }).join('');
  historyEl.querySelectorAll('[data-hist-idx]').forEach((btn) =>
    btn.addEventListener('click', () => {
      const idx = +btn.dataset.histIdx;
      const term = exploreHistory[idx];
      exploreHistory = exploreHistory.slice(0, idx + 1);
      queryInput.value = term;
      runCalculation(term, { fromHistory: true });
    })
  );
}

function loadTerm(term, sysId) {
  if (sysId && getSystem(sysId)) primarySystemId = sysId;
  queryInput.value = term;
  runCalculation(term);
  queryInput.focus();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function runCalculation(text, opts = {}) {
  currentText = text;
  charCountEl.textContent = [...text].length + ' chars';
  scriptHintEl.textContent = detectScripts(text);
  if (!text.trim()) {
    resultsEl.innerHTML = '<div class="empty-state">Enter text to begin calculation</div>';
    equivPanel.style.display = 'none';
    if (corpusMatchesPanel) corpusMatchesPanel.style.display = 'none';
    aiContent.innerHTML = '<p class="empty-state" style="padding:0">Awaiting input…</p>';
    encodeState();
    return;
  }
  if (!opts.fromHistory) pushHistory(text);
  else renderHistory();
  if (!window.__gematra || !window.__gematra.engineOkFlag) {
    resultsEl.innerHTML = '<div class="empty-state">Calculation engine not ready (WASM required)</div>';
    encodeState();
    return;
  }
  // Authoritative path: engine-adapter → Rust/WASM only (systems.js calculate throws).
  currentResults = calculateAllForDashboard(text);
  if (!currentResults.length) {
    resultsEl.innerHTML = '<div class="empty-state">No applicable systems from WASM engine</div>';
    encodeState();
    return;
  }
  if (!primarySystemId || !currentResults.find((r) => r.system.id === primarySystemId)) {
    primarySystemId = currentResults[0]?.system.id || null;
  }
  renderResults();
  renderEquivalenceExplorer();
  renderAI();
  encodeState();
}

// NOTE: remainder of file continued in next commit if truncated — DO NOT USE THIS AS FINAL
