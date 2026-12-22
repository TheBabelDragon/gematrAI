/**
 * System metadata for UI display only.
 *
 * Authoritative calculation lives in the Rust/WASM engine
 * (js/engine-adapter.js → gematra_wasm). Do not use the legacy
 * calculate helpers in hebrew.js / greek.js / english.js for production.
 */
import { isHebrewLetter } from './hebrew.js';
import { isGreekLetter } from './greek.js';
import { isLatinLetter } from './english.js';

export const SYSTEMS = [
  {
    id: 'hebrew-standard',
    name: 'Hebrew Mispar Hechrechi (Standard)',
    short: 'Standard',
    language: 'hebrew',
    description: 'Final letters share non-final values (ך=20, ם=40, …).'
  },
  {
    id: 'hebrew-gadol',
    name: 'Hebrew Mispar Gadol',
    short: 'Gadol',
    language: 'hebrew',
    description: 'Final letters ך=500, ם=600, ן=700, ף=800, ץ=900.'
  },
  {
    id: 'hebrew-katan',
    name: 'Hebrew Mispar Katan',
    short: 'Katan',
    language: 'hebrew',
    description: 'Each letter reduced to single digit (1–9) before summing.'
  },
  {
    id: 'english-ordinal',
    name: 'English Ordinal',
    short: 'Ordinal',
    language: 'english',
    description: 'A=1, B=2 … Z=26. Case-insensitive.'
  },
  {
    id: 'english-reduction',
    name: 'English Reduction',
    short: 'Reduction',
    language: 'english',
    description: 'A=1…I=9, J=1…R=9, S=1…Z=8 (mod-9 style).'
  },
  {
    id: 'english-pythagorean',
    name: 'English Pythagorean Reduction',
    short: 'Pythagorean',
    language: 'english',
    description: 'Identical mapping to English Reduction (classic Pythagorean).'
  },
  {
    id: 'greek-isopsephy',
    name: 'Greek Isopsephy (Standard)',
    short: 'Isopsephy',
    language: 'greek',
    description: 'Classical values α=1 … ω=800. Final sigma ς = 200.'
  }
];

export function getSystem(id) {
  return SYSTEMS.find(s => s.id === id) || null;
}

export function applicableSystems(text) {
  let hasHebrew = false, hasGreek = false, hasLatin = false;
  for (const ch of text) {
    if (isHebrewLetter(ch)) hasHebrew = true;
    if (isGreekLetter(ch)) hasGreek = true;
    if (isLatinLetter(ch)) hasLatin = true;
  }
  return SYSTEMS.filter(s => {
    if (s.language === 'hebrew') return hasHebrew;
    if (s.language === 'greek') return hasGreek;
    if (s.language === 'english') return hasLatin || (!hasHebrew && !hasGreek);
    return true;
  });
}

function authorityError(fn) {
  throw new Error(
    `${fn}: JavaScript is not the calculation authority. ` +
      'Use js/engine-adapter.js (Rust/WASM) via calculateOne / calculateAllForDashboard.'
  );
}

/** @deprecated Use WASM engine-adapter.calculateAll */
export function calculateAll(_text) {
  authorityError('calculateAll');
}

/** @deprecated Use WASM engine-adapter.calculateOne */
export function calculateOne(_text, _systemId) {
  authorityError('calculateOne');
}
