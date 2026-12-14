"""WordNet adapter — English lexical entries from pinned snapshot."""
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


class WordNetAdapter(CorpusAdapter):
    meta = AdapterMeta(
        id="wordnet",
        name="WordNet",
        languages=["en"],
        license="WordNet 3.0 License (Princeton University) — see LICENSE in snapshot",
        attribution="Princeton University WordNet — https://wordnet.princeton.edu",
        version="snapshot-v0.1",
        description="Pinned English lemma list for lexical coverage. Not a full WordNet dump.",
        offline_only=True,
        snapshot_path="corpus/snapshots/wordnet",
    )

    def available(self) -> bool:
        return (self.snapshot_root / "lemmas.json").is_file()

    def ingest(self) -> IngestionResult:
        if not self.available():
            return self._missing_result()
        try:
            data = self._read_json(self.snapshot_root / "lemmas.json")
        except Exception as e:
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error=f"invalid_json: {e}")
        if not isinstance(data, list):
            return IngestionResult(source_id=self.meta.id, available=True, status="error", error="expected JSON array of lemmas")
        out: list[CanonicalRecord] = []
        rejected: list[RejectedRecord] = []
        for i, row in enumerate(data):
            if not isinstance(row, dict):
                rejected.append(RejectedRecord(reason="invalid_row_type", source_id=self.meta.id, detail=f"index={i}"))
                continue
            term = (row.get("lemma") or row.get("term") or "").strip()
            if not term:
                rejected.append(RejectedRecord(reason="empty_text", source_id=self.meta.id, detail=f"index={i}"))
                continue
            license_ = row.get("license") or self.meta.license
            reason = validate_row_license(license_, require=True)
            if reason:
                rejected.append(RejectedRecord(reason=reason, source_id=self.meta.id, passage_ref=str(row.get("synset") or term)))
                continue
            norm = normalize_for_language(term, "en")
            tok = tokenization_metadata(term, "en")
            out.append(CanonicalRecord(
                record_id="", original_text=term, normalized_text=norm,
                language="en", script="Latn", source_id=self.meta.id,
                source_document=row.get("pos") or "wordnet",
                passage_ref=row.get("synset") or f"wordnet:{term}",
                attribution=self.meta.attribution, license=license_,
                kind="lexicon", notes=row.get("definition") or "", book="WordNet",
                tokenization=tok, source_version=self.meta.version,
            ))
        return IngestionResult(source_id=self.meta.id, available=True, records=out, rejected=rejected, status="ok" if out else "empty")
