#!/usr/bin/env python3
"""Build a focused retry queue for strings the first API pass left in English.

Selects hard-failed rows with hard reason identical_to_en where the German
hint differs from English (a sign the string is meant to be localized) and
skips identifier-looking strings (underscores, camelCase, digits, filenames).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moe_codec

BASE = Path(__file__).parent.parent


def identifier_like(s: str) -> bool:
    if "_" in s:
        return True
    if re.search(r"[a-z][A-Z]", s):
        return True
    if re.search(r"\d", s):
        return True
    return False


def main() -> int:
    entries = moe_codec.parse_mo((BASE / "research/de_plain.mo").read_bytes())[1:]
    catalog = {m.decode("utf-8", "replace"): s.decode("utf-8", "replace") for m, s in entries}
    review = json.loads((BASE / "translations/batches/api_review.json").read_text(encoding="utf-8"))

    items = []
    for row in review["hard_fail"]:
        msgid = row["msgid"]
        if "identical_to_en" not in row["hard"]:
            continue
        de = catalog.get(msgid, "")
        if not de or de == msgid or identifier_like(msgid):
            continue
        items.append({"msgid": msgid, "de": de})

    out_dir = BASE / "translations/batches_retry"
    out_dir.mkdir(parents=True, exist_ok=True)
    # clear previous queue files
    for old in out_dir.glob("batch_*.json"):
        old.unlink()
    path = out_dir / "batch_retry.json"
    path.write_text(json.dumps({"meta": {"type": "retry", "size": len(items)}, "items": items},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"retry queue: {len(items)} items -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
