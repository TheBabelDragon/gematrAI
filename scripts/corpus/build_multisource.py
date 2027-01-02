#!/usr/bin/env python3
"""Multi-source corpus ingestion → deterministic segment JSON + manifest.

Offline-only: uses pinned snapshots under corpus/snapshots/.
Does not download remote corpora.

Failure policy:
  - missing_snapshot, error, or invalid adapter results fail the build
  - default run requires every configured source available
  - --sources must list only known IDs; every requested source is validated
  - no generated artifacts are written after a failed ingestion
  - fixture/test rows, empty production sources, missing/errored sources fail closed
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sources import ingest_all, ADAPTER_ORDER, IngestionError  # noqa: E402
from sources.registry import default_snapshot_root  # noqa: E402


def _stable_json(obj: object) -> str:
    """Byte-stable JSON: sorted keys, no wall-clock fields, trailing newline."""
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_segments(segments: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = []
    for seg in segments:
        s = {k: v for k, v in seg.items() if k != "ingested_at"}
        cleaned.append(s)
    path.write_text(_stable_json(cleaned), encoding="utf-8")


def write_manifest(summary: dict, stats: list[dict], path: Path) -> None:
    """Manifest is fully deterministic: no generated_at wall-clock timestamp."""
    stable_stats = []
    for st in stats:
        s = {k: v for k, v in st.items() if k not in ("ingested_at",)}
        stable_stats.append(s)
    payload = {
        "adapter_order": list(ADAPTER_ORDER),
        "disclaimer": (
            "Coverage is partial. Numerical equivalence is a property of the chosen "
            "mapping only; it does not establish semantic, theological, or causal relationships."
        ),
        "engine": "multisource-corpus-v0.1",
        "exhaustive": False,
        "sources": stable_stats,
        "summary": summary,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_stable_json(payload), encoding="utf-8")


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Ingest multi-source corpus snapshots")
    ap.add_argument("--snapshots", type=Path, default=default_snapshot_root(ROOT))
    ap.add_argument(
        "--sources",
        nargs="*",
        default=None,
        help="Optional subset of known source ids (all must be available)",
    )
    ap.add_argument(
        "--segments-out",
        type=Path,
        default=ROOT / "corpus" / "generated" / "multisource_segments.json",
    )
    ap.add_argument(
        "--manifest-out",
        type=Path,
        default=ROOT / "corpus" / "generated" / "multisource_manifest.json",
    )
    ap.add_argument(
        "--allow-partial",
        action="store_true",
        help="Do not fail on missing_snapshot/error (diagnostics only; not for CI)",
    )
    args = ap.parse_args()

    try:
        result = ingest_all(
            args.snapshots,
            enabled=args.sources,
            fail_on_unavailable=not args.allow_partial,
        )
    except IngestionError as e:
        print(f"FAIL: {e}", file=sys.stderr)
        if e.stats:
            print(_stable_json(e.stats), file=sys.stderr)
        return 1

    summary = result["summary"]
    if summary["total_records"] != summary["total_segments"]:
        print("FAIL: total_records != total_segments", file=sys.stderr)
        return 1
    if summary["total_records"] != len(result["segments"]):
        print("FAIL: summary total does not match segment list length", file=sys.stderr)
        return 1
    if summary["total_records"] == 0:
        print("FAIL: empty production sources (zero records ingested)", file=sys.stderr)
        return 1
    if summary.get("missing_snapshots"):
        print(
            f"FAIL: missing snapshots: {summary['missing_snapshots']}",
            file=sys.stderr,
        )
        return 1
    if summary.get("errored_sources"):
        print(
            f"FAIL: errored sources: {summary['errored_sources']}",
            file=sys.stderr,
        )
        return 1
    fixtures = [
        s
        for s in result["segments"]
        if str(s.get("kind") or "").lower() in ("fixture", "test")
    ]
    if fixtures:
        print(
            f"FAIL: {len(fixtures)} fixture/test record(s) in production ingestion; "
            f"examples={[x.get('ref') for x in fixtures[:3]]}",
            file=sys.stderr,
        )
        return 1

    write_segments(result["segments"], args.segments_out)
    write_manifest(summary, result["stats"], args.manifest_out)

    print(_stable_json(summary).rstrip())
    for s in result["stats"]:
        print(
            f"  {s['source_id']}: status={s.get('status')} "
            f"records={s.get('record_count')} rejected={s.get('rejected_count')}"
        )
    print(f"segments_sha256={file_digest(args.segments_out)}")
    print(f"manifest_sha256={file_digest(args.manifest_out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
