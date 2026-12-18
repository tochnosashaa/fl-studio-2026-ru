#!/usr/bin/env python3
"""Merge validated batch results into the main translations/messages_ru.json.

Only merges items that passed validation (hard_fails == []).
Creates backup of the dictionary before each merge.

Usage:
  python tools/merge_batches.py --validated translations/batches/batch_001_validated.json
  python tools/merge_batches.py --validated-dir translations/batches --pattern "*_validated.json"
  python tools/merge_batches.py --validated translations/batches/pilot_sample_validated.json --force
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def merge_single(validated_path: Path, dict_path: Path, force: bool = False) -> dict:
    """Merge one validated batch into the dictionary. Returns stats."""
    data = json.loads(validated_path.read_text(encoding="utf-8"))
    items = data.get("items", [])

    # Load current dictionary
    if dict_path.exists():
        dict_data = json.loads(dict_path.read_text(encoding="utf-8"))
    else:
        dict_data = {"_comment": "Русский словарь сообщений FL Studio (msgid -> перевод).", "entries": {}}
    entries = dict_data.get("entries", {})

    # Backup
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = dict_path.with_suffix(f".bak_{ts}.json")
    shutil.copy2(dict_path, backup_path)
    print(f"Backup: {backup_path}")

    # Merge
    added = 0
    skipped = 0
    conflicts = 0
    forced = 0
    hard_fail_items = []

    for it in items:
        msgid = it["msgid"]
        ru = it.get("ru", "")
        ok = it.get("ok", False)
        hard = it.get("hard_fails", [])

        if not ok and not force:
            hard_fail_items.append({"msgid": msgid, "hard_fails": hard, "ru": ru})
            skipped += 1
            continue

        if msgid in entries:
            if entries[msgid] != ru:
                conflicts += 1
                if force:
                    entries[msgid] = ru
                    forced += 1
                else:
                    # Keep existing, don't overwrite
                    skipped += 1
                    continue
            else:
                # Already same
                skipped += 1
                continue
        else:
            entries[msgid] = ru
            added += 1

    # Write updated dictionary
    dict_data["entries"] = entries
    dict_path.write_text(json.dumps(dict_data, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "added": added,
        "skipped": skipped,
        "conflicts": conflicts,
        "forced": forced,
        "hard_fail_count": len(hard_fail_items),
        "hard_fail_items": hard_fail_items,
        "backup": str(backup_path),
    }


def merge_directory(validated_dir: Path, dict_path: Path, pattern: str, force: bool) -> dict:
    """Merge all validated files matching pattern."""
    files = sorted(validated_dir.glob(pattern))
    if not files:
        print(f"No files matching {pattern} in {validated_dir}")
        return {}

    total_added = 0
    total_skipped = 0
    total_conflicts = 0
    total_forced = 0
    all_hard_fails = []

    for f in files:
        print(f"\nMerging {f.name}...")
        stats = merge_single(f, dict_path, force)
        total_added += stats["added"]
        total_skipped += stats["skipped"]
        total_conflicts += stats["conflicts"]
        total_forced += stats["forced"]
        all_hard_fails.extend(stats["hard_fail_items"])

    return {
        "files": len(files),
        "added": total_added,
        "skipped": total_skipped,
        "conflicts": total_conflicts,
        "forced": total_forced,
        "hard_fail_count": len(all_hard_fails),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Merge validated batches into main dictionary")
    ap.add_argument("--validated", help="Single validated batch file")
    ap.add_argument("--validated-dir", default="translations/batches",
                    help="Directory with validated files")
    ap.add_argument("--pattern", default="*_validated.json",
                    help="Glob pattern for validated files in --validated-dir")
    ap.add_argument("--dict", default="translations/messages_ru.json",
                    help="Target dictionary")
    ap.add_argument("--force", action="store_true",
                    help="Force merge hard-fail items and overwrite conflicts")
    args = ap.parse_args()

    base = Path(__file__).parent.parent
    dict_path = base / args.dict

    if args.validated:
        validated_path = base / args.validated
        stats = merge_single(validated_path, dict_path, args.force)
        print(f"\nMerge result: added={stats['added']} skipped={stats['skipped']} "
              f"conflicts={stats['conflicts']} forced={stats['forced']} "
              f"hard-fail={stats['hard_fail_count']}")
        if stats["hard_fail_items"]:
            print("Hard-fail items (not merged):")
            for hf in stats["hard_fail_items"][:10]:
                print(f"  {hf['msgid'][:60]}... -> {hf['ru'][:60]}... [{', '.join(hf['hard_fails'])}]")
            if len(stats["hard_fail_items"]) > 10:
                print(f"  ... and {len(stats['hard_fail_items']) - 10} more")
    else:
        validated_dir = base / args.validated_dir
        stats = merge_directory(validated_dir, dict_path, args.pattern, args.force)
        if stats:
            print(f"\nTotal merge: files={stats['files']} added={stats['added']} "
                  f"skipped={stats['skipped']} conflicts={stats['conflicts']} "
                  f"forced={stats['forced']} hard-fail={stats['hard_fail_count']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())