#!/usr/bin/env python3
"""Corpus tower helpers.

Production builds MUST use Rust via build_with_rust.py (this file's __main__
delegates there). Python calculation in process_segments is for unit tests and
offline shape checks only — not authoritative for committed artifacts.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SYS_PATH_INSERT = str(ROOT / "scripts" / "corpus")
if SYS_PATH_INSERT not in sys.path:
    sys.path.insert(0, SYS_PATH_INSERT)

from normalize import tokenize  # noqa: E402
from gematrify import systems_for_token  # noqa: E402
from build_indexes import build_indexes, write_shards  # noqa: E402


def process_segments(
    segments: list[dict],
    build_id: str,
    phrase_max: int = 2,
) -> tuple[list[dict], list[dict], int]:
    """Tokenize segments and emit per-system value rows + optional bigrams.

    Non-authoritative: used by unit tests only. Production uses Rust CLI.
    """
    tokens: list[dict] = []
    phrases: list[dict] = []
    n = 0
    for seg in segments:
        text = seg.get("text_original") or seg.get("text") or ""
        lang = seg.get("language") or "he"
        ref = seg.get("ref") or ""
        book = seg.get("book") or ""
        license_ = seg.get("license") or ""
        source_url = seg.get("sourceUrl") or ""
        toks = tokenize(text, lang)
        if not toks:
            continue
        n += 1
        norms: list[str] = []
        surfaces: list[str] = []
        for t in toks:
            norm = t["normalized"]
            surface = t.get("surface") or norm
            norms.append(norm)
            surfaces.append(surface)
            for sys_id, val in systems_for_token(norm, lang).items():
                tokens.append({
                    "normalized": norm,
                    "surface": surface,
                    "system": sys_id,
                    "value": int(val),
                    "ref": ref,
                    "book": book,
                    "license": license_,
                    "sourceUrl": source_url,
                    "build": build_id,
                })
        if phrase_max >= 2 and len(norms) >= 2:
            for i in range(len(norms) - 1):
                pn = norms[i] + " " + norms[i + 1]
                ps = surfaces[i] + " " + surfaces[i + 1]
                for sys_id, val in systems_for_token(norms[i], lang).items():
                    v2 = systems_for_token(norms[i + 1], lang).get(sys_id)
                    if v2 is None:
                        continue
                    phrases.append({
                        "normalized": pn,
                        "surface": ps,
                        "system": sys_id,
                        "value": int(val) + int(v2),
                        "ref": ref,
                        "book": book,
                        "n": 2,
                    })
    return tokens, phrases, n


def write_manifest(
    out_dir: Path,
    build_id: str,
    stats: dict,
    systems: list[str],
    tower: str = "0.2",
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "buildId": build_id,
        "valuesBase": "./corpus/generated/values/",
        "phrasesBase": "./corpus/generated/phrases/",
        "bucketSize": 100,
        "systems": systems,
        "stats": {
            **stats,
        },
        "tower": tower,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def bucket_for(val: int, size: int = 100) -> str:
    lo = (int(val) // size) * size
    hi = lo + size - 1
    return f"{lo:04d}-{hi:04d}"


if __name__ == "__main__":
    # Production entry: always Rust. Do not run Python cipher tables.
    import runpy
    from pathlib import Path as _Path
    rust_entry = _Path(__file__).resolve().parent / "build_with_rust.py"
    if not rust_entry.is_file():
        raise SystemExit("build_with_rust.py missing — cannot build without Rust path")
    sys.argv[0] = str(rust_entry)
    runpy.run_path(str(rust_entry), run_name="__main__")
