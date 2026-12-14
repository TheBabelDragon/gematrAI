# Multi-source Corpus Engine

GematrAI indexes text from **independent, licensed sources**. Sefaria remains supported but is not the exclusive provider.

## Supported sources

| Source ID   | Languages | License (summary)              | Snapshot path                    |
|------------|-----------|--------------------------------|----------------------------------|
| `sefaria`  | Hebrew    | Public Domain (text-only PD)   | `corpus/snapshots/sefaria/`      |
| `wordnet`  | English   | WordNet 3.0 License            | `corpus/snapshots/wordnet/`      |
| `gutenberg`| English   | Public Domain (per work)       | `corpus/snapshots/gutenberg/`    |
| `greek`    | Greek     | PD / source-specific           | `corpus/snapshots/greek/`        |
| `local`    | any       | User-declared per record       | `corpus/snapshots/local/`        |

CI uses **pinned local snapshots only**. No arbitrary network downloads.

**Coverage is partial.** Manifests set `exhaustive: false`.

## Canonical record schema (v1.1)

| Field | Description |
|-------|-------------|
| `record_id` | `{source_id}:{content_hash}` |
| `content_hash` | SHA-256 prefix of `source_id|source_document|passage_ref|original_text` (no timestamps) |
| `original_text` | Exact source surface (never overwritten) |
| `normalized_text` | Language-aware calculation form |
| `language` / `script` | ISO 639-1 / ISO 15924 |
| `source_id` / `source_version` | Adapter identity |
| `license` / `attribution` / `source_url` | Provenance |
| `tokenization` | Surface/normalized tokens |
| `ingested_at` | Metadata only — excluded from fingerprints |

## Adapter contract

Validate input; report availability; report accepted and rejected records; preserve licensing; deterministic offline execution. **Missing snapshot → `status=missing_snapshot`**, never silent successful empty.

## Registry

`scripts/corpus/sources/registry.py` — deterministic order, source selection, combined ingestion, provenance-preserving dedup, stats, manifests.

## Normalization

| Language | Calculation form |
|----------|------------------|
| English | NFKC, letters only, case fold |
| Hebrew | NFKC, strip niqqud, keep finals |
| Greek | NFD strip combining → NFKC, final sigma → medial, lower |

## Offline build

```bash
python3 scripts/corpus/build_multisource.py
python3 scripts/tests/test_multisource.py -v
python3 scripts/tests/test_corpus.py -v
```

## Adding a new source

1. Implement `CorpusAdapter` with `ingest()` under `scripts/corpus/sources/`.
2. Register in `discover_adapters` and `ADAPTER_ORDER`.
3. Pin snapshot under `corpus/snapshots/<id>/`.
4. Document license; add tests.
