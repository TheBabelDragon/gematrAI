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
