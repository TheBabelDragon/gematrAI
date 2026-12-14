"""Canonical corpus record and adapter interface (versioned contract).

Deterministic identifiers: content fingerprints exclude volatile timestamps.
Original text is never overwritten by normalization.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


CORPUS_RECORD_VERSION = "1.1"

LANGUAGE_CODES = frozenset({"en", "he", "el"})
SCRIPT_CODES = frozenset({"Latn", "Hebr", "Grek"})


def stable_content_hash(
    source_id: str,
    passage_ref: str,
    original_text: str,
    source_document: str = "",
) -> str:
    payload = "|".join(
        [
            source_id or "",
            source_document or "",
            passage_ref or "",
            original_text or "",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def make_record_id(source_id: str, content_hash: str) -> str:
    return f"{source_id}:{content_hash}"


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
class RejectedRecord:
    reason: str
    source_id: str
    passage_ref: str = ""
    detail: str = ""
    raw_excerpt: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IngestionResult:
    source_id: str
    available: bool
    records: list["CanonicalRecord"] = field(default_factory=list)
    rejected: list[RejectedRecord] = field(default_factory=list)
    error: str = ""
    status: str = "ok"

    def to_stats(self, meta: Optional[AdapterMeta] = None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "source_id": self.source_id,
            "available": self.available,
            "status": self.status,
            "record_count": len(self.records),
            "rejected_count": len(self.rejected),
            "rejected": [r.to_dict() for r in self.rejected[:50]],
            "error": self.error,
            "languages": sorted({r.language for r in self.records}),
        }
        if meta:
            out.update(
                {
                    "name": meta.name,
                    "license": meta.license,
                    "version": meta.version,
                    "attribution": meta.attribution,
                }
            )
        return out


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
    source_version: str = ""
    record_version: str = CORPUS_RECORD_VERSION

    def __post_init__(self) -> None:
        self.language = _canon_language(self.language)
        self.script = _canon_script(self.script, self.language)
        if not self.content_hash:
            self.content_hash = stable_content_hash(
                self.source_id,
                self.passage_ref,
                self.original_text,
                self.source_document,
            )
        if not self.record_id:
            self.record_id = make_record_id(self.source_id, self.content_hash)
        if not self.ingested_at:
            self.ingested_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not self.record_version:
            self.record_version = CORPUS_RECORD_VERSION

    def fingerprint_fields(self) -> dict[str, str]:
        return {
            "source_id": self.source_id,
            "source_document": self.source_document,
            "passage_ref": self.passage_ref,
            "original_text": self.original_text,
            "content_hash": self.content_hash,
            "record_id": self.record_id,
        }

    def to_segment(self) -> dict[str, Any]:
        return {
            "id": self.record_id,
            "ref": self.passage_ref,
            "book": self.book or self.source_document,
            "language": self.language,
            "text_original": self.original_text,
            "text": self.original_text,
            "normalized_text": self.normalized_text,
            "license": self.license,
            "sourceUrl": self.source_url,
            "kind": self.kind,
            "notes": self.notes,
            "source_id": self.source_id,
            "source_version": self.source_version,
            "attribution": self.attribution,
            "content_hash": self.content_hash,
            "script": self.script,
            "record_version": self.record_version,
        }

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["record_version"] = self.record_version or CORPUS_RECORD_VERSION
        return d


def _canon_language(lang: str) -> str:
    if not lang:
        return "en"
    l = lang.strip().lower()
    aliases = {
        "hebrew": "he",
        "he-il": "he",
        "iw": "he",
        "greek": "el",
        "gr": "el",
        "grc": "el",
        "english": "en",
        "eng": "en",
    }
    if l in aliases:
        return aliases[l]
    if len(l) >= 2 and l[:2] in LANGUAGE_CODES:
        return l[:2]
    return l[:2] if len(l) >= 2 else l


def _canon_script(script: str, language: str) -> str:
    if script and script.strip():
        s = script.strip()
        if len(s) == 4:
            return s[0].upper() + s[1:].lower()
        return s
    return {"he": "Hebr", "el": "Grek", "en": "Latn"}.get(language, "Latn")


def validate_row_license(license_: str, require: bool = True) -> Optional[str]:
    if not require:
        return None
    if not license_ or not str(license_).strip():
        return "missing_license"
    return None


class CorpusAdapter:
    meta: AdapterMeta

    def __init__(self, snapshot_root: Path):
        self.snapshot_root = Path(snapshot_root)

    def available(self) -> bool:
        raise NotImplementedError

    def load(self) -> list[CanonicalRecord]:
        return self.ingest().records

    def ingest(self) -> IngestionResult:
        raise NotImplementedError

    def stats(self, records: Optional[list[CanonicalRecord]] = None) -> dict[str, Any]:
        if records is not None:
            return {
                "source_id": self.meta.id,
                "name": self.meta.name,
                "license": self.meta.license,
                "version": self.meta.version,
                "available": self.available(),
                "status": "ok" if self.available() else "missing_snapshot",
                "record_count": len(records),
                "rejected_count": 0,
                "languages": sorted({r.language for r in records}),
                "attribution": self.meta.attribution,
            }
        result = self.ingest()
        return result.to_stats(self.meta)

    def _missing_result(self) -> IngestionResult:
        return IngestionResult(
            source_id=self.meta.id,
            available=False,
            status="missing_snapshot",
            error=f"snapshot not found under {self.snapshot_root}",
        )

    def _read_json(self, path: Path) -> Any:
        text = path.read_text(encoding="utf-8")
        return json.loads(text)


def validate_canonical_record(record: "CanonicalRecord") -> Optional[str]:
    """Return error string if record fails contract; None if valid.

    Does not silently repair invalid provenance.
    """
    if not record.source_id or not str(record.source_id).strip():
        return "missing_source_id"
    if not record.original_text or not str(record.original_text).strip():
        return "empty_original_text"
    if not record.language or record.language not in LANGUAGE_CODES:
        return f"invalid_language:{record.language!r}"
    if not record.script or record.script not in SCRIPT_CODES:
        return f"invalid_script:{record.script!r}"
    if not record.license or not str(record.license).strip():
        return "missing_license"
    if not record.attribution or not str(record.attribution).strip():
        return "missing_attribution"
    if not record.content_hash or len(record.content_hash) < 8:
        return "invalid_content_hash"
    if not record.record_id or not record.record_id.startswith(f"{record.source_id}:"):
        return "invalid_record_id"
    expected = stable_content_hash(
        record.source_id,
        record.passage_ref,
        record.original_text,
        record.source_document,
    )
    if record.content_hash != expected:
        return "content_hash_mismatch"
    if record.normalized_text is None:
        return "missing_normalized_text"
    if not record.record_version:
        return "missing_record_version"
    return None
