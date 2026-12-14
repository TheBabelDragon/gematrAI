"""Discover and load all configured corpus adapters.

Registry is the single entry point for configured sources:
  - individual source selection (unknown IDs rejected)
  - combined ingestion
  - deterministic ordering
  - provenance-preserving deduplication
  - source-level statistics
  - explicit error reporting (missing_snapshot / error are failures)
  - reproducible manifests
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .base import CanonicalRecord, CorpusAdapter, IngestionResult, validate_canonical_record
from .sefaria import SefariaAdapter
from .wordnet import WordNetAdapter
from .gutenberg import GutenbergAdapter
from .greek import GreekAdapter
from .local import LocalAdapter

ADAPTER_ORDER = ("sefaria", "wordnet", "gutenberg", "greek", "local")
KNOWN_SOURCE_IDS = frozenset(ADAPTER_ORDER)

FAILURE_STATUSES = frozenset({"missing_snapshot", "error", "invalid"})


class IngestionError(Exception):
    """Raised when ingestion fails due to missing/error sources or unknown IDs."""

    def __init__(self, message: str, stats: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.stats = stats or []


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


def validate_source_ids(enabled: list[str] | None) -> None:
    if enabled is None:
        return
    unknown = sorted({s for s in enabled if s not in KNOWN_SOURCE_IDS})
    if unknown:
        raise IngestionError(
            f"unknown source id(s): {', '.join(unknown)}; "
            f"known: {', '.join(ADAPTER_ORDER)}"
        )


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
    duplicates.sort(key=lambda d: (d["source_id"], d["content_hash"], d["dropped_record_id"]))
    return ordered, duplicates


def _stable_stats(stats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for s in stats:
        s = dict(s)
        rejected = s.get("rejected") or []
        if isinstance(rejected, list):
            s["rejected"] = sorted(
                rejected,
                key=lambda r: (
                    r.get("reason", ""),
                    r.get("passage_ref", ""),
                    r.get("detail", ""),
                ),
            )
        out.append(s)
    order = {sid: i for i, sid in enumerate(ADAPTER_ORDER)}
    out.sort(key=lambda s: (order.get(s.get("source_id", ""), 999), s.get("source_id", "")))
    return out


def load_all_records(
    snapshot_root: Path,
    enabled: Optional[list[str]] = None,
    *,
    fail_on_unavailable: bool = True,
) -> tuple[list[CanonicalRecord], list[dict[str, Any]]]:
    validate_source_ids(enabled)
    adapters = discover_adapters(snapshot_root)
    records: list[CanonicalRecord] = []
    stats: list[dict[str, Any]] = []
    failures: list[str] = []

    for adapter in adapters:
        if enabled is not None and adapter.meta.id not in enabled:
            stats.append({
                **adapter.stats([]),
                "skipped": True,
                "available": False,
                "status": "skipped",
            })
            continue
        result = adapter.ingest()
        st = result.to_stats(adapter.meta)
        if result.status in FAILURE_STATUSES:
            st["status"] = result.status
            st["available"] = False if result.status == "missing_snapshot" else result.available
            failures.append(f"{adapter.meta.id}:{result.status}:{result.error or 'n/a'}")
        valid_records: list[CanonicalRecord] = []
        for r in result.records:
            err = validate_canonical_record(r)
            if err:
                st.setdefault("rejected", [])
                if isinstance(st["rejected"], list):
                    st["rejected"].append({
                        "reason": "invalid_canonical_record",
                        "source_id": r.source_id,
                        "passage_ref": r.passage_ref,
                        "detail": err,
                    })
                st["rejected_count"] = st.get("rejected_count", 0) + 1
                failures.append(f"{adapter.meta.id}:invalid_record:{err}")
            else:
                valid_records.append(r)
        st["record_count"] = len(valid_records)
        stats.append(st)
        records.extend(valid_records)

    records, dupes = _dedupe_provenance_preserving(records)
    records.sort(key=lambda r: r.record_id)
    stats = _stable_stats(stats)
    for st in stats:
        st["duplicates_reported_globally"] = len(dupes)

    if fail_on_unavailable and failures:
        raise IngestionError(
            "ingestion failed: " + "; ".join(failures),
            stats=stats,
        )
    return records, stats


def ingest_all(
    snapshot_root: Path,
    enabled: Optional[list[str]] = None,
    *,
    fail_on_unavailable: bool = True,
) -> dict[str, Any]:
    records, stats = load_all_records(
        snapshot_root, enabled=enabled, fail_on_unavailable=fail_on_unavailable
    )
    by_source: dict[str, int] = {}
    rejected_total = 0
    missing = []
    errored = []
    for s in stats:
        if s.get("status") == "skipped":
            continue
        by_source[s["source_id"]] = s.get("record_count", 0)
        rejected_total += s.get("rejected_count", 0)
        if s.get("status") == "missing_snapshot":
            missing.append(s["source_id"])
        if s.get("status") == "error":
            errored.append(s["source_id"])
    by_source_ordered = {k: by_source[k] for k in ADAPTER_ORDER if k in by_source}
    for k in sorted(by_source):
        if k not in by_source_ordered:
            by_source_ordered[k] = by_source[k]
    segments = [r.to_segment() for r in records]
    return {
        "records": records,
        "segments": segments,
        "stats": stats,
        "summary": {
            "total_records": len(records),
            "total_segments": len(segments),
            "per_source": by_source_ordered,
            "rejected_total": rejected_total,
            "missing_snapshots": missing,
            "errored_sources": errored,
            "exhaustive": False,
            "record_version": "1.1",
        },
        "ok": len(missing) == 0 and len(errored) == 0,
    }
