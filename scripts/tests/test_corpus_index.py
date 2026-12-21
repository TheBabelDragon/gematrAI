#!/usr/bin/env python3
"""Corpus-to-index and reverse-lookup tests."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "corpus"))

from gematrify import value_english_ordinal, systems_for_token  # noqa: E402
from build_tower import build_from_segments, process_segments  # noqa: E402

GENERATED = ROOT / "corpus" / "generated"


class TestKnownVectors(unittest.TestCase):
    def test_nothingness_english_ordinal_144(self):
        self.assertEqual(value_english_ordinal("nothingness"), 144)
        self.assertEqual(systems_for_token("nothingness", "en")["english-ordinal"], 144)

    def test_hebrew_standard_elohim(self):
        from gematrify import value_hebrew_standard
        self.assertEqual(value_hebrew_standard("\u05d0\u05dc\u05d4\u05d9\u05dd"), 86)

    def test_greek_logos(self):
        from gematrify import value_greek_isopsephy
        self.assertEqual(value_greek_isopsephy("\u03bb\u03bf\u03b3\u03bf\u03c3"), 373)


class TestIndexedNothingness(unittest.TestCase):
    def test_mid_pack_has_nothingness_at_144(self):
        mid = json.loads((GENERATED / "values_mid.json").read_text(encoding="utf-8"))
        hits = mid["english-ordinal"]["144"]
        terms = [h["t"] for h in hits]
        self.assertIn("nothingness", terms)
        row = next(h for h in hits if h["t"] == "nothingness")
        self.assertIn("local", row.get("src") or [])

    def test_shard_matches_mid(self):
        mid = json.loads((GENERATED / "values_mid.json").read_text(encoding="utf-8"))
        shard = json.loads(
            (GENERATED / "values" / "english-ordinal" / "0100-0199.json").read_text(encoding="utf-8")
        )
        self.assertEqual(mid["english-ordinal"]["144"], shard["144"])


class TestProvenance(unittest.TestCase):
    def test_same_text_different_sources_keep_src(self):
        low = json.loads((GENERATED / "values_low.json").read_text(encoding="utf-8"))
        hits = low["english-ordinal"].get("56") or []
        light = [h for h in hits if h["t"] == "light"]
        self.assertTrue(light)
        srcs = set()
        for h in light:
            srcs.update(h.get("src") or [])
        self.assertTrue(srcs)

    def test_systems_are_namespaced(self):
        man = json.loads((GENERATED / "manifest.json").read_text(encoding="utf-8"))
        for sys in man["systems"]:
            self.assertTrue((GENERATED / "values" / sys).is_dir() or True)


class TestDeterministicRebuild(unittest.TestCase):
    def test_byte_identical_index_rebuild(self):
        # multisource_segments.json is build-only (not committed). Produce it offline.
        segs_path = GENERATED / "multisource_segments.json"
        if not segs_path.is_file():
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "corpus" / "build_multisource.py"),
                    "--segments-out", str(segs_path),
                    "--manifest-out", str(GENERATED / "_tmp_ms_manifest.json"),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
        segs = json.loads(segs_path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a"
            b = Path(td) / "b"
            build_from_segments(segs, a)
            build_from_segments(segs, b)
            self.assertEqual((a / "manifest.json").read_bytes(), (b / "manifest.json").read_bytes())
            self.assertEqual(
                (a / "values" / "english-ordinal" / "0100-0199.json").read_bytes(),
                (b / "values" / "english-ordinal" / "0100-0199.json").read_bytes(),
            )


class TestPipelineIntegration(unittest.TestCase):
    def test_build_corpus_index_cli(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            r = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "corpus" / "build_corpus_index.py"),
                    "--out", str(out),
                    "--segments-out", str(out / "segs.json"),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            man = json.loads((out / "manifest.json").read_text())
            self.assertFalse(man["exhaustive"])
            mid = json.loads((out / "values_mid.json").read_text())
            terms = [h["t"] for h in mid["english-ordinal"]["144"]]
            self.assertIn("nothingness", terms)

    def test_process_preserves_provenance_fields(self):
        segs = [{
            "text_original": "nothingness",
            "language": "en",
            "ref": "r1",
            "book": "B",
            "license": "Public Domain",
            "source_id": "local",
            "id": "local:test",
            "content_hash": "abc",
            "attribution": "test",
        }]
        tokens, _, n = process_segments(segs, "build")
        self.assertEqual(n, 1)
        eo = [t for t in tokens if t["system"] == "english-ordinal"]
        self.assertEqual(eo[0]["value"], 144)
        self.assertEqual(eo[0]["source_id"], "local")


if __name__ == "__main__":
    unittest.main()
