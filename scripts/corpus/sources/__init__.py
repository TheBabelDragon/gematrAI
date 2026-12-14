"""Multi-source corpus adapters for gematrAI Corpus Engine.

Each adapter yields CanonicalRecord instances from a pinned local snapshot
or fixture. Adapters never invent coverage; missing snapshots yield
status=missing_snapshot and cause build failure by default.
"""

from .base import (
    AdapterMeta,
    CanonicalRecord,
    CorpusAdapter,
    IngestionResult,
    RejectedRecord,
    CORPUS_RECORD_VERSION,
    stable_content_hash,
    validate_canonical_record,
)
from .registry import (
    discover_adapters,
    load_all_records,
    ingest_all,
    ADAPTER_ORDER,
    KNOWN_SOURCE_IDS,
    IngestionError,
)

__all__ = [
    "AdapterMeta",
    "CanonicalRecord",
    "CorpusAdapter",
    "IngestionResult",
    "RejectedRecord",
    "CORPUS_RECORD_VERSION",
    "stable_content_hash",
    "validate_canonical_record",
    "discover_adapters",
    "load_all_records",
    "ingest_all",
    "ADAPTER_ORDER",
    "KNOWN_SOURCE_IDS",
    "IngestionError",
]
