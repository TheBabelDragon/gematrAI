/**
 * LEGACY display / offline parity helpers ONLY.
 * Authoritative calculation: Rust gematra-core via WASM (js/engine-adapter.js).
 * Do not use these totals in production corpus or browser results.
 */
const ORDINAL = {};
const REDUCTION = {};
for (let i = 0; i < 26; i++) {
  const upper = String.fromCharCode(65 + i);
  const lower = String.fromCharCode(97 + i);
  ORDINAL[upper] = i + 1;
  ORDINAL[lower] = i + 1;
  const r = (i % 9) + 1;
  REDUCTION[upper] = r;
  REDUCTION[lower] = r;
}

function isLatinLetter(ch) {
  return /^[A-Za-z]$/.test(ch);
}

function digitalRoot(n) {
  if (n === 0) return 0;
  const r = n % 9;
  return r === 0 ? 9 : r;
}

/** @deprecated Prefer WASM engine-adapter */
export function calculateEnglish(text, variant = 'ordinal') {
  const map = variant === 'ordinal' ? ORDINAL : REDUCTION;
  const systemName =
    variant === 'ordinal' ? 'English Ordinal' :
    variant === 'pythagorean' ? 'English Pythagorean Reduction' :
    'English Reduction';
  const breakdown = [];
  let total = 0;
  for (const ch of text) {
    if (isLatinLetter(ch)) {
      const val = map[ch];
      breakdown.push({ char: ch, value: val });
      total += val;
    } else {
      breakdown.push({ char: ch, value: null });
    }
  }
  return { total, breakdown, system: systemName, variant };
}

export function getEnglishLetterValue(ch, variant = 'ordinal') {
  const map = variant === 'ordinal' ? ORDINAL : REDUCTION;
  return isLatinLetter(ch) ? map[ch] : null;
}

export { ORDINAL, REDUCTION, isLatinLetter, digitalRoot };
