/**
 * LEGACY display / offline parity helpers ONLY.
 * Authoritative calculation: Rust gematra-core via WASM (js/engine-adapter.js).
 * Do not use these totals in production corpus or browser results.
 */
const GREEK_ISOPSEPHY = {
  'α': 1, 'Α': 1, 'β': 2, 'Β': 2, 'γ': 3, 'Γ': 3, 'δ': 4, 'Δ': 4,
  'ε': 5, 'Ε': 5, 'ζ': 7, 'Ζ': 7, 'η': 8, 'Η': 8, 'θ': 9, 'Θ': 9,
  'ι': 10, 'Ι': 10, 'κ': 20, 'Κ': 20, 'λ': 30, 'Λ': 30, 'μ': 40, 'Μ': 40,
  'ν': 50, 'Ν': 50, 'ξ': 60, 'Ξ': 60, 'ο': 70, 'Ο': 70, 'π': 80, 'Π': 80,
  'ρ': 100, 'Ρ': 100, 'σ': 200, 'Σ': 200, 'ς': 200,
  'τ': 300, 'Τ': 300, 'υ': 400, 'Υ': 400, 'φ': 500, 'Φ': 500,
  'χ': 600, 'Χ': 600, 'ψ': 700, 'Ψ': 700, 'ω': 800, 'Ω': 800
};

function isGreekLetter(ch) {
  return ch in GREEK_ISOPSEPHY || (ch.toLowerCase() in GREEK_ISOPSEPHY);
}

/** @deprecated Prefer WASM engine-adapter */
export function calculateGreek(text) {
  const breakdown = [];
  let total = 0;
  for (const ch of text) {
    const key = ch in GREEK_ISOPSEPHY ? ch : ch.toLowerCase();
    if (key in GREEK_ISOPSEPHY) {
      const val = GREEK_ISOPSEPHY[key];
      breakdown.push({ char: ch, value: val });
      total += val;
    } else {
      breakdown.push({ char: ch, value: null });
    }
  }
  return { total, breakdown, system: 'Greek Isopsephy (Standard)' };
}

export function getGreekLetterValue(ch) {
  if (ch in GREEK_ISOPSEPHY) return GREEK_ISOPSEPHY[ch];
  const lower = ch.toLowerCase();
  return lower in GREEK_ISOPSEPHY ? GREEK_ISOPSEPHY[lower] : null;
}

export { GREEK_ISOPSEPHY, isGreekLetter };
