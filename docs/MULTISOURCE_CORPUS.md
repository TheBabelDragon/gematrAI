# Multi-source Corpus Engine

GematrAI indexes text from **independent, licensed sources**. Sefaria remains supported but is not the exclusive provider.

**Coverage is partial.** Snapshots are small deterministic fixtures for CI and demos. Manifests always set `exhaustive: false`. Do not claim full Tanakh, WordNet, or Gutenberg coverage from these pins.

## Supported sources

| Source ID   | Languages | License (summary)              | Snapshot path                    |
|------------|-----------|--------------------------------|----------------------------------|
| `sefaria`  | Hebrew    | Public Domain (text-only PD)   | `corpus/snapshots/sefaria/`      |
| `wordnet`  | English   | WordNet 3.0 License            | `corpus/snapshots/wordnet/`      |
| `gutenberg`| English   | Public Domain (per work)       | `corpus/snapshots/gutenberg/`    |
| `greek`    | Greek     | PD / source-specific           | `corpus/snapshots/greek/`        |
| `local`    | any       | User-declared per record       | `corpus/snapshots/local/`        |

CI uses **pinned local snapshots only**. No network downloads in ordinary builds.

## Failure behavior

| Condition | Result |
|-----------|--------|
| `missing_snapshot` | Build **fails**; no segments/manifest written |
| Adapter `error` (bad JSON, etc.) | Build **fails**; diagnostics on stderr |
| Unknown `--sources` id | Build **fails** before ingestion |
| Explicit `--sources` includes unavailable id | Build **fails** |
| Invalid canonical record | Record rejected; contributes to failure diagnostics |
| `--allow-partial` | Diagnostics only; **not** for CI |

Default ingestion requires **every configured source** to be available. Status `missing_snapshot` is never treated as a successful empty corpus.

## Reproducibility guarantees

- Segment and manifest JSON use `sort_keys=True` and stable record ordering (`record_id`).
- Wall-clock fields such as `generated_at` / `ingested_at` are **excluded** from written artifacts.
- Identical snapshots + configuration → **byte-identical** `multisource_segments.json` and `multisource_manifest.json`.
- Manifest `sources` is populated from actual ingestion statistics; totals match segment count.

## Canonical record (v1.1)

Stable `record_id` / `content_hash` (no timestamps in fingerprint), exact `original_text`, language-aware `normalized_text`, ISO language/script, source identity, license, attribution. Validation rejects empty text, missing license/attribution, invalid language/script, or hash mismatch — without silently repairing provenance.

## Normalization

| Language | Calculation form |
|----------|------------------|
| English | NFKC, letters only, case fold |
| Hebrew | NFKC, strip niqqud, keep finals |
| Greek | NFD strip combining → NFKC, final sigma → medial, lower |

## Build and test commands

```bash
python3 scripts/tests/test_multisource.py -v
python3 scripts/tests/test_corpus.py -v
python3 scripts/corpus/build_multisource.py
# Optional subset (all listed must be available):
python3 scripts/corpus/build_multisource.py --sources sefaria local
```

CI workflow: `.github/workflows/multisource-corpus.yml` (foundation tests, offline build, deterministic rebuild comparison, fail-closed missing-source check, Rust engine tests).

## Adding a new source

1. Implement `CorpusAdapter.ingest()` under `scripts/corpus/sources/`.
2. Register in `discover_adapters` and `ADAPTER_ORDER`.
3. Pin offline snapshot under `corpus/snapshots/<id>/`.
4. Document license; extend tests.

## Artifact policy

Checked-in under `corpus/generated/`:

| File | Policy |
|------|--------|
| `multisource_manifest.json` | **Committed** reference: deterministic, no timestamps, five source-stat entries |
| `multisource_segments.json` | **Build-only** (not committed). Produced by `build_multisource.py` for local/CI use |

The committed manifest must match `python3 scripts/corpus/build_multisource.py` output byte-for-byte. `TestCommittedArtifacts` enforces this. Do not hand-edit the manifest; regenerate with the builder after snapshot changes.

Tower artifacts (`manifest.json`, `values/`, etc.) remain separate and are produced by `build_tower.py`, not this multi-source path.
