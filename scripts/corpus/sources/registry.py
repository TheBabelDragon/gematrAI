"""Discover and load all configured corpus adapters.

Registry is the single entry point for configured sources:
  - individual source selection
  - combined ingestion
  - deterministic ordering
  - provenance-preserving deduplication
  - source-level statistics
  - explicit error reporting
  - reproducible manifests
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .base import CanonicalRecord, CorpusAdapter, IngestionResult
from .sefaria import SefariaAdapter
from .wordnet import WordNetAdapter
from .gutenberg import GutenbergAdapter
from .greek import GreekAdapter
from .local import LocalAdapter

ADAPTER_ORDER = ("sefaria", "wordnet", "gutenberg", "greek", "local")


def default_snapshot_root(repo_root: Path) -> Path:
    return repo_root / "corpus" / "snapshots"


def discover_adapters(snapshot_root: Path) -> list[CorpusAdapter]:
    root = Path(snapshot_root)
    adapters = [
        SefariaAdapter(root / "sefaria"),
        WordNetAdapter(root / "wordnet"),
        GutenbergAdapter(root / "gutenberg"),
        GreekAdapter(root / "greek"),
        LocalAdapter(root / "local"),
    ]
    by_id = {a.meta.id: a for a in adapters}
    return [by_id[i] for i in ADAPTER_ORDER if i in by_id]


def _dedupe_provenance_preserving(
    records: list[CanonicalRecord],
) -> tuple[list[CanonicalRecord], list[dict[str, Any]]]:
    seen: dict[str, CanonicalRecord] = {}
    ordered: list[CanonicalRecord] = []
    duplicates: list[dict[str, Any]] = []
    for r in records:
        key = r.content_hash
        if key in seen:
            prev = seen[key]
            duplicates.append({
                "content_hash": key,
                "kept_record_id": prev.record_id,
                "dropped_record_id": r.record_id,
                "source_id": r.source_id,
                "passage_ref": r.passage_ref,
                "original_text": r.original_text[:80],
            })
            continue
        seen[key] = r
        ordered.append(r)
    return ordered, duplicates


def load_all_records(
    snapshot_root: Path,
    enabled: Optional[list[str]] = None,
) -> tuple[list[CanonicalRecord], list[dict[str, Any]]]:
    adapters = discover_adapters(snapshot_root)
    records: list[CanonicalRecord] = []
    stats: list[dict[str, Any]] = []
    for adapter in adapters:
        if enabled is not None and adapter.meta.id not in enabled:
            stats.append({**adapter.stats([]), "skipped": True, "available": False, "status": "skipped"})
            continue
        result = adapter.ingest()
        st = result.to_stats(adapter.meta)
        if result.status == "missing_snapshot":
            st["status"] = "missing_snapshot"
            st["available"] = False
        stats.append(st)
        records.extend(result.records)
    records, dupes = _dedupe_provenance_preserving(records)
    records.sort(key=lambda r: r.record_id)
    for st in stats:
        st.setdefault("duplicates_reported_globally", len(dupes))
    return records, stats


def ingest_all(
    snapshot_root: Path,
    enabled: Optional[list[str]] = None,
) -> dict[str, Any]:
    records, stats = load_all_records(snapshot_root, enabled=enabled)
    by_source: dict[str, int] = {}
    rejected_total = 0
    missing = []
    for s in stats:
        by_source[s["source_id"]] = s.get("record_count", 0)
        rejected_total += s.get("rejected_count", 0)
        if s.get("status") == "missing_snapshot":
            missing.append(s["source_id"])
    segments = [r.to_segment() for r in records]
    return {
        "records": records,
        "segments": segments,
        "stats": stats,
        "summary": {
            "total_records": len(records),
            "total_segments": len(segments),
            "per_source": by_source,
            "rejected_total": rejected_total,
            "missing_snapshots": missing,
            "exhaustive": False,
            "record_version": "1.1",
        },
    }
