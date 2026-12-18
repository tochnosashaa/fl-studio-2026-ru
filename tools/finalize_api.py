#!/usr/bin/env python3
"""Validate and merge API translation results into messages_ru.json.

Input: translations/batches/api/*.json, each is an array of {"msgid","ru"}.
Catalog (English msgid + German hint) comes from research/de_plain.mo.

Outputs:
  translations/batches/api_review.json   - hard-fails / soft-warns for review
  translations/messages_ru.json          - updated (with .bak backup)
  coverage summary on stdout

Usage:
  python tools/finalize_api.py                 # dry run, report only
  python tools/finalize_api.py --apply         # write into messages_ru.json
  python tools/finalize_api.py --apply --force # also merge soft-warn-only items
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moe_codec
import validate


def substantially_translatable(s: str) -> bool:
    """True if the string contains ordinary words that must be translated."""
    t = s
    for token in ("%s", "%d", "%%", "%.0f", "%.1f", "%.2f", "%.3f", "%f"):
        t = t.replace(token, " ")
    t = re.sub(r"\b(dB|dBFS|Hz|kHz|MHz|fps|kbps|LUFS|ms|px|oct|%)", " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\*?\.[A-Za-z0-9]{1,5}\b", " ", t)          # file extensions
    t = re.sub(r"\b[A-Z0-9]{1,6}\b", " ", t)               # short uppercase codes
    return re.search(r"[A-Za-z][a-z]{2,}", t) is not None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-dir", default="translations/batches/api")
    ap.add_argument("--dict", default="translations/messages_ru.json")
    ap.add_argument("--base-mo", default="research/de_plain.mo")
    ap.add_argument("--glossary", default="glossary/terms_ru_en.json")
    ap.add_argument("--review", default="translations/batches/api_review.json")
    ap.add_argument("--fixes", default="translations/batches/api_fixes.json",
                    help="optional msgid -> ru overrides produced by repair_hard.py")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="merge soft-warn-only items too (hard-fails never merge)")
    args = ap.parse_args()

    base = Path(__file__).parent.parent
    api_dir = base / args.api_dir
    dict_path = base / args.dict

    validate.load_glossary(base / args.glossary)

    entries = moe_codec.parse_mo((base / args.base_mo).read_bytes())[1:]
    # msgid is the English source; msgstr is the German hint
    catalog = {m.decode("utf-8", "replace"): s.decode("utf-8", "replace") for m, s in entries}

    results = {}
    files = sorted(api_dir.glob("*.json")) if api_dir.exists() else []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict) and "items" in data:
            data = data["items"]
        for row in data:
            if isinstance(row, dict) and row.get("msgid") and row.get("ru"):
                results.setdefault(row["msgid"], row["ru"])

    fixes_path = base / args.fixes
    if fixes_path.exists():
        fixes_data = json.loads(fixes_path.read_text(encoding="utf-8"))
        if isinstance(fixes_data, dict) and "entries" in fixes_data:
            fixes_data = fixes_data["entries"]
        for msgid, ru in fixes_data.items():
            if isinstance(msgid, str) and isinstance(ru, str):
                results[msgid] = ru

    current = json.loads(dict_path.read_text(encoding="utf-8")) if dict_path.exists() else {"entries": {}}
    current_entries = current.get("entries", {})

    hard_fail, soft_warn, clean, unknown, repaired, skipped_technical = [], [], [], [], [], []
    for msgid, ru in results.items():
        if msgid not in catalog:
            unknown.append(msgid)
            continue
        # msgid is the English source; catalog[msgid] is the German hint
        en = msgid
        de = catalog[msgid]
        # auto-repair leading/trailing whitespace (models commonly strip it)
        fixed = ru
        lead = en[:len(en) - len(en.lstrip())]
        trail = en[len(en.rstrip()):]
        if lead and not fixed.startswith(lead):
            fixed = lead + fixed.lstrip()
        if trail and not fixed.endswith(trail):
            fixed = fixed.rstrip() + trail
        if fixed != ru:
            repaired.append({"msgid": msgid, "from": ru, "to": fixed})
            ru = fixed

        hard, soft = validate.validate_item(en, de, ru)
        if ru == en and not substantially_translatable(en):
            # technical label left as-is on purpose: not an error, just skip
            skipped_technical.append(msgid)
            continue
        row = {"msgid": msgid, "ru": ru, "hard": hard, "soft": soft}
        if hard:
            hard_fail.append(row)
        elif soft:
            soft_warn.append(row)
        else:
            clean.append(row)

    merged = {r["msgid"]: r["ru"] for r in clean}
    if args.force:
        merged.update({r["msgid"]: r["ru"] for r in soft_warn})
    # keep already translated items the API didn't touch
    for k, v in current_entries.items():
        merged.setdefault(k, v)

    review = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "files": len(files),
        "results": len(results),
        "clean": len(clean),
        "whitespace_repaired": repaired,
        "skipped_technical_count": len(skipped_technical),
        "soft_warn": soft_warn,
        "hard_fail": hard_fail,
        "unknown_msgid": unknown,
    }
    (base / args.review).write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")

    total = len(catalog)
    print(f"api files: {len(files)}  results: {len(results)}")
    print(f"clean: {len(clean)}  soft-warn: {len(soft_warn)}  hard-fail: {len(hard_fail)}  "
          f"unknown: {len(unknown)}  skipped-tech: {len(skipped_technical)}")
    print(f"catalog: {total}  would be translated: {len(merged)} ({len(merged)/total:.1%})")
    print(f"review written: {base / args.review}")

    if args.apply:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = dict_path.with_suffix(f".bak_{ts}.json")
        shutil.copy2(dict_path, backup)
        current["entries"] = merged
        dict_path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"backup: {backup}")
        print(f"written: {dict_path}  entries: {len(merged)}")
    else:
        print("dry run (add --apply to write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())