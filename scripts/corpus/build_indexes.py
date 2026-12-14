"""Build sharded reverse indexes, phrase index, and stats.

Index schema v1.2 — per-system shards under values/<system>/<bucket>.json
Each hit may include provenance: src (source_ids), id (record_ids), attr.
"""
from __future__ import annotations
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

INDEX_SCHEMA_VERSION = "1.2"


def bucket_for(value: int, size: int = 100) -> str:
    b = (value // size) * size
    return f"{b:04d}-{(b + size - 1):04d}"


def build_indexes(token_rows: list[dict], phrase_rows: list[dict], bucket_size: int = 100) -> dict:
    by_sys: dict[str, dict[int, dict[str, dict]]] = defaultdict(lambda: defaultdict(dict))
    books = set()
    sources_seen: set[str] = set()
    for row in token_rows:
        sys = row["system"]
        val = int(row["value"])
        norm = row["normalized"]
        books.add(row.get("book") or "")
        if row.get("source_id"):
            sources_seen.add(row["source_id"])
        bucket = by_sys[sys][val]
        if norm not in bucket:
            bucket[norm] = {
                "t": norm,
                "s": row.get("surface") or norm,
                "c": 0,
                "r": [],
                "b": set(),
                "lic": row.get("license") or "",
                "src": set(),
                "ids": [],
                "attr": [],
            }
        e = bucket[norm]
        e["c"] += 1
        if row.get("book"):
            e["b"].add(row["book"])
        if row.get("ref") and len(e["r"]) < 8 and row["ref"] not in e["r"]:
            e["r"].append(row["ref"])
        if row.get("source_id"):
            e["src"].add(row["source_id"])
        rid = row.get("record_id") or row.get("content_hash") or ""
        if rid and rid not in e["ids"] and len(e["ids"]) < 12:
            e["ids"].append(rid)
        attr = row.get("attribution") or ""
        if attr and attr not in e["attr"] and len(e["attr"]) < 4:
            e["attr"].append(attr)
        if row.get("license") and not e["lic"]:
            e["lic"] = row["license"]

    phrases_by_sys: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for row in phrase_rows:
        sys = row["system"]
        val = int(row["value"])
        phrases_by_sys[sys][val].append({
            "t": row["normalized"],
            "s": row.get("surface") or row["normalized"],
            "ref": row.get("ref") or "",
            "book": row.get("book") or "",
            "n": row.get("n", 2),
            "source_id": row.get("source_id") or "",
        })

    shards: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(dict))
    unique_terms: set[tuple[str, str]] = set()
    total_occ = 0
    indexed_values: dict[str, int] = {}
    by_source_slots: dict[str, int] = defaultdict(int)

    for sys in sorted(by_sys.keys()):
        valmap = by_sys[sys]
        indexed_values[sys] = len(valmap)
        for val in sorted(valmap.keys()):
            terms = valmap[val]
            bkey = bucket_for(val, bucket_size)
            items = []
            for norm in sorted(terms.keys()):
                e = terms[norm]
                unique_terms.add((sys, norm))
                total_occ += e["c"]
                for sid in e["src"]:
                    by_source_slots[sid] += 1
                item = {
                    "t": e["t"],
                    "s": e["s"],
                    "c": e["c"],
                    "r": e["r"][:5],
                    "b": sorted(e["b"])[:6],
                    "lic": e["lic"],
                }
                if e["src"]:
                    item["src"] = sorted(e["src"])
                if e["ids"]:
                    item["id"] = e["ids"][:8]
                if e["attr"]:
                    item["attr"] = e["attr"][:2]
                items.append(item)
            items.sort(key=lambda x: (-x["c"], x["t"]))
            shards[sys][bkey][str(val)] = items

    phrase_shards: dict[str, dict[str, dict[str, list]]] = defaultdict(lambda: defaultdict(dict))
    phrase_count = 0
    for sys in sorted(phrases_by_sys.keys()):
        valmap = phrases_by_sys[sys]
        for val in sorted(valmap.keys()):
            items = valmap[val]
            phrase_count += len(items)
            bkey = bucket_for(val, bucket_size)
            grouped: dict[str, dict] = {}
            for it in items:
                k = it["t"]
                if k not in grouped:
                    grouped[k] = {
                        "t": it["t"], "s": it["s"], "c": 0, "r": [], "b": set(),
                        "n": it["n"], "src": set(),
                    }
                grouped[k]["c"] += 1
                if it["ref"] and len(grouped[k]["r"]) < 5 and it["ref"] not in grouped[k]["r"]:
                    grouped[k]["r"].append(it["ref"])
                if it["book"]:
                    grouped[k]["b"].add(it["book"])
                if it.get("source_id"):
                    grouped[k]["src"].add(it["source_id"])
            out = []
            for g in grouped.values():
                o = {
                    "t": g["t"], "s": g["s"], "c": g["c"], "r": g["r"],
                    "b": sorted(g["b"])[:6], "n": g["n"],
                }
                if g["src"]:
                    o["src"] = sorted(g["src"])
                out.append(o)
            out.sort(key=lambda x: (-x["c"], x["t"]))
            phrase_shards[sys][bkey][str(val)] = out[:50]

    unique_norms = {norm for (_sys, norm) in unique_terms}
    terms_per_system: dict[str, int] = defaultdict(int)
    for sys, norm in unique_terms:
        terms_per_system[sys] += 1

    return {
        "shards": dict(shards),
        "phrase_shards": dict(phrase_shards),
        "stats": {
            "unique_terms": len(unique_norms),
            "indexed_term_slots": sum(terms_per_system.values()),
            "terms_per_system": dict(sorted(terms_per_system.items())),
            "token_occurrences": total_occ,
            "phrases": phrase_count,
            "indexed_values": dict(sorted(indexed_values.items())),
            "n_books": len([b for b in books if b]),
            "books": sorted(b for b in books if b),
            "sources": sorted(sources_seen),
            "by_source_term_slots": dict(sorted(by_source_slots.items())),
            "index_schema": INDEX_SCHEMA_VERSION,
        },
    }


def write_shards(data: dict, out_dir: Path, bucket_size: int = 100) -> None:
    values_dir = out_dir / "values"
    phrases_dir = out_dir / "phrases"
    values_dir.mkdir(parents=True, exist_ok=True)
    phrases_dir.mkdir(parents=True, exist_ok=True)

    for sys in sorted(data["shards"].keys()):
        buckets = data["shards"][sys]
        sys_dir = values_dir / sys
        sys_dir.mkdir(parents=True, exist_ok=True)
        for bkey in sorted(buckets.keys()):
            payload = buckets[bkey]
            ordered = {k: payload[k] for k in sorted(payload.keys(), key=lambda x: int(x) if x.isdigit() else x)}
            path = sys_dir / f"{bkey}.json"
            path.write_text(
                json.dumps(ordered, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )

    for sys in sorted(data["phrase_shards"].keys()):
        buckets = data["phrase_shards"][sys]
        sys_dir = phrases_dir / sys
        sys_dir.mkdir(parents=True, exist_ok=True)
        for bkey in sorted(buckets.keys()):
            payload = buckets[bkey]
            ordered = {k: payload[k] for k in sorted(payload.keys(), key=lambda x: int(x) if x.isdigit() else x)}
            path = sys_dir / f"{bkey}.json"
            path.write_text(
                json.dumps(ordered, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
