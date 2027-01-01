# BabelStack pipeline — BabelPrime → Babel22 → gematrAI

**Status:** design intent / interchange contract v0.1  
**Branch:** `feat/babelstack-pipeline-interop-v0.1`  
**Principle:** independent repositories, shared reversible trace — not three overlapping engines.

## Intent

BabelStack should move **without information loss** along:

```
mathematical structure  →  symbolic representation  →  linguistic analysis
        ↑________________________ reversible trace ________________________↓
```

| Stage | Repository | Specialized capability |
|-------|------------|------------------------|
| Math source | **BabelPrime** | Factorization, primality, verified numerical research; structures that *motivate* or *index* the 72-triad lattice and related objects |
| Bridge | **Babel22** (`babel22` crate in BabelPrime workspace) | Triad interpretation, Base22 encoding, angelic pair tables, structured numerical interchange |
| Linguistic / classical gematria | **gematrAI** | Seven-system Rust calculation authority, multi-source corpus, reverse-value lookup, WASM parity |

Each system remains **sovereign** in its domain. gematrAI does not reimplement Base22 or triad evolution. Babel22 does not become the authority for Hebrew Standard / Greek Isopsephy / English Ordinal totals used in the gematrAI corpus. BabelPrime does not calculate gematria.

## Authority boundaries

| Concern | Authority | Must not |
|---------|-----------|----------|
| Classical letter values (7 systems) | gematrAI `gematra-ciphers` + `gematra-core` | Babel22 or Python must not claim production totals |
| Unicode / niqqud / finals policy | gematrAI `gematra-unicode` | Competing normalization in interop adapters |
| Corpus reverse index | gematrAI `gematra-corpus` | Hand-authored value shards “for pipeline convenience” |
| 22-letter order, finals map for angelic domain | Babel22 `alphabet` | gematrAI inventing a parallel 22-letter production map |
| Base22 codec | Babel22 `base22` (`BASE22_VERSION`) | gematrAI implementing a second Base22 |
| Angelic pair table | Babel22 `angelic` (from BabelCompiler reference) | Silent reordering or invented pairs |
| 72 triads + lattice experiment | Babel22 `triad_field` | Treating simulation output as physical proof |
| Factorization / primality | BabelPrime core | Mixing factor results into gematria totals |

**Babel22 `gematria` module** is scoped to the angelic / 22-symbol domain. When a pipeline step needs **classical** multi-system analysis or reverse corpus search, it **calls gematrAI** (CLI, library, or WASM), carrying a trace envelope—not a second set of letter maps inside Babel22.

## Data flow

```
BabelPrime (optional upstream)
    structural IDs, verified integers, job/run metadata
         │
         ▼
Babel22
    triad ∈ TRIADS[0..71]  (text, index, row, col)
    Base22 encode/decode   (versioned)
    optional angelic frame
         │
         │  BabelStackTrace v1  (JSON)
         ▼
gematrAI
    calculate (system_id → total + breakdown + engine stamps)
    reverse lookup (value → corpus terms + provenance)
         │
         ▼
enriched BabelStackTrace
    triad + base22 + calculation + corpus hits
    fully reversible to origins
```

## Traceability requirement

Every pipeline **result** that leaves a stage boundary must be embeddable in a **BabelStackTrace** (schema: `docs/schemas/babelstack-trace-v1.schema.json`) such that a consumer can recover:

1. **Triad origin** — index `0..71`, triad string, lattice `(row, col)` when applicable  
2. **Base22 representation** — encoded form + `base22_version`  
3. **Calculation system** — gematrAI `system_id` (e.g. `hebrew-standard`)  
4. **Engine stamps** — `engine_version`, `cipher_registry_version`, `unicode_policy_version`  
5. **Optional corpus hits** — term, kinds, source refs (from gematrAI index, not invented)  
6. **Component versions** — which BabelPrime / Babel22 / gematrAI revisions participated  

Reversibility means: given a complete trace, another party can re-run the same gematrAI calculation on the same text under the same system and obtain the same total, and can map the triad index back to `TRIADS[index]` in Babel22.

## Interop contracts (v0.1)

### 1. Value handoff (Babel22 → gematrAI)

Input to gematrAI is always **text** (and optional language hint), never a precomputed classical total from Babel22.

```json
{
  "text": "שלום",
  "language_hint": "he",
  "systems": ["hebrew-standard", "hebrew-katan"],
  "trace_ref": "optional-parent-trace-id"
}
```

Output attaches gematrAI provenance to the parent trace.

### 2. Reverse path (gematrAI → symbolic context)

A reverse-lookup hit may be annotated with triad candidates only when an explicit **mapping table** or **search policy** is versioned and cited in the trace. v0.1 does **not** require automatic triad assignment for every corpus term.

### 3. Schema identity

| Field | Meaning |
|-------|---------|
| `schema` | `"babelstack-trace"` |
| `schema_version` | `"1"` |
| `trace_id` | stable UUID or content-addressed id |
| `created_at` | ISO-8601 UTC |

### 4. Non-goals for v0.1

- Merging Babel22 and gematrAI into one crate  
- Replacing gematrAI letter maps with angelic pairs  
- Shipping triad-field simulation inside gematrAI  
- Claiming numerical equivalence implies semantic or theological identity  

## Repository responsibilities checklist

**BabelPrime**

- [ ] Export stable run/job metadata usable as `upstream` in a trace  
- [ ] Keep factorization APIs free of gematria side effects  

**Babel22**

- [ ] Publish `TRIADS`, `BASE22_VERSION`, and triad index helpers as the symbolic source of truth  
- [ ] Emit or accept BabelStackTrace fragments for triad + Base22  
- [ ] Document that classical multi-system totals defer to gematrAI  

**gematrAI**

- [ ] Accept external text with optional trace attachment (CLI / future API)  
- [ ] Stamp every calculation with engine + cipher + unicode versions  
- [ ] Validate inbound traces against `babelstack-trace-v1` when present  
- [ ] Never write production index entries solely to satisfy triad pipeline demos  

## Validation

```bash
python3 scripts/interop/validate_trace.py schemas/examples/babelstack-trace.example.json
```

## Related documents

- [ARCHITECTURE.md](./ARCHITECTURE.md) — gematrAI internal authority  
- [RUST_ENGINE.md](./RUST_ENGINE.md) — calculation engine  
- [MULTISOURCE_CORPUS.md](./MULTISOURCE_CORPUS.md) — corpus provenance  
- Babel22 crate README (BabelPrime `crates/babel22`) — Base22, triads, angelic domain  
