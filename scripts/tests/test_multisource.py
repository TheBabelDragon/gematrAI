#!/usr/bin/env python3
"""Multi-source corpus foundation + reliability tests."""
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
    IngestionError,
    discover_adapters,
    ingest_all,
    load_all_records,
    stable_content_hash,
    validate_canonical_record,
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
        a = CanonicalRecord(
            record_id="", original_text="hello", normalized_text="hello",
            language="en", script="Latn", source_id="local", source_document="t",
            passage_ref="r1", attribution="a", license="Public Domain",
        )
        b = CanonicalRecord(
            record_id="", original_text="hello", normalized_text="hello",
            language="en", script="Latn", source_id="local", source_document="t",
            passage_ref="r1", attribution="a", license="Public Domain",
        )
        self.assertEqual(a.content_hash, b.content_hash)
        self.assertEqual(a.record_id, b.record_id)
        self.assertIsNone(validate_canonical_record(a))

    def test_validation_rejects_empty_license(self):
        r = CanonicalRecord(
            record_id="", original_text="x", normalized_text="x",
            language="en", script="Latn", source_id="local", source_document="t",
            passage_ref="r", attribution="a", license="PD",
        )
        r.license = ""
        self.assertEqual(validate_canonical_record(r), "missing_license")

    def test_original_preserved(self):
        original = "\u05d1\u05bc\u05b0\u05e8\u05b5\u05d0\u05e9\u05c1\u05b4\u05d9\u05ea"
        r = CanonicalRecord(
            record_id="", original_text=original,
            normalized_text=for_calculation_hebrew(original),
            language="he", script="Hebr", source_id="sefaria",
            source_document="Genesis", passage_ref="1:1",
            attribution="a", license="Public Domain",
        )
        self.assertEqual(r.original_text, original)
        self.assertIsNone(validate_canonical_record(r))


class TestNormalization(unittest.TestCase):
    def test_hebrew_niqqud(self):
        self.assertEqual(for_calculation_hebrew("\u05d1\u05bc\u05b0\u05e8\u05b5\u05d0\u05e9\u05c1\u05b4\u05d9\u05ea"), "\u05d1\u05e8\u05d0\u05e9\u05d9\u05ea")

    def test_hebrew_finals_kept(self):
        for ch in "\u05da\u05dd\u05df\u05e3\u05e5":
            self.assertEqual(for_calculation_hebrew(ch), ch)

    def test_greek_polytonic_and_final_sigma(self):
        self.assertEqual(for_calculation_greek("\u1f18\u03bd"), "\u03b5\u03bd")
        self.assertEqual(for_calculation_greek("\u03bb\u03cc\u03b3\u03bf\u03c2"), "\u03bb\u03bf\u03b3\u03bf\u03c3")
        self.assertEqual(for_calculation_greek("\u03c2"), "\u03c3")

    def test_english_casefold(self):
        self.assertEqual(for_calculation_english("Love!"), "love")

    def test_tokenize_hebrew(self):
        toks = tokenize("\u05d1\u05e8\u05d0\u05e9\u05d9\u05ea \u05d1\u05e8\u05d0 \u05d0\u05dc\u05d4\u05d9\u05dd", "he")
        self.assertEqual([t["normalized"] for t in toks], ["\u05d1\u05e8\u05d0\u05e9\u05d9\u05ea", "\u05d1\u05e8\u05d0", "\u05d0\u05dc\u05d4\u05d9\u05dd"])


