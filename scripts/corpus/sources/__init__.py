"""Multi-source corpus adapters for gematrAI Corpus Engine v0.1.

Each adapter yields CanonicalRecord instances from a pinned local snapshot
or fixture. Adapters never invent coverage; missing snapshots yield zero records.
"""

from .base import AdapterMeta, CanonicalRecord, CorpusAdapter
from .registry import discover_adapters, load_all_records

__all__ = [
    "AdapterMeta",
    "CanonicalRecord",
    "CorpusAdapter",
    "discover_adapters",
    "load_all_records",
]
