"""Sefaria adapter — Hebrew scripture from pinned local snapshot only."""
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


class SefariaAdapter(CorpusAdapter):
    meta = AdapterMeta(
        id="sefaria",
        name="Sefaria",
        languages=["he"],
        license="Public Domain (Tanach text-only exports) / source-specific",
        attribution="Sefaria.org — https://www.sefaria.org ; Export: https://github.com/Sefaria/Sefaria-Export",
        version="snapshot-v0.1",
        description="Hebrew scripture segments with references. Offline snapshot only in CI.",
        offline_only=True,
        snapshot_path="corpus/snapshots/sefaria",
    )

    def available(self) -> bool:
        return (self.snapshot_root / "segments.json").is_file()

    def ingest(self) -> IngestionResult:
        if not self.available():
            return self._missing_result()
        try:
            data = self._read_json(self.snapshot_root / "segments.json")
        except Exception as e:
            return IngestionResult(
                source_id=self.meta.id, available=True, status="error",
                error=f"invalid_json: {e}",
            )
        if not isinstance(data, list):
            return IngestionResult(
                source_id=self.meta.id, available=True, status="error",
                error="expected JSON array of segments",
            )
        out: list[CanonicalRecord] = []
        rejected: list[RejectedRecord] = []
        for i, row in enumerate(data):
            if not isinstance(row, dict):
                rejected.append(RejectedRecord(reason="invalid_row_type", source_id=self.meta.id, detail=f"index={i}"))
                continue
            original = row.get("text_original") or row.get("text") or ""
            if not isinstance(original, str) or not original.strip():
                rejected.append(RejectedRecord(reason="empty_text", source_id=self.meta.id, passage_ref=str(row.get("ref") or "")))
                continue
            raw_lic = row.get("license")
            if not (isinstance(raw_lic, str) and raw_lic.strip()):
                rejected.append(RejectedRecord(reason="missing_license", source_id=self.meta.id, passage_ref=str(row.get("ref") or "")))
                continue
            license_ = raw_lic.strip()
            lang = row.get("language") or "he"
            norm = normalize_for_language(original, lang)
            tok = tokenization_metadata(original, lang)
            out.append(CanonicalRecord(
                record_id="", original_text=original, normalized_text=norm,
                language=lang, script="Hebr", source_id=self.meta.id,
                source_document=row.get("book") or "Sefaria",
                passage_ref=row.get("ref") or "", attribution=self.meta.attribution,
                license=license_, kind=row.get("kind") or "text",
                source_url=row.get("sourceUrl") or row.get("source_url") or "",
                book=row.get("book") or "", notes=row.get("notes") or "",
                tokenization=tok, source_version=self.meta.version,
            ))
        status = "ok" if out else ("empty" if not rejected else "ok")
        return IngestionResult(source_id=self.meta.id, available=True, records=out, rejected=rejected, status=status)
