"""Local corpus adapter — user-supplied text and JSON imports."""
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


class LocalAdapter(CorpusAdapter):
    meta = AdapterMeta(
        id="local",
        name="Local corpus",
        languages=["en", "he", "el"],
        license="As declared per record (user-supplied)",
        attribution="Local / user-supplied imports",
        version="snapshot-v0.1",
        description="JSON segment imports under corpus/snapshots/local. No network.",
        offline_only=True,
        snapshot_path="corpus/snapshots/local",
    )

    def available(self) -> bool:
        p = self.snapshot_root
        if not p.is_dir():
            return False
        return any(p.glob("*.json"))

    def ingest(self) -> IngestionResult:
        if not self.available():
            return self._missing_result()
        out: list[CanonicalRecord] = []
        rejected: list[RejectedRecord] = []
        for path in sorted(self.snapshot_root.glob("*.json")):
            try:
                data = self._read_json(path)
            except Exception as e:
                rejected.append(RejectedRecord(reason="invalid_json", source_id=self.meta.id, detail=f"{path.name}: {e}"))
                continue
            if isinstance(data, list):
                rows = data
            elif isinstance(data, dict):
                rows = data.get("segments") or data.get("records") or []
            else:
                rejected.append(RejectedRecord(reason="invalid_root_type", source_id=self.meta.id, detail=path.name))
                continue
            for i, row in enumerate(rows):
                if not isinstance(row, dict):
                    rejected.append(RejectedRecord(reason="invalid_row_type", source_id=self.meta.id, detail=f"{path.name}:{i}"))
                    continue
                original = (row.get("text_original") or row.get("text") or row.get("term") or "").strip()
                if not original:
                    rejected.append(RejectedRecord(reason="empty_text", source_id=self.meta.id, passage_ref=str(row.get("ref") or path.stem), detail=path.name))
                    continue
                license_ = row.get("license") or "User-supplied"
                reason = validate_row_license(license_, require=True)
                if reason:
                    rejected.append(RejectedRecord(reason=reason, source_id=self.meta.id, passage_ref=str(row.get("ref") or path.stem)))
                    continue
                lang = row.get("language") or "en"
                script = row.get("script") or ""
                norm = row.get("normalized") or normalize_for_language(original, lang)
                tok = tokenization_metadata(original, lang)
                out.append(CanonicalRecord(
                    record_id=row.get("id") or "", original_text=original, normalized_text=norm,
                    language=lang, script=script, source_id=self.meta.id,
                    source_document=row.get("book") or path.stem,
                    passage_ref=row.get("ref") or path.stem,
                    attribution=row.get("attribution") or self.meta.attribution,
                    license=license_, kind=row.get("kind") or "local",
                    source_url=row.get("sourceUrl") or row.get("source_url") or "",
                    book=row.get("book") or path.stem, notes=row.get("notes") or "",
                    tokenization=tok, source_version=self.meta.version,
                ))
        return IngestionResult(source_id=self.meta.id, available=True, records=out, rejected=rejected, status="ok" if out else "empty")
