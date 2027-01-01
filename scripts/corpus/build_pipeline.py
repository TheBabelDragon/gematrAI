#!/usr/bin/env python3
"""End-to-end corpus pipeline:

  snapshots → multi-source ingestion → Rust corpus compile → artifact validation

Fails closed on missing snapshots, zero genuine records, or missing artifacts.
Does not perform gematria calculation in Python.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(cmd: list[str], label: str) -> int:
    print(f"==> {label}", file=sys.stderr)
    print("    " + " ".join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        print(f"FAIL: {label} exited {proc.returncode}", file=sys.stderr)
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Full gematrAI corpus pipeline")
    ap.add_argument("--snapshots", type=Path, default=ROOT / "corpus" / "snapshots")
    ap.add_argument(
        "--segments-out",
        type=Path,
        default=ROOT / "corpus" / "generated" / "multisource_segments.json",
    )
    ap.add_argument(
        "--manifest-out",
        type=Path,
        default=ROOT / "corpus" / "generated" / "multisource_manifest.json",
    )
    ap.add_argument("--out", type=Path, default=ROOT / "corpus" / "generated")
    ap.add_argument("--phrase-max", type=int, default=2)
    ap.add_argument("--build-id", type=str, default=None)
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--allow-partial", action="store_true")
    args = ap.parse_args()

    py = sys.executable

    if not args.skip_ingest:
        ingest_cmd = [
            py,
            str(ROOT / "scripts" / "corpus" / "build_multisource.py"),
            "--snapshots",
            str(args.snapshots),
            "--segments-out",
            str(args.segments_out),
            "--manifest-out",
            str(args.manifest_out),
        ]
        if args.allow_partial:
            ingest_cmd.append("--allow-partial")
        rc = run(ingest_cmd, "multi-source ingestion")
        if rc != 0:
            return rc

    if not args.segments_out.is_file():
        print(f"FAIL: segments missing after ingest: {args.segments_out}", file=sys.stderr)
        return 1

    build_cmd = [
        py,
        str(ROOT / "scripts" / "corpus" / "build_with_rust.py"),
        "--segments",
        str(args.segments_out),
        "--out",
        str(args.out),
        "--phrase-max",
        str(args.phrase_max),
        "--require-sources",
    ]
    if args.build_id:
        build_cmd.extend(["--build-id", args.build_id])
    rc = run(build_cmd, "Rust corpus compile")
    if rc != 0:
        return rc

    values = args.out / "values"
    systems = [p for p in values.iterdir() if p.is_dir()] if values.is_dir() else []
    if len(systems) < 1:
        print("FAIL: no per-system value indexes under values/", file=sys.stderr)
        return 1

    manifest = json.loads((args.out / "manifest.json").read_text(encoding="utf-8"))
    print(
        json.dumps(
            {
                "pipeline": "ok",
                "buildId": manifest.get("buildId"),
                "engine_version": manifest.get("engine_version"),
                "systems": list(manifest.get("systems") or []),
                "value_systems": [p.name for p in systems],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
