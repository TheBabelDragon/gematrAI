"""Greek corpus adapter — polytonic original Greek from pinned snapshot."""
from __future__ import annotations

import json
from .base import AdapterMeta, CanonicalRecord, CorpusAdapter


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

    def load(self) -> list[CanonicalRecord]:
        if not self.available():
            return []
        data = json.loads((self.snapshot_root / "segments.json").read_text(encoding="utf-8"))
        out: list[CanonicalRecord] = []
        for row in data:
            original = (row.get("text_original") or row.get("text") or "").strip()
            if not original:
                continue
            out.append(
                CanonicalRecord(
                    record_id="",
                    original_text=original,
                    normalized_text=original,
                    language="el",
                    script="Grek",
                    source_id=self.meta.id,
                    source_document=row.get("work") or row.get("book") or "Greek",
                    passage_ref=row.get("ref") or "",
                    attribution=row.get("attribution") or self.meta.attribution,
                    license=row.get("license") or self.meta.license,
                    kind=row.get("kind") or "text",
                    source_url=row.get("sourceUrl") or "",
                    book=row.get("book") or row.get("work") or "",
                    notes=row.get("notes") or "",
                )
            )
        return out
