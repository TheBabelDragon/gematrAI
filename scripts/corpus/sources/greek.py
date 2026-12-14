"""Greek corpus adapter — polytonic original Greek from pinned snapshot."""
from __future__ import annotations

import sys
from pathlib import Path as _P

from .base import (
    AdapterMeta,
    CanonicalRecord,
    CorpusAdapter,
    IngestionResult,
    RejectedRecord,
    validate_row_license,
)

_sys_path = str(_P(__file__).resolve().parents[1])
if _sys_path not in sys.path:
    sys.path.insert(0, _sys_path)
from normalize import normalize_for_language, tokenization_metadata  # noqa: E402


class GreekAdapter(CorpusAdapter):
    meta = AdapterMeta(
        id="greek",
        name="Greek corpus",
        languages=["el"],
        license="Public Domain / source-specific — see snapshot metadata",
        attribution="Pinned Greek text snapshot (polytonic preserved)",
        version="snapshot-v0.1",
        description="Original Greek texts with polytonic spelling preserved. Offline only.",
        offline_only=True,
        snapshot_path="corpus/snapshots/greek",
    )

    def available(self) -> bool:
        return (self.snapshot_root / "segments.json").is_file()

    def ingest(self) -> IngestionResult:
        if not self.available():
            return self._missing_result()
        try:
            data = self._read_json(self.snapshot_root / "segments.json")
        except Exception as e:
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error=f"invalid_json: {e}")
        if not isinstance(data, list):
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error="expected JSON array of segments")
        out: list[CanonicalRecord] = []
        rejected: list[RejectedRecord] = []
        for i, row in enumerate(data):
            if not isinstance(row, dict):
                rejected.append(RejectedRecord(reason="invalid_row_type", source_id=self.meta.id, detail=f"index={i}"))
                continue
            original = (row.get("text_original") or row.get("text") or "").strip()
            if not original:
                rejected.append(RejectedRecord(reason="empty_text", source_id=self.meta.id, passage_ref=str(row.get("ref") or "")))
                continue
            license_ = row.get("license") or self.meta.license
            reason = validate_row_license(license_, require=True)
            if reason:
                rejected.append(RejectedRecord(reason=reason, source_id=self.meta.id, passage_ref=str(row.get("ref") or "")))
                continue
            lang = row.get("language") or "el"
            norm = normalize_for_language(original, lang)
            tok = tokenization_metadata(original, lang)
            out.append(CanonicalRecord(
                record_id="", original_text=original, normalized_text=norm,
                language=lang, script="Grek", source_id=self.meta.id,
                source_document=row.get("work") or row.get("book") or "Greek",
                passage_ref=row.get("ref") or "",
                attribution=row.get("attribution") or self.meta.attribution,
                license=license_, kind=row.get("kind") or "text",
                source_url=row.get("sourceUrl") or row.get("source_url") or "",
                book=row.get("book") or row.get("work") or "", notes=row.get("notes") or "",
                tokenization=tok, source_version=self.meta.version,
            ))
        return IngestionResult(source_id=self.meta.id, available=True, records=out, rejected=rejected, status="ok" if out else "empty")
