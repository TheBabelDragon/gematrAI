#!/usr/bin/env python3
"""Corpus → reverse-index pipeline.

1. Offline multi-source ingestion (PR #4 snapshots) → canonical segments
2. Shared gematrify calculation (same engines as interactive UI)
3. Deterministic reverse-index shards under corpus/generated/values/<system>/

Does not expand corpus scope or invent coverage.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sources import ingest_all, IngestionError  # noqa: E402
from sources.registry import default_snapshot_root  # noqa: E402
from build_tower import build_from_segments  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-source corpus → reverse index")
    ap.add_argument("--snapshots", type=Path, default=default_snapshot_root(ROOT))
    ap.add_argument("--out", type=Path, default=ROOT / "corpus" / "generated")
    ap.add_argument(
        "--segments-out",
        type=Path,
        default=ROOT / "corpus" / "generated" / "multisource_segments.json",
    )
    ap.add_argument("--phrase-max", type=int, default=2)
    ap.add_argument(
        "--allow-partial",
        action="store_true",
        help="Allow missing snapshots (not for CI)",
    )
    args = ap.parse_args()

    try:
        result = ingest_all(
            args.snapshots,
            fail_on_unavailable=not args.allow_partial,
        )
    except IngestionError as e:
        print(f"FAIL ingestion: {e}", file=sys.stderr)
        return 1

    segments = result["segments"]
    args.segments_out.parent.mkdir(parents=True, exist_ok=True)
    cleaned = [{k: v for k, v in s.items() if k != "ingested_at"} for s in segments]
    args.segments_out.write_text(
        json.dumps(cleaned, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    built = build_from_segments(segments, args.out, phrase_max=args.phrase_max)
    summary = {
        "ingestion": result["summary"],
        "index": {
            "buildId": built["manifest"]["buildId"],
            "segments_indexed": built["segments"],
            "token_rows": built["tokens"],
            "stats": built["stats"],
            "systems": built["manifest"]["systems"],
            "exhaustive": False,
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
