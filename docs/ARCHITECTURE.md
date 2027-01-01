# gematrAI architecture — authentic calculation pipeline

## Authority

**Rust is the sole authority for numerical values.**

| Layer | Role |
|-------|------|
| `gematra-ciphers` | Exact letter maps for seven systems (registry v1) |
| `gematra-unicode` | Script detection, NFC/NFD policy, niqqud/diacritic handling |
| `gematra-core` | Character-level and word-level calculation + provenance |
| `gematra-corpus` | Tokenize → compile → reverse index |
| `gematra-cli` | Native `gematra` binary (`calc`, `batch`, `fixtures`) |
| `gematra-wasm` | Same engine compiled to WebAssembly for the browser |

Python may prepare source text, validate JSON, and orchestrate builds.
Python must **not** independently compute authoritative totals for committed
corpus artifacts. Use `scripts/corpus/build_with_rust.py`.

JavaScript `gematria/*.js` is legacy display/reference only. The browser
loads WASM via `js/engine-adapter.js` and **refuses silent JS fallback**.

## Pipeline

```
Original source text
    → corpus ingestion (adapters: sefaria, wordnet, gutenberg, greek, local)
    → language-aware normalization (keep original alongside normalized form)
    → Rust compilation (per-system letter values → total + breakdown)
    → canonical calculated records (text, source, system, value, provenance)
    → reverse index (value → matching records)
    → browser exploration (WASM live calc + static reverse packs)
```

## Language-specific rules

| Language | Normalization for calculation | Notes |
|----------|-------------------------------|-------|
| Hebrew | NFKC, strip niqqud, **keep finals** | Standard vs Gadol differ on finals; Katan is letter-wise digital root then sum |
| Greek | NFD strip combining, lower; final sigma = 200 | Isopsephy classical map |
| English | letters only, case-insensitive | Ordinal A=1..Z=26; Reduction/Pythagorean mod-9 style |

Competing systems are never merged. Original input is preserved in results.

## Regression checks (not sources of truth)

Previously observed results are **independent checks** in `gematra-fixtures`.
The engine must discover them from original text via letter maps — never from
seed lexicons, reverse-index shards, or acceptance packs inserted only to make
a lookup pass.

| Input | System | Expected total | Where enforced |
|-------|--------|----------------|----------------|
| `nothingness` | english-ordinal | 144 | Rust fixtures / CLI `gematra fixtures` only |
| `herro prease` | english-ordinal | 128 | fixtures |
| `שלום` | hebrew-standard | 376 | fixtures |
| `שלום` | hebrew-katan | 16 (letter-wise) | fixtures |
| `חי` | hebrew-standard | 18 | fixtures + authentic seed |
| `λόγος` | greek-isopsephy | 373 | fixtures + authentic seed |

**Corpus inclusion requires genuine source material and provenance.** A desired
regression result is not a reason to seed the production lexicon or write a
value shard by hand. Reverse indexes are outputs of Rust compilation over
source segments — never hand-authored lookup tables.

## Browser

1. `app.js` calls `initEngine('../wasm/')`.
2. On success, dashboard uses `calculateAllForDashboard` / `calculateOne`.
3. On failure, UI shows error — **no JS calculation path**.

WASM artifacts are produced by CI (`static.yml` and `rust.yml`) via
`wasm-bindgen`. Local: see `wasm/README.md`.

## Versions stamped on every result

- `engine_version` (gematra-core)
- `cipher_registry_version` (gematra-ciphers)
- `unicode_policy_version` (gematra-unicode)

## BabelStack interop

Cross-repository pipeline design (BabelPrime → Babel22 → gematrAI) lives in
[BABELSTACK_PIPELINE.md](./BABELSTACK_PIPELINE.md). Classical gematria authority
remains this engine; interchange uses **BabelStackTrace** v1
(`docs/schemas/babelstack-trace-v1.schema.json`).
