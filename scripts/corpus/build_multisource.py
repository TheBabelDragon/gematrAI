#!/usr/bin/env python3
"""Multi-source corpus ingestion → segment JSON → optional tower build.

Offline-only: uses pinned snapshots under corpus/snapshots/.
Does not download remote corpora.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sources import ingest_all, ADAPTER_ORDER  # noqa: E402
from sources.registry import default_snapshot_root  # noqa: E402


def write_segments(segments: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(segments, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_manifest(summary: dict, stats: list[dict], path: Path) -> None:
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engine": "multisource-corpus-v0.1",
        "exhaustive": False,
        "adapter_order": list(ADAPTER_ORDER),
        "summary": summary,
        "sources": stats,
        "disclaimer": (
            "Coverage is partial. Numerical equivalence is a property of the chosen "
            "mapping only; it does not establish semantic, theological, or causal relationships."
        ),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Ingest multi-source corpus snapshots")
    ap.add_argument("--snapshots", type=Path, default=default_snapshot_root(ROOT))
    ap.add_argument("--sources", nargs="*", default=None)
    ap.add_argument("--segments-out", type=Path, default=ROOT / "corpus" / "generated" / "multisource_segments.json")
    ap.add_argument("--manifest-out", type=Path, default=ROOT / "corpus" / "generated" / "multisource_manifest.json")
    ap.add_argument("--phrase-max", type=int, default=4)
    ap.add_argument("--build-tower", action="store_true")
    args = ap.parse_args()

    result = ingest_all(args.snapshots, enabled=args.sources)
    write_segments(result["segments"], args.segments_out)
    write_manifest(result["summary"], result["stats"], args.manifest_out)

    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    for s in result["stats"]:
        print(f"  {s['source_id']}: status={s.get('status')} records={s.get('record_count')} rejected={s.get('rejected_count')}")
        if s.get("status") == "missing_snapshot":
            print(f"    ERROR: missing snapshot (not empty success): {s.get('error')}")

    if args.build_tower:
        from build_tower import process_segments, pack_low_mid
        from build_indexes import build_indexes, write_shards
        build_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        tokens, phrases, n = process_segments(result["segments"], build_id, phrase_max=args.phrase_max)
        out_dir = ROOT / "corpus" / "generated"
        data = build_indexes(tokens, phrases)
        write_shards(data, out_dir)
        pack_low_mid(data.get("shards") or data, out_dir)
        print(f"tower: segments_processed={n} tokens={len(tokens)} phrases={len(phrases)}")

    if args.sources:
        missing = result["summary"].get("missing_snapshots") or []
        if missing:
            print(f"FAIL: missing snapshots for: {missing}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
