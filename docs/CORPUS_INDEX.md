# Corpus → Reverse Index

Connects the multi-source corpus engine to gematria calculation and reverse lookup.

## Pipeline

```
snapshots → adapters → canonical segments
        → tokenize / normalize
        → gematrify (same engines as UI)
        → value-to-record shards
        → browser lookup_core
```

Build:

```bash
python3 scripts/corpus/build_corpus_index.py
# or stepwise:
python3 scripts/corpus/build_multisource.py
python3 scripts/corpus/build_tower.py --segments corpus/generated/multisource_segments.json
```

## Index schema (v1.2)

Per-system shards: `corpus/generated/values/<system>/<bucket>.json`

Each hit may include `t`, `s`, `c`, `r`, `b`, `lic`, plus provenance `src`, `id`, `attr`.

Systems never share shard namespaces. Coverage is **partial** (`exhaustive: false`).

## Lookup

UI reverse value form uses `js/lookup_core.js` over packs and shards.

Example: English Ordinal **144** indexes `nothingness` (local acceptance fixture) with source provenance.

## Tests

```bash
python3 scripts/tests/test_corpus_index.py -v
python3 scripts/tests/test_multisource.py -v
python3 scripts/tests/test_corpus.py -v
```
