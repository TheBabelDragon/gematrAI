"""Discover and load all configured corpus adapters."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import CanonicalRecord, CorpusAdapter
from .sefaria import SefariaAdapter
from .wordnet import WordNetAdapter
from .gutenberg import GutenbergAdapter
from .greek import GreekAdapter
from .local import LocalAdapter


def default_snapshot_root(repo_root: Path) -> Path:
    return repo_root / "corpus" / "snapshots"


def discover_adapters(snapshot_root: Path) -> list[CorpusAdapter]:
    root = Path(snapshot_root)
    return [
        SefariaAdapter(root / "sefaria"),
        WordNetAdapter(root / "wordnet"),
        GutenbergAdapter(root / "gutenberg"),
        GreekAdapter(root / "greek"),
        LocalAdapter(root / "local"),
    ]


def load_all_records(
    snapshot_root: Path,
    enabled: list[str] | None = None,
) -> tuple[list[CanonicalRecord], list[dict[str, Any]]]:
    adapters = discover_adapters(snapshot_root)
    records: list[CanonicalRecord] = []
    stats: list[dict[str, Any]] = []
    for adapter in adapters:
        if enabled is not None and adapter.meta.id not in enabled:
            stats.append({**adapter.stats([]), "skipped": True, "available": False})
            continue
        if not adapter.available():
            stats.append(adapter.stats([]))
            continue
        recs = adapter.load()
        records.extend(recs)
        stats.append(adapter.stats(recs))
    records.sort(key=lambda r: r.record_id)
    return records, stats
