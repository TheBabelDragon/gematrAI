"""Canonical corpus record and adapter interface."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


CORPUS_RECORD_VERSION = "1"


@dataclass
class AdapterMeta:
    id: str
    name: str
    languages: list[str]
    license: str
    attribution: str
    version: str
    description: str
    offline_only: bool = True
    snapshot_path: str = ""


@dataclass
class CanonicalRecord:
    record_id: str
    original_text: str
    normalized_text: str
    language: str
    script: str
    source_id: str
    source_document: str
    passage_ref: str
    attribution: str
    license: str
    tokenization: dict[str, Any] = field(default_factory=dict)
    ingested_at: str = ""
    content_hash: str = ""
    kind: str = "text"
    notes: str = ""
    source_url: str = ""
    book: str = ""

    def __post_init__(self) -> None:
        if not self.ingested_at:
            self.ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not self.content_hash:
            payload = f"{self.source_id}|{self.passage_ref}|{self.original_text}"
            self.content_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
        if not self.record_id:
            self.record_id = f"{self.source_id}:{self.content_hash}"

    def to_segment(self) -> dict[str, Any]:
        return {
            "id": self.record_id,
            "ref": self.passage_ref,
            "book": self.book or self.source_document,
            "language": self.language,
            "text_original": self.original_text,
            "text": self.original_text,
            "license": self.license,
            "sourceUrl": self.source_url,
            "kind": self.kind,
            "notes": self.notes,
            "source_id": self.source_id,
            "attribution": self.attribution,
            "content_hash": self.content_hash,
            "normalized_text": self.normalized_text,
            "script": self.script,
        }

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["record_version"] = CORPUS_RECORD_VERSION
        return d


class CorpusAdapter:
    meta: AdapterMeta

    def __init__(self, snapshot_root: Path):
        self.snapshot_root = Path(snapshot_root)

    def available(self) -> bool:
        raise NotImplementedError

    def load(self) -> list[CanonicalRecord]:
        raise NotImplementedError

    def stats(self, records: Optional[list[CanonicalRecord]] = None) -> dict[str, Any]:
        recs = records if records is not None else (self.load() if self.available() else [])
        return {
            "source_id": self.meta.id,
            "name": self.meta.name,
            "license": self.meta.license,
            "version": self.meta.version,
            "available": self.available(),
            "record_count": len(recs),
            "languages": sorted({r.language for r in recs}),
            "attribution": self.meta.attribution,
        }
