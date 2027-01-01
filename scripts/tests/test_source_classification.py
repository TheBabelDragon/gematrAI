#!/usr/bin/env python3
"""Strict genuine-source classification and --require-sources behavior."""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "corpus"))

# Load build_with_rust as a module without executing main
_spec = importlib.util.spec_from_file_location(
    "build_with_rust", ROOT / "scripts" / "corpus" / "build_with_rust.py"
)
bwr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bwr)


class TestClassifyCounts(unittest.TestCase):
    def test_genuine_kinds(self):
        segs = [
            {"kind": "text", "text": "a"},
            {"kind": "local", "text": "b"},
            {"kind": "lexicon", "text": "c"},
            {"kind": "source", "text": "d"},
        ]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 4)
        self.assertEqual(c["fixture"], 0)
        self.assertEqual(c["seed"], 0)
        self.assertEqual(c["unknown"], 0)

    def test_fixture_and_seed(self):
        segs = [
            {"kind": "fixture", "text": "x"},
            {"kind": "test", "text": "y"},
            {"kind": "seed", "text": "z"},
        ]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 0)
        self.assertEqual(c["fixture"], 2)
        self.assertEqual(c["seed"], 1)
        self.assertEqual(c["unknown"], 0)

    def test_unknown_kinds_not_genuine(self):
        segs = [
            {"kind": "made-up", "text": "u"},
            {"kind": "regression", "text": "v"},
            {"kind": "", "text": "w"},  # empty → defaulted to text in normalize, but here raw
        ]
        # classify uses (kind or "text")
        c = bwr.classify_counts(segs)
        # "" becomes "text" via or, so one genuine; two unknown
        self.assertEqual(c["genuine"], 1)  # empty → "text"
        self.assertEqual(c["unknown"], 2)
        self.assertIn("made-up", c["unknown_kinds"])
        self.assertIn("regression", c["unknown_kinds"])

    def test_missing_kind_defaults_to_text(self):
        segs = [{"text": "hello"}]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 1)
        self.assertEqual(c["unknown"], 0)

    def test_fixture_only_fails_require(self):
        """Unknown and fixture must not satisfy require-sources."""
        segs = [{"kind": "fixture", "text": "only-fixture"}]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 0)

    def test_seed_only_fails_require(self):
        segs = [{"kind": "seed", "text": "only-seed"}]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 0)

    def test_unknown_only_fails_require(self):
        segs = [{"kind": "bogus", "text": "x"}]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 0)
        self.assertEqual(c["unknown"], 1)

    def test_mixed_with_genuine(self):
        segs = [
            {"kind": "text", "text": "real"},
            {"kind": "fixture", "text": "fix"},
            {"kind": "seed", "text": "seed"},
            {"kind": "unknown-xyz", "text": "u"},
        ]
        c = bwr.classify_counts(segs)
        self.assertEqual(c["genuine"], 1)
        self.assertEqual(c["fixture"], 1)
        self.assertEqual(c["seed"], 1)
        self.assertEqual(c["unknown"], 1)


class TestKnownKindSets(unittest.TestCase):
    def test_sets_disjoint_and_documented(self):
        self.assertTrue(bwr.GENUINE_KINDS.isdisjoint(bwr.FIXTURE_KINDS))
        self.assertTrue(bwr.GENUINE_KINDS.isdisjoint(bwr.SEED_KINDS))
        self.assertTrue(bwr.FIXTURE_KINDS.isdisjoint(bwr.SEED_KINDS))
        self.assertEqual(
            bwr.KNOWN_KINDS,
            bwr.GENUINE_KINDS | bwr.FIXTURE_KINDS | bwr.SEED_KINDS,
        )


if __name__ == "__main__":
    unittest.main()
