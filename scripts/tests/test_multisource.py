#!/usr/bin/env python3
"""Multi-source corpus foundation tests."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "corpus"))

from normalize import (
    for_calculation_english,
    for_calculation_greek,
    for_calculation_hebrew,
    normalize_for_language,
    tokenize,
)
from sources import (
    ADAPTER_ORDER,
    CanonicalRecord,
    discover_adapters,
    ingest_all,
    load_all_records,
    stable_content_hash,
)
from sources.base import CORPUS_RECORD_VERSION
from sources.sefaria import SefariaAdapter
from sources.wordnet import WordNetAdapter
from sources.gutenberg import GutenbergAdapter
from sources.greek import GreekAdapter
from sources.local import LocalAdapter

SNAPSHOTS = ROOT / "corpus" / "snapshots"


class TestCanonicalRecord(unittest.TestCase):
    def test_stable_hash_excludes_timestamp(self):
        a = CanonicalRecord(record_id="", original_text="hello", normalized_text="hello",
            language="en", script="Latn", source_id="local", source_document="t",
            passage_ref="r1", attribution="a", license="Public Domain")
        b = CanonicalRecord(record_id="", original_text="hello", normalized_text="hello",
            language="en", script="Latn", source_id="local", source_document="t",
            passage_ref="r1", attribution="a", license="Public Domain")
        self.assertEqual(a.content_hash, b.content_hash)
        self.assertEqual(a.record_id, b.record_id)
        self.assertEqual(a.content_hash, stable_content_hash("local", "r1", "hello", "t"))
        self.assertTrue(a.record_id.startswith("local:"))
        self.assertEqual(a.record_version, CORPUS_RECORD_VERSION)

    def test_language_script_canonicalization(self):
        r = CanonicalRecord(record_id="", original_text="x", normalized_text="x",
            language="Hebrew", script="", source_id="s", source_document="d",
            passage_ref="p", attribution="a", license="PD")
        self.assertEqual(r.language, "he")
        self.assertEqual(r.script, "Hebr")

    def test_original_preserved(self):
        original = "בְּרֵאשִׁבׇית"
        r = CanonicalRecord(record_id="", original_text=original,
            normalized_text=for_calculation_hebrew(original), language="he", script="Hebr",
            source_id="sefaria", source_document="Genesis", passage_ref="1:1",
            attribution="a", license="Public Domain")
        self.assertEqual(r.original_text, original)
        self.assertEqual(r.normalized_text, "בראשית")


class TestNormalization(unittest.TestCase):
    def test_hebrew_niqqud(self):
        self.assertEqual(for_calculation_hebrew("בְּרֵאשִׁבׇית"), "בראשית")

    def test_hebrew_finals_kept(self):
        for ch in "ךםןףץ":
            self.assertEqual(for_calculation_hebrew(ch), ch)

    def test_greek_polytonic_and_final_sigma(self):
        self.assertEqual(for_calculation_greek("Ἐν"), "εν")
        self.assertEqual(for_calculation_greek("λόγος"), "λογοσ")
        self.assertEqual(for_calculation_greek("ς"), "σ")
        self.assertEqual(for_calculation_greek("λόγος")[-1], "\u03c3")
        self.assertEqual(for_calculation_greek("ά"), "α")

    def test_english_casefold(self):
        self.assertEqual(for_calculation_english("Love!"), "love")

    def test_unicode_nfkc(self):
        self.assertEqual(for_calculation_english("\uFF21"), "a")

    def test_tokenize_hebrew(self):
        toks = tokenize("בראשית ברא אלהים", "he")
        self.assertEqual([t["normalized"] for t in toks], ["בראשית", "ברא", "אלהים"])

    def test_normalize_for_language_dispatch(self):
        self.assertEqual(normalize_for_language("Love", "en"), "love")
        self.assertEqual(normalize_for_language("חי", "he"), "חי")


class TestAdaptersIndependently(unittest.TestCase):
    def test_each_adapter_available(self):
        for cls, sub in [
            (SefariaAdapter, "sefaria"), (WordNetAdapter, "wordnet"),
            (GutenbergAdapter, "gutenberg"), (GreekAdapter, "greek"),
            (LocalAdapter, "local"),
        ]:
            a = cls(SNAPSHOTS / sub)
            self.assertTrue(a.available(), sub)
            result = a.ingest()
            self.assertEqual(result.status, "ok", sub)
            self.assertGreater(len(result.records), 0, sub)
            for r in result.records:
                self.assertTrue(r.original_text and r.license and r.content_hash and r.record_id)
                self.assertEqual(r.source_id, sub)

    def test_gutenberg_rejects_non_pd(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "passages.json").write_text(json.dumps([
                {"text": "secret", "license": "All Rights Reserved", "ref": "x"},
                {"text": "ok text", "license": "Public Domain", "ref": "y", "title": "T"},
            ]), encoding="utf-8")
            result = GutenbergAdapter(p).ingest()
            self.assertEqual(len(result.records), 1)
            self.assertTrue(any(r.reason == "non_public_domain_license" for r in result.rejected))


class TestMissingAndInvalid(unittest.TestCase):
    def test_missing_snapshot_not_silent_empty(self):
        with tempfile.TemporaryDirectory() as td:
            a = SefariaAdapter(Path(td) / "nope")
            result = a.ingest()
            self.assertEqual(result.status, "missing_snapshot")
            self.assertFalse(result.available)
            self.assertEqual(result.records, [])
            self.assertTrue(result.error)

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "segments.json").write_text("{not-json", encoding="utf-8")
            result = SefariaAdapter(p).ingest()
            self.assertEqual(result.status, "error")
            self.assertIn("invalid_json", result.error)

    def test_missing_license_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "segments.json").write_text(
                json.dumps([{"text_original": "ברא", "ref": "x", "license": ""}]), encoding="utf-8")
            result = SefariaAdapter(p).ingest()
            self.assertEqual(len(result.records), 0)
            self.assertTrue(any(r.reason == "missing_license" for r in result.rejected))


class TestDedupAndCombined(unittest.TestCase):
    def test_combined_ingestion(self):
        records, stats = load_all_records(SNAPSHOTS)
        self.assertGreaterEqual(len(records), 10)
        self.assertEqual({s["source_id"] for s in stats}, set(ADAPTER_ORDER))
        for s in stats:
            self.assertNotEqual(s.get("status"), "missing_snapshot")

    def test_duplicate_within_source_collapsed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local = root / "local"
            local.mkdir()
            (local / "dup.json").write_text(json.dumps([
                {"ref": "same", "book": "B", "language": "en", "text_original": "light", "license": "Public Domain"},
                {"ref": "same", "book": "B", "language": "en", "text_original": "light", "license": "Public Domain"},
            ]), encoding="utf-8")
            for name in ("sefaria", "wordnet", "gutenberg", "greek"):
                (root / name).mkdir()
            records, _ = load_all_records(root, enabled=["local"])
            self.assertEqual(len([r for r in records if r.original_text == "light"]), 1)

    def test_duplicate_across_sources_kept(self):
        records, _ = load_all_records(SNAPSHOTS)
        lights = [r for r in records if r.original_text.lower() == "light"]
        sources = {r.source_id for r in lights}
        self.assertIn("wordnet", sources)
        self.assertIn("local", sources)
        self.assertGreaterEqual(len(lights), 2)

    def test_deterministic_ordering(self):
        r1, _ = load_all_records(SNAPSHOTS)
        r2, _ = load_all_records(SNAPSHOTS)
        self.assertEqual([x.record_id for x in r1], [x.record_id for x in r2])

    def test_ingest_all_summary(self):
        payload = ingest_all(SNAPSHOTS)
        self.assertFalse(payload["summary"]["exhaustive"])
        self.assertEqual(len(payload["segments"]), payload["summary"]["total_records"])


class TestProvenance(unittest.TestCase):
    def test_source_refs_survive(self):
        records, _ = load_all_records(SNAPSHOTS)
        sefaria = [r for r in records if r.source_id == "sefaria"]
        self.assertTrue(any(r.passage_ref for r in sefaria))

    def test_to_segment_shape(self):
        records, _ = load_all_records(SNAPSHOTS)
        seg = records[0].to_segment()
        for key in ("id", "ref", "book", "language", "text_original", "license", "source_id", "content_hash", "script"):
            self.assertIn(key, seg)


class TestAdapterOrder(unittest.TestCase):
    def test_discover_order(self):
        ads = discover_adapters(SNAPSHOTS)
        self.assertEqual([a.meta.id for a in ads], list(ADAPTER_ORDER))


if __name__ == "__main__":
    unittest.main()
