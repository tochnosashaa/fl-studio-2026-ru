#!/usr/bin/env python3
"""Assemble model result chunks into one batch and score them.

Example:
  python tools/assemble_results.py \
      --chunks "translations/batches/pilot_chunk_*.json" \
      --results "translations/batches/pilot_g31_*.json" \
      --name g31 \
      --out translations/batches/pilot_g31_merged.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True, help="glob of source chunk files")
    ap.add_argument("--results", required=True, help="glob of model result files")
    ap.add_argument("--name", required=True, help="model short name for output")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    base = Path(__file__).parent.parent

    def glob(pattern: str):
        p = Path(pattern)
        return sorted(p.glob(p.name) if p.is_absolute() else base.glob(pattern))

    chunk_files = glob(args.chunks)
    result_files = glob(args.results)
    if not chunk_files:
        print("no chunk files", file=sys.stderr)
        return 2
    if not result_files:
        print("no result files", file=sys.stderr)
        return 2

    items = []
    for f in chunk_files:
        items.extend(json.loads(f.read_text(encoding="utf-8")).get("items", []))

    ru_map = {}
    dupes = 0
    for f in result_files:
        raw = f.read_text(encoding="utf-8").strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.lstrip().startswith("json"):
                raw = raw.lstrip()[4:]
        data = json.loads(raw)
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
        for entry in data:
            key = entry.get("msgid")
            val = entry.get("ru", "")
            if key in ru_map and ru_map[key] != val:
                dupes += 1
            ru_map[key] = val

    missing = []
    for it in items:
        it["ru"] = ru_map.get(it["msgid"], "")
        if not it["ru"]:
            missing.append(it["msgid"])

    out = Path(args.out)
    if not out.is_absolute():
        out = base / out
    out.write_text(json.dumps({"model": args.name, "items": items},
                              ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"chunks: {len(chunk_files)}  results: {len(result_files)}  items: {len(items)}")
    print(f"missing: {len(missing)}  conflicting duplicates: {dupes}")
    for m in missing[:10]:
        print(f"  missing: {m[:80]!r}")
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())