"""WordNet adapter — English lexical entries from pinned snapshot."""
from __future__ import annotations

import json
from .base import AdapterMeta, CanonicalRecord, CorpusAdapter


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

    def load(self) -> list[CanonicalRecord]:
        if not self.available():
            return []
        data = json.loads((self.snapshot_root / "lemmas.json").read_text(encoding="utf-8"))
        out: list[CanonicalRecord] = []
        for row in data:
            term = (row.get("lemma") or row.get("term") or "").strip()
            if not term:
                continue
            out.append(
                CanonicalRecord(
                    record_id="",
                    original_text=term,
                    normalized_text=term.lower(),
                    language="en",
                    script="Latn",
                    source_id=self.meta.id,
                    source_document=row.get("pos") or "wordnet",
                    passage_ref=row.get("synset") or f"wordnet:{term}",
                    attribution=self.meta.attribution,
                    license=row.get("license") or self.meta.license,
                    kind="lexicon",
                    notes=row.get("definition") or "",
                    book="WordNet",
                )
            )
        return out
