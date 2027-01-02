#!/usr/bin/env python3
"""Orchestrate corpus build via the Rust gematra CLI.

Python responsibilities only:
  - locate multi-source segments (preferred) and/or fixtures
  - locate seed lexicon
  - invoke `gematra corpus build`
  - validate generated artifacts exist
  - no cipher tables, no numerical calculation, no competing normalization

Production mode (`--require-sources`, or when --segments is given without
--allow-fixtures-only): fails if no genuine source records are present.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURES = ROOT / "corpus" / "fixtures" / "tower_segments.json"
DEFAULT_MULTISOURCE = ROOT / "corpus" / "generated" / "multisource_segments.json"
DEFAULT_SEED = ROOT / "data" / "seed" / "lexicon.json"
DEFAULT_OUT = ROOT / "corpus" / "generated"

# Documented genuine source kinds only. Unknown kinds never satisfy --require-sources.
GENUINE_KINDS = frozenset({"text", "local", "lexicon", "source"})
FIXTURE_KINDS = frozenset({"fixture", "test"})
SEED_KINDS = frozenset({"seed"})
KNOWN_KINDS = GENUINE_KINDS | FIXTURE_KINDS | SEED_KINDS


def find_gematra() -> Path:
    candidates = [
        ROOT / "rust" / "target" / "release" / "gematra",
        ROOT / "rust" / "target" / "debug" / "gematra",
        Path("/tmp/gematra-target/release/gematra"),
        Path("/tmp/gematra-target/debug/gematra"),
        Path(shutil.which("gematra") or ""),
    ]
    for c in candidates:
        if c and c.is_file() and c.stat().st_mode & 0o111:
            return c
    raise SystemExit(
        "gematra binary not found. Build with: "
        "cd rust && cargo build -p gematra-cli --release"
    )


def normalize_segment(raw: dict):
    text = (
        raw.get("text_original")
        or raw.get("text")
        or raw.get("normalized_text")
        or ""
    )
    if not str(text).strip():
        return None
    kind = raw.get("kind") or "text"
    source_id = raw.get("source_id") or ""
    return {
        "ref": raw.get("ref") or raw.get("id") or "",
        "book": raw.get("book") or "",
        "language": raw.get("language") or "",
        "text": text,
        "license": raw.get("license") or "",
        "source_url": raw.get("sourceUrl") or raw.get("source_url") or "",
        "kind": kind,
        "notes": raw.get("notes")
        or (f"source_id={source_id}" if source_id else ""),
    }


def load_segments(path: Path) -> list:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise SystemExit(f"segments file must be a JSON array: {path}")
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        seg = normalize_segment(item)
        if seg:
            out.append(seg)
    return out


def classify_counts(segments: list) -> dict:
    """Strict classification: only documented GENUINE_KINDS count as genuine.

    Unknown kinds are reported separately and never satisfy --require-sources.
    Default missing kind is treated as \"text\" (genuine) for backward-compatible
    multi-source segments that omit kind.
    """
    genuine = fixture = seed = unknown = 0
    unknown_kinds: dict[str, int] = {}
    for s in segments:
        k = (s.get("kind") or "text").lower().strip()
        if k in SEED_KINDS:
            seed += 1
        elif k in FIXTURE_KINDS:
            fixture += 1
        elif k in GENUINE_KINDS:
            genuine += 1
        else:
            unknown += 1
            unknown_kinds[k] = unknown_kinds.get(k, 0) + 1
    return {
        "total": len(segments),
        "genuine": genuine,
        "fixture": fixture,
        "seed": seed,
        "unknown": unknown,
        "unknown_kinds": unknown_kinds,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build corpus via Rust engine")
    ap.add_argument("--segments", type=Path, default=None)
    ap.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    ap.add_argument("--seed", type=Path, default=DEFAULT_SEED)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--gematra", type=Path, default=None)
    ap.add_argument("--phrase-max", type=int, default=2)
    ap.add_argument("--build-id", type=str, default=None)
    ap.add_argument("--require-sources", action="store_true", default=False)
    ap.add_argument("--allow-fixtures-only", action="store_true")
    args = ap.parse_args()

    if args.require_sources and args.allow_fixtures_only:
        print(
            "FAIL: --require-sources and --allow-fixtures-only are mutually exclusive",
            file=sys.stderr,
        )
        return 2

    gematra = args.gematra or find_gematra()
    if not args.seed.is_file():
        print(f"FAIL: seed lexicon missing: {args.seed}", file=sys.stderr)
        return 1

    segments = []
    input_label = ""
    if args.segments is not None:
        if not args.segments.is_file():
            print(f"FAIL: segments file missing: {args.segments}", file=sys.stderr)
            return 1
        segments = load_segments(args.segments)
        input_label = str(args.segments)
    elif args.require_sources:
        # Production path: never silently fall back to fixtures.
        if not DEFAULT_MULTISOURCE.is_file():
            print(
                "FAIL: --require-sources needs multi-source segments at "
                f"{DEFAULT_MULTISOURCE} (run build_multisource.py first) "
                "or pass --segments explicitly",
                file=sys.stderr,
            )
            return 1
        segments = load_segments(DEFAULT_MULTISOURCE)
        input_label = str(DEFAULT_MULTISOURCE)
        print(f"using multi-source segments: {DEFAULT_MULTISOURCE}", file=sys.stderr)
    elif DEFAULT_MULTISOURCE.is_file() and not args.allow_fixtures_only:
        segments = load_segments(DEFAULT_MULTISOURCE)
        input_label = str(DEFAULT_MULTISOURCE)
        print(f"using multi-source segments: {DEFAULT_MULTISOURCE}", file=sys.stderr)
    else:
        if not args.fixtures.is_file():
            print(f"FAIL: fixtures missing: {args.fixtures}", file=sys.stderr)
            return 1
        segments = load_segments(args.fixtures)
        input_label = str(args.fixtures)
        print(f"using fixture segments: {args.fixtures}", file=sys.stderr)

    if not segments:
        print(f"FAIL: no segments loaded from {input_label}", file=sys.stderr)
        return 1

    counts = classify_counts(segments)
    print(f"segment_counts={json.dumps(counts, ensure_ascii=False)}", file=sys.stderr)
    if counts.get("unknown"):
        print(
            f"WARN: {counts['unknown']} segment(s) with unknown kind(s): "
            f"{counts.get('unknown_kinds')}",
            file=sys.stderr,
        )

    require = args.require_sources or (
        args.segments is not None and not args.allow_fixtures_only
    )
    if require and counts["genuine"] == 0:
        print(
            "FAIL: zero genuine source records; fixture-only / seed-only / "
            "unknown-kind production compilation is not allowed",
            file=sys.stderr,
        )
        return 1
    if require and counts["fixture"] > 0:
        print(
            f"FAIL: {counts['fixture']} fixture record(s) present under "
            "--require-sources; zero fixture records may enter production build",
            file=sys.stderr,
        )
        return 1

    tmp = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".json", delete=False
    )
    try:
        json.dump(segments, tmp, ensure_ascii=False, indent=2)
        tmp.close()
        seg_path = Path(tmp.name)
    except Exception:
        tmp.close()
        Path(tmp.name).unlink(missing_ok=True)
        raise

    build_id = args.build_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.out.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(gematra),
        "corpus",
        "build",
        "--input",
        str(seg_path),
        "--seed",
        str(args.seed),
        "--out",
        str(args.out),
        "--phrase-max",
        str(args.phrase_max),
        "--build-id",
        build_id,
    ]
    print("running:", " ".join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    try:
        seg_path.unlink(missing_ok=True)
    except Exception:
        pass

    if proc.returncode != 0:
        sys.stderr.write(proc.stderr or proc.stdout or "build failed\n")
        return proc.returncode
    try:
        manifest = json.loads(proc.stdout)
    except json.JSONDecodeError:
        sys.stderr.write(proc.stdout or "")
        sys.stderr.write(proc.stderr or "")
        return 1

    required = [
        args.out / "manifest.json",
        args.out / "values_low.json",
        args.out / "values_mid.json",
        args.out / "metadata" / "build.json",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    if missing:
        print("FAIL: missing artifacts:", missing, file=sys.stderr)
        return 1

    for key in (
        "lowValuesUrl",
        "midValuesUrl",
        "valuesBase",
        "bucketSize",
        "systems",
        "stats",
        "tower",
        "buildId",
        "engine_version",
    ):
        if key not in manifest:
            print(f"FAIL: manifest missing required field: {key}", file=sys.stderr)
            return 1
    if not manifest.get("engine_version"):
        print("FAIL: manifest.engine_version empty", file=sys.stderr)
        return 1

    values_dir = args.out / "values"
    if not values_dir.is_dir():
        print("FAIL: missing values/ shard directory", file=sys.stderr)
        return 1
    shards = list(values_dir.rglob("*.json"))
    if not shards:
        print("FAIL: no value shard files under values/", file=sys.stderr)
        return 1

    build_meta = json.loads(
        (args.out / "metadata" / "build.json").read_text(encoding="utf-8")
    )
    if not build_meta.get("engine_version"):
        print("FAIL: metadata/build.json missing engine_version", file=sys.stderr)
        return 1

    build_meta["input_segments"] = input_label
    build_meta["segment_counts"] = counts
    build_meta["genuine_source_records"] = counts["genuine"]
    (args.out / "metadata" / "build.json").write_text(
        json.dumps(build_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "ok": True,
                "buildId": manifest.get("buildId"),
                "engine_version": manifest.get("engine_version"),
                "stats": manifest.get("stats") or {},
                "segment_counts": counts,
                "shard_count": len(shards),
                "input": input_label,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
