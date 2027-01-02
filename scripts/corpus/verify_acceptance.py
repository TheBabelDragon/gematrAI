#!/usr/bin/env python3
"""Source-driven acceptance: reverse packs must recover genuine ingested records.

Cases are derived from pinned multi-source snapshots + seed lexicon, not from
hand-inserted lookup fixtures. Production builds must not require fixture rows.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / "corpus" / "generated"

# Genuine / seed surface forms that the multi-source + seed pipeline must index.
# Values are computed by the Rust engine during corpus build; we only assert
# presence of the surface in the reverse pack for the expected system.
CASES = [
    # seed lexicon (kind=seed; may supplement but is identified as seed)
    ("hebrew-standard", 18, "חי"),
    ("hebrew-standard", 376, "שלום"),
    ("hebrew-standard", 13, "אהבה"),
    # wordnet / local english
    ("english-ordinal", 54, "love"),
    # greek local + greek snapshot (isopsephy)
    ("greek-isopsephy", 373, "λογος"),
]


def pack_for(val: int):
    if val < 100:
        return json.loads((GEN / "values_low.json").read_text(encoding="utf-8"))
    if val < 1000:
        return json.loads((GEN / "values_mid.json").read_text(encoding="utf-8"))
    raise SystemExit(f"value {val} needs shard lookup")


def main() -> int:
    if not (GEN / "manifest.json").is_file():
        print("FAIL: missing manifest")
        return 1
    manifest = json.loads((GEN / "manifest.json").read_text(encoding="utf-8"))
    st = manifest.get("stats") or {}
    failed = 0

    # Production builds must report zero fixture term slots.
    if st.get("fixture_term_slots", 0) not in (0, None):
        print(f"FAIL: fixture_term_slots={st.get('fixture_term_slots')} expected 0")
        failed += 1

    seg_kinds = st.get("segment_kind_counts") or {}
    if seg_kinds.get("fixture", 0) > 0:
        print(f"FAIL: segment_kind_counts.fixture={seg_kinds.get('fixture')} expected 0")
        failed += 1

    for sys_id, val, term in CASES:
        pack = pack_for(val)
        items = (pack.get(sys_id) or {}).get(str(val)) or []
        hits = [
            x
            for x in items
            if x.get("t") == term or x.get("s") == term
        ]
        if not hits:
            print(
                f"FAIL: exact {term!r} @ {sys_id}={val} missing; "
                f"have={[x.get('t') for x in items]}"
            )
            failed += 1
        else:
            hit = hits[0]
            kinds = hit.get("kinds") or ([hit.get("kind")] if hit.get("kind") else [])
            print(
                f"OK: exact {term!r} @ {sys_id}={val} "
                f"kinds={kinds} c={hit.get('c')} r={hit.get('r')}"
            )

    # Provenance: at least one genuine (non-seed-only) term should carry a ref
    # from multi-source ingestion (sefaria/local/gutenberg/greek/wordnet).
    low = json.loads((GEN / "values_low.json").read_text(encoding="utf-8"))
    mid = json.loads((GEN / "values_mid.json").read_text(encoding="utf-8"))
    with_ref = 0
    for pack in (low, mid):
        for _sys, valmap in pack.items():
            if not isinstance(valmap, dict):
                continue
            for _val, items in valmap.items():
                for it in items or []:
                    refs = it.get("r") or []
                    kinds = it.get("kinds") or ([it.get("kind")] if it.get("kind") else [])
                    if refs and any(k in ("text", "local", "lexicon", "source") for k in kinds):
                        with_ref += 1
    if with_ref < 1:
        print("FAIL: no genuine source term with provenance ref in packs")
        failed += 1
    else:
        print(f"OK: genuine provenance refs present (count={with_ref})")

    if failed:
        print(f"FAILED {failed}")
        return 1
    print("OK: source-driven acceptance passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
