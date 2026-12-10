"""Sefaria adapter — Hebrew scripture from pinned local snapshot only."""
from __future__ import annotations

import json
from pathlib import Path

from .base import AdapterMeta, CanonicalRecord, CorpusAdapter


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

    def load(self) -> list[CanonicalRecord]:
        if not self.available():
            return []
        data = json.loads((self.snapshot_root / "segments.json").read_text(encoding="utf-8"))
        out: list[CanonicalRecord] = []
        for row in data:
            original = row.get("text_original") or row.get("text") or ""
            if not original.strip():
                continue
            out.append(
                CanonicalRecord(
                    record_id="",
                    original_text=original,
                    normalized_text=original,
                    language=row.get("language") or "he",
                    script="Hebr",
                    source_id=self.meta.id,
                    source_document=row.get("book") or "Sefaria",
                    passage_ref=row.get("ref") or "",
                    attribution=self.meta.attribution,
                    license=row.get("license") or self.meta.license,
                    kind=row.get("kind") or "text",
                    source_url=row.get("sourceUrl") or "",
                    book=row.get("book") or "",
                    notes=row.get("notes") or "",
                )
            )
        return out