class TestAdaptersIndependently(unittest.TestCase):
    def test_each_adapter_available(self):
        for cls, sub in [
            (SefariaAdapter, "sefaria"),
            (WordNetAdapter, "wordnet"),
            (GutenbergAdapter, "gutenberg"),
            (GreekAdapter, "greek"),
            (LocalAdapter, "local"),
        ]:
            a = cls(SNAPSHOTS / sub)
            self.assertTrue(a.available(), sub)
            result = a.ingest()
            self.assertEqual(result.status, "ok", sub)
            self.assertGreater(len(result.records), 0, sub)
            for r in result.records:
                self.assertIsNone(validate_canonical_record(r), f"{sub}:{r.record_id}")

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
            result = SefariaAdapter(Path(td) / "nope").ingest()
            self.assertEqual(result.status, "missing_snapshot")
            self.assertFalse(result.available)
            self.assertEqual(result.records, [])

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
                json.dumps([{"text_original": "x", "ref": "x", "license": ""}]),
                encoding="utf-8",
            )
            result = SefariaAdapter(p).ingest()
            self.assertEqual(len(result.records), 0)
            self.assertTrue(any(r.reason == "missing_license" for r in result.rejected))

    def test_invalid_row_type_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "segments.json").write_text(json.dumps(["not-a-dict"]), encoding="utf-8")
            result = SefariaAdapter(p).ingest()
            self.assertTrue(any(r.reason == "invalid_row_type" for r in result.rejected))

    def test_empty_text_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "lemmas.json").write_text(
                json.dumps([{"lemma": "", "license": "WordNet 3.0 License"}]),
                encoding="utf-8",
            )
            result = WordNetAdapter(p).ingest()
            self.assertEqual(len(result.records), 0)
            self.assertTrue(any(r.reason == "empty_text" for r in result.rejected))


