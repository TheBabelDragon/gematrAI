"""Project Gutenberg adapter — public-domain English from pinned snapshots."""
from __future__ import annotations

import json
from .base import AdapterMeta, CanonicalRecord, CorpusAdapter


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

    def load(self) -> list[CanonicalRecord]:
        if not self.available():
            return []
        data = json.loads((self.snapshot_root / "passages.json").read_text(encoding="utf-8"))
        out: list[CanonicalRecord] = []
        for row in data:
            original = (row.get("text") or "").strip()
            if not original:
                continue
            license_ = row.get("license") or ""
            if "public domain" not in license_.lower() and license_.lower() != "pd":
                continue
            out.append(
                CanonicalRecord(
                    record_id="",
                    original_text=original,
                    normalized_text=original,
                    language="en",
                    script="Latn",
                    source_id=self.meta.id,
                    source_document=row.get("title") or "Gutenberg",
                    passage_ref=row.get("ref") or row.get("gutenberg_id") or "",
                    attribution=row.get("author") or self.meta.attribution,
                    license=license_,
                    kind="text",
                    source_url=row.get("url") or "",
                    book=row.get("title") or "Gutenberg",
                    notes=row.get("notes") or "",
                )
            )
        return out
