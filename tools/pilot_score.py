#!/usr/bin/env python3
"""Aggregate per-chunk model results into a pilot scoreboard.

Finds pairs p<N>.json / r_<model>_<N>.json (or any --chunk-glob/--result-glob),
validates every item and prints/saves aggregated stats.

Example:
  python tools/pilot_score.py --model g31 --out translations/batches/score_g31.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import validate


def find_pairs(model: str, base: Path, chunk_glob: str = "p25_*.json"):
    pairs = []
    for result in sorted(base.glob(f"r_{model}_*.json")):
        m = re.search(r"_(\d+)\.json$", result.name)
        if not m:
            continue
        idx = m.group(1)
        chunk = base / f"p25_{idx}.json"
        if chunk.exists():
            pairs.append((chunk, result))
    return pairs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="model short name, e.g. g31")
    ap.add_argument("--dir", default="translations/batches")
    ap.add_argument("--glossary", default="glossary/terms_ru_en.json")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    base = Path(__file__).parent.parent
    batch_dir = base / args.dir
    validate.load_glossary(base / args.glossary)

    pairs = find_pairs(args.model, batch_dir)
    if not pairs:
        print("no pairs found", file=sys.stderr)
        return 2

    rows = []
    stats = {"items": 0, "hard": 0, "soft": 0, "identical": 0, "empty": 0}
    fails = []
    for chunk, result in pairs:
        items = json.loads(chunk.read_text(encoding="utf-8"))["items"]
        raw = result.read_text(encoding="utf-8").strip()
        data = json.loads(raw)
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
        ru_map = {e.get("msgid"): e.get("ru", "") for e in data}

        for it in items:
            en = it["msgid"]
            ru = ru_map.get(en, "")
            hard, soft = validate.validate_item(en, it.get("de", ""), ru)
            stats["items"] += 1
            if hard:
                stats["hard"] += 1
                fails.append({"msgid": en, "ru": ru, "hard": hard, "chunk": chunk.name})
            if soft:
                stats["soft"] += 1
            if "empty" in hard:
                stats["empty"] += 1
            if "identical_to_en" in hard:
                stats["identical"] += 1
            rows.append({"msgid": en, "ru": ru, "hard": hard, "soft": soft})

    n = stats["items"]
    print(f"model {args.model}: {len(pairs)} chunks, {n} items")
    print(f"  hard-fail items : {stats['hard']}  ({stats['hard']/n:.1%})")
    print(f"  soft-warn items : {stats['soft']}  ({stats['soft']/n:.1%})")
    print(f"  identical/empty : {stats['identical']} / {stats['empty']}")
    print(f"  clean           : {n - stats['hard']}  ({(n-stats['hard'])/n:.1%})")

    if fails:
        print("  hard-fail details:")
        for f in fails[:20]:
            print(f"    [{f['chunk']}] {f['msgid'][:60]!r} -> {f['ru'][:50]!r} :: {f['hard']}")

    if args.out:
        out = base / args.out
        out.write_text(json.dumps({"model": args.model, "stats": stats, "rows": rows,
                                   "fails": fails}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())