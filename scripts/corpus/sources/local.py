"""Local corpus adapter — user-supplied text and JSON imports."""
from __future__ import annotations

import json
from .base import AdapterMeta, CanonicalRecord, CorpusAdapter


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

    def load(self) -> list[CanonicalRecord]:
        if not self.available():
            return []
        out: list[CanonicalRecord] = []
        for path in sorted(self.snapshot_root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("segments") or data.get("records") or []
            for row in rows:
                original = (row.get("text_original") or row.get("text") or row.get("term") or "").strip()
                if not original:
                    continue
                lang = (row.get("language") or "en").lower()
                script = {"he": "Hebr", "el": "Grek"}.get(lang[:2], "Latn")
                out.append(
                    CanonicalRecord(
                        record_id=row.get("id") or "",
                        original_text=original,
                        normalized_text=row.get("normalized") or original,
                        language=lang if len(lang) <= 3 else lang[:2],
                        script=script,
                        source_id=self.meta.id,
                        source_document=row.get("book") or path.stem,
                        passage_ref=row.get("ref") or path.stem,
                        attribution=row.get("attribution") or self.meta.attribution,
                        license=row.get("license") or "User-supplied",
                        kind=row.get("kind") or "local",
                        source_url=row.get("sourceUrl") or "",
                        book=row.get("book") or path.stem,
                        notes=row.get("notes") or "",
                    )
                )
        return out
