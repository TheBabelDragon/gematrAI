"""Project Gutenberg adapter — public-domain English from pinned snapshots."""
from __future__ import annotations

import sys
from pathlib import Path as _P

from .base import (
    AdapterMeta,
    CanonicalRecord,
    CorpusAdapter,
    IngestionResult,
    RejectedRecord,
)

_sys_path = str(_P(__file__).resolve().parents[1])
if _sys_path not in sys.path:
    sys.path.insert(0, _sys_path)
from normalize import normalize_for_language, tokenization_metadata  # noqa: E402


def _is_public_domain(license_: str) -> bool:
    if not license_:
        return False
    l = license_.lower().strip()
    return "public domain" in l or l in ("pd", "cc0", "cc0 1.0")


class GutenbergAdapter(CorpusAdapter):
    meta = AdapterMeta(
        id="gutenberg",
        name="Project Gutenberg",
        languages=["en"],
        license="Public Domain (US) — verify each work; see snapshot metadata",
        attribution="Project Gutenberg — https://www.gutenberg.org",
        version="snapshot-v0.1",
        description="Pinned public-domain English passages. CI uses only local snapshots.",
        offline_only=True,
        snapshot_path="corpus/snapshots/gutenberg",
    )

    def available(self) -> bool:
        return (self.snapshot_root / "passages.json").is_file()

    def ingest(self) -> IngestionResult:
        if not self.available():
            return self._missing_result()
        try:
            data = self._read_json(self.snapshot_root / "passages.json")
        except Exception as e:
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error=f"invalid_json: {e}")
        if not isinstance(data, list):
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error="expected JSON array of passages")
        out: list[CanonicalRecord] = []
        rejected: list[RejectedRecord] = []
        for i, row in enumerate(data):
            if not isinstance(row, dict):
                rejected.append(RejectedRecord(reason="invalid_row_type", source_id=self.meta.id, detail=f"index={i}"))
                continue
            original = (row.get("text") or row.get("text_original") or "").strip()
            if not original:
                rejected.append(RejectedRecord(reason="empty_text", source_id=self.meta.id, passage_ref=str(row.get("ref") or row.get("gutenberg_id") or "")))
                continue
            license_ = (row.get("license") or "").strip()
            if not _is_public_domain(license_):
                rejected.append(RejectedRecord(reason="non_public_domain_license", source_id=self.meta.id, passage_ref=str(row.get("ref") or ""), detail=license_ or "(missing)"))
                continue
            norm = normalize_for_language(original, "en")
            tok = tokenization_metadata(original, "en")
            out.append(CanonicalRecord(
                record_id="", original_text=original, normalized_text=norm,
                language="en", script="Latn", source_id=self.meta.id,
                source_document=row.get("title") or "Gutenberg",
                passage_ref=row.get("ref") or row.get("gutenberg_id") or "",
                attribution=row.get("author") or self.meta.attribution,
                license=license_, kind="text", source_url=row.get("url") or "",
                book=row.get("title") or "Gutenberg", notes=row.get("notes") or "",
                tokenization=tok, source_version=self.meta.version,
            ))
        return IngestionResult(source_id=self.meta.id, available=True, records=out, rejected=rejected, status="ok" if out else "empty")
