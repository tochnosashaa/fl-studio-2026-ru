#!/usr/bin/env python3
"""Merge hand-written dictionary additions into messages_ru.json."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
import shutil

BASE = Path(__file__).parent.parent
main_path = BASE / "translations/messages_ru.json"
extra_path = BASE / "translations/manual_extra_ru.json"

data = json.loads(main_path.read_text(encoding="utf-8"))
entries = data.setdefault("entries", {})
extra = json.loads(extra_path.read_text(encoding="utf-8"))
before = len(entries)
changed = 0
for k, v in extra.items():
    if entries.get(k) != v:
        entries[k] = v
        changed += 1

ts = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = main_path.with_suffix(f".bak_{ts}.json")
shutil.copy2(main_path, backup)
main_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"manual extras: {changed} changed, total {len(entries)}")
print(f"backup: {backup}")
