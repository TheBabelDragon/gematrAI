# Multi-source Corpus Engine v0.1

GematrAI indexes text from **independent, licensed sources**. Sefaria remains supported but is not the exclusive provider.

## Supported sources (v0.1)

| Source ID   | Languages | License (summary)              | Snapshot path                    |
|------------|-----------|--------------------------------|----------------------------------|
| `sefaria`  | Hebrew    | Public Domain (text-only PD)   | `corpus/snapshots/sefaria/`      |
| `wordnet`  | English   | WordNet 3.0 License            | `corpus/snapshots/wordnet/`      |
| `gutenberg`| English   | Public Domain (per work)       | `corpus/snapshots/gutenberg/`    |
| `greek`    | Greek     | PD / source-specific           | `corpus/snapshots/greek/`        |
| `local`    | any       | User-declared per record       | `corpus/snapshots/local/`        |

CI and default builds use **pinned local snapshots only**. No arbitrary network downloads.

**Coverage is partial.** Manifests set `exhaustive: false`. Do not claim full Tanakh, full WordNet, or full Gutenberg from these snapshots.

## Canonical record

Each ingested unit is a versioned `CanonicalRecord`:

- Stable `record_id` and `content_hash`
- `original_text` (never overwritten)
- `normalized_text` (calculation form only)
- Language, script, source id, document, passage ref
- Attribution, license, ingestion timestamp, tokenization metadata

## Build

```bash
python3 scripts/corpus/build_multisource.py --phrase-max 4
python3 scripts/tests/test_multisource.py -v
```

## Phrase indexing

Contiguous multiword phrases are indexed with configurable max length (`--phrase-max`, default **4**).

## Limitations (v0.1)

- Snapshots are small deterministic fixtures suitable for CI and demos.
- Full Sefaria / Gutenberg / WordNet corpora are not bundled.
- Greek coverage is a polytonic sample, not a complete classical corpus.
