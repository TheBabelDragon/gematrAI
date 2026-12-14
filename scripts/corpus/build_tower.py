#!/usr/bin/env python3
"""Corpus Tower builder for gematrAI.

Produces token rows + phrase rows from segment fixtures and/or multi-source
canonical segments, then writes sharded reverse indexes under corpus/generated/.

Offline-first: fixtures and pinned snapshots always work.
Uses the same gematrify calculation functions as interactive queries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from normalize import tokenize  # noqa: E402
from gematrify import systems_for_token  # noqa: E402
from build_indexes import build_indexes, write_shards, INDEX_SCHEMA_VERSION  # noqa: E402


def stable_build_id(segments: list[dict]) -> str:
    payload = json.dumps(segments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def process_segments(
    segments: list[dict],
    build_id: str,
    phrase_max: int = 2,
) -> tuple[list[dict], list[dict], int]:
    tokens: list[dict] = []
    phrases: list[dict] = []
    n = 0
    for seg in segments:
        text = seg.get("text_original") or seg.get("text") or ""
        if not str(text).strip():
            continue
        lang = seg.get("language") or "he"
        ref = seg.get("ref") or ""
        book = seg.get("book") or seg.get("source_document") or ""
        license_ = seg.get("license") or ""
        source_url = seg.get("sourceUrl") or seg.get("source_url") or ""
        source_id = seg.get("source_id") or ""
        record_id = seg.get("id") or seg.get("record_id") or ""
        content_hash = seg.get("content_hash") or ""
        attribution = seg.get("attribution") or ""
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
                    "source_id": source_id,
                    "record_id": record_id,
                    "content_hash": content_hash,
                    "attribution": attribution,
                    "language": lang,
                    "build": build_id,
                })
        if phrase_max >= 2 and len(norms) >= 2:
            for i in range(len(norms) - 1):
                pn = norms[i] + " " + norms[i + 1]
                ps = surfaces[i] + " " + surfaces[i + 1]
                for sys_id, v0 in systems_for_token(norms[i], lang).items():
                    v1 = systems_for_token(norms[i + 1], lang).get(sys_id)
                    if v1 is None:
                        continue
                    phrases.append({
                        "normalized": pn,
                        "surface": ps,
                        "system": sys_id,
                        "value": int(v0) + int(v1),
                        "ref": ref,
                        "book": book,
                        "n": 2,
                        "source_id": source_id,
                        "license": license_,
                    })
    return tokens, phrases, n

def load_segments_json(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "segments" in data:
        return data["segments"]
    raise ValueError(f"expected list or {{segments: [...]}} in {path}")


def write_manifest(
    out_dir: Path,
    stats: dict,
    build_id: str,
    systems: list[str],
    *,
    exhaustive: bool = False,
    sources: list[str] | None = None,
    segments_count: int = 0,
) -> dict:
    manifest = {
        "buildId": build_id,
        "valuesBase": "./corpus/generated/values/",
        "phrasesBase": "./corpus/generated/phrases/",
        "bucketSize": 100,
        "systems": systems,
        "stats": {**stats, "segments": segments_count},
        "tower": "0.3",
        "name": "gematrAI Corpus Tower",
        "exhaustive": exhaustive,
        "index_schema": INDEX_SCHEMA_VERSION,
        "sources": sources or stats.get("sources") or [],
        "disclaimer": (
            "Gematria values are computed by gematrAI from selected text segments. "
            "Numerical equivalence does not establish semantic, theological, historical, "
            "or causal relationships. Coverage is partial."
        ),
        "lowValuesUrl": "./corpus/generated/values_low.json",
        "midValuesUrl": "./corpus/generated/values_mid.json",
    }
    path = out_dir / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def pack_low_mid(shards: dict, out_dir: Path, low_max: int = 99, mid_max: int = 999) -> None:
    low: dict = {}
    mid: dict = {}
    for sys in sorted(shards.keys()):
        buckets = shards[sys]
        low[sys] = {}
        mid[sys] = {}
        for _bkey, payload in buckets.items():
            for val_str, items in payload.items():
                try:
                    v = int(val_str)
                except ValueError:
                    continue
                if v <= low_max:
                    low[sys][val_str] = items
                elif v <= mid_max:
                    mid[sys][val_str] = items
        low[sys] = {k: low[sys][k] for k in sorted(low[sys].keys(), key=lambda x: int(x))}
        mid[sys] = {k: mid[sys][k] for k in sorted(mid[sys].keys(), key=lambda x: int(x))}
    (out_dir / "values_low.json").write_text(
        json.dumps(low, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8"
    )
    (out_dir / "values_mid.json").write_text(
        json.dumps(mid, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8"
    )


def build_from_segments(
    segments: list[dict],
    out_dir: Path,
    *,
    phrase_max: int = 2,
    write_packs: bool = True,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    build_id = stable_build_id(segments)
    tokens, phrases, n_seg = process_segments(segments, build_id, phrase_max=phrase_max)
    data = build_indexes(tokens, phrases)
    write_shards(data, out_dir)
    if write_packs:
        pack_low_mid(data["shards"], out_dir)
    systems = sorted(data["shards"].keys())
    manifest = write_manifest(
        out_dir,
        data["stats"],
        build_id,
        systems,
        exhaustive=False,
        sources=data["stats"].get("sources"),
        segments_count=n_seg,
    )
    meta_dir = out_dir / "metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "build.json").write_text(
        json.dumps({
            "buildId": build_id,
            "index_schema": INDEX_SCHEMA_VERSION,
            "systems": systems,
            "stats": data["stats"],
            "segments": n_seg,
            "exhaustive": False,
        }, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {"manifest": manifest, "stats": data["stats"], "tokens": len(tokens), "segments": n_seg}


def main() -> int:
    ap = argparse.ArgumentParser(description="Build gematrAI Corpus Tower indexes")
    ap.add_argument("--fixtures", type=Path, default=ROOT / "corpus" / "fixtures" / "tower_segments.json")
    ap.add_argument("--segments", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=ROOT / "corpus" / "generated")
    ap.add_argument("--phrase-max", type=int, default=2)
    ap.add_argument("--write-packs", action="store_true", default=True)
    args = ap.parse_args()
    path = args.segments if args.segments else args.fixtures
    if not path.exists():
        print(f"Missing segments: {path}", file=sys.stderr)
        return 1
    segments = load_segments_json(path)
    result = build_from_segments(segments, args.out, phrase_max=args.phrase_max, write_packs=args.write_packs)
    print(json.dumps({
        "buildId": result["manifest"]["buildId"],
        "segments": result["segments"],
        "tokens": result["tokens"],
        "stats": result["stats"],
        "systems": result["manifest"]["systems"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