class TestFailSafeIngestion(unittest.TestCase):
    def test_default_fails_on_missing_source(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local = root / "local"
            local.mkdir()
            (local / "one.json").write_text(json.dumps([{
                "ref": "r", "book": "B", "language": "en",
                "text_original": "hello", "license": "Public Domain",
            }]), encoding="utf-8")
            for name in ("sefaria", "wordnet", "gutenberg", "greek"):
                (root / name).mkdir()
            with self.assertRaises(IngestionError) as cm:
                load_all_records(root, fail_on_unavailable=True)
            self.assertTrue(cm.exception.stats)

    def test_unknown_source_id_rejected(self):
        with self.assertRaises(IngestionError) as cm:
            load_all_records(SNAPSHOTS, enabled=["sefaria", "not-a-source"])
        self.assertIn("unknown source", str(cm.exception).lower())

    def test_explicit_sources_all_must_be_available(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ADAPTER_ORDER:
                (root / name).mkdir()
            with self.assertRaises(IngestionError):
                load_all_records(root, enabled=["sefaria"], fail_on_unavailable=True)

    def test_allow_partial_does_not_raise(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name in ADAPTER_ORDER:
                (root / name).mkdir()
            records, stats = load_all_records(root, fail_on_unavailable=False)
            self.assertEqual(records, [])
            self.assertTrue(any(s.get("status") == "missing_snapshot" for s in stats))


class TestDedupAndCombined(unittest.TestCase):
    def test_combined_ingestion(self):
        records, stats = load_all_records(SNAPSHOTS)
        self.assertGreaterEqual(len(records), 10)
        self.assertEqual({s["source_id"] for s in stats}, set(ADAPTER_ORDER))

    def test_duplicate_within_source_collapsed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            local = root / "local"
            local.mkdir()
            (local / "dup.json").write_text(json.dumps([
                {"ref": "same", "book": "B", "language": "en",
                 "text_original": "light", "license": "Public Domain"},
                {"ref": "same", "book": "B", "language": "en",
                 "text_original": "light", "license": "Public Domain"},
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

    def test_deterministic_ordering(self):
        r1, s1 = load_all_records(SNAPSHOTS)
        r2, s2 = load_all_records(SNAPSHOTS)
        self.assertEqual([x.record_id for x in r1], [x.record_id for x in r2])
        self.assertEqual([x["source_id"] for x in s1], [x["source_id"] for x in s2])


class TestReproducibleArtifacts(unittest.TestCase):
    def test_byte_identical_rebuild(self):
        import subprocess
        import hashlib

        with tempfile.TemporaryDirectory() as td:
            out1 = Path(td) / "a"
            out2 = Path(td) / "b"
            out1.mkdir()
            out2.mkdir()
            script = ROOT / "scripts" / "corpus" / "build_multisource.py"
            for out in (out1, out2):
                r = subprocess.run(
                    [
                        sys.executable, str(script),
                        "--segments-out", str(out / "segments.json"),
                        "--manifest-out", str(out / "manifest.json"),
                    ],
                    cwd=str(ROOT),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(r.returncode, 0, r.stderr)
            h1 = hashlib.sha256((out1 / "segments.json").read_bytes()).hexdigest()
            h2 = hashlib.sha256((out2 / "segments.json").read_bytes()).hexdigest()
            self.assertEqual(h1, h2)
            m1 = hashlib.sha256((out1 / "manifest.json").read_bytes()).hexdigest()
            m2 = hashlib.sha256((out2 / "manifest.json").read_bytes()).hexdigest()
            self.assertEqual(m1, m2)
            man = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn("generated_at", man)
            self.assertEqual(man["summary"]["total_records"], len(json.loads((out1 / "segments.json").read_text())))
            self.assertTrue(man["sources"])
            self.assertEqual(len(man["sources"]), len(ADAPTER_ORDER))

    def test_build_fails_without_writing_on_missing(self):
        import subprocess

        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "snaps"
            root.mkdir()
            for name in ADAPTER_ORDER:
                (root / name).mkdir()
            seg = Path(td) / "segments.json"
            man = Path(td) / "manifest.json"
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "corpus" / "build_multisource.py"),
                    "--snapshots", str(root),
                    "--segments-out", str(seg),
                    "--manifest-out", str(man),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(seg.exists())
            self.assertFalse(man.exists())


class TestCommittedArtifacts(unittest.TestCase):
    """Committed manifest must match a fresh offline build (segments are build-only)."""

    def test_committed_manifest_matches_fresh_build(self):
        import subprocess

        committed_manifest = ROOT / "corpus" / "generated" / "multisource_manifest.json"
        self.assertTrue(committed_manifest.is_file(), "committed manifest missing")

        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "corpus" / "build_multisource.py"),
                    "--segments-out", str(out / "segments.json"),
                    "--manifest-out", str(out / "manifest.json"),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(
                committed_manifest.read_bytes(),
                (out / "manifest.json").read_bytes(),
                "committed multisource_manifest.json differs from fresh build",
            )

    def test_committed_manifest_schema_and_counts(self):
        path = ROOT / "corpus" / "generated" / "multisource_manifest.json"
        man = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("generated_at", man)
        self.assertEqual(len(man["sources"]), 5)
        self.assertEqual([s["source_id"] for s in man["sources"]], list(ADAPTER_ORDER))
        for s in man["sources"]:
            self.assertEqual(s["status"], "ok")
            self.assertGreater(s["record_count"], 0)
        summary = man["summary"]
        self.assertEqual(summary["total_records"], 17)
        self.assertEqual(summary["total_segments"], 17)
        self.assertEqual(summary["rejected_total"], 0)
        self.assertFalse(summary["exhaustive"])
        per = summary["per_source"]
        for s in man["sources"]:
            self.assertEqual(per[s["source_id"]], s["record_count"])
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            import subprocess
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "corpus" / "build_multisource.py"),
                    "--segments-out", str(out / "segments.json"),
                    "--manifest-out", str(out / "manifest.json"),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            segs = json.loads((out / "segments.json").read_text())
            self.assertEqual(len(segs), summary["total_records"])


class TestProvenance(unittest.TestCase):
    def test_source_refs_survive(self):
        records, _ = load_all_records(SNAPSHOTS)
        sefaria = [r for r in records if r.source_id == "sefaria"]
        self.assertTrue(any(r.passage_ref for r in sefaria))

    def test_to_segment_shape(self):
        records, _ = load_all_records(SNAPSHOTS)
        seg = records[0].to_segment()
        for key in ("id", "ref", "book", "language", "text_original", "license",
                    "source_id", "content_hash", "script"):
            self.assertIn(key, seg)


class TestAdapterOrder(unittest.TestCase):
    def test_discover_order(self):
        ads = discover_adapters(SNAPSHOTS)
        self.assertEqual([a.meta.id for a in ads], list(ADAPTER_ORDER))


if __name__ == "__main__":
    unittest.main()
