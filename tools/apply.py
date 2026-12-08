"""Build a Russian FLEngine_x64.dll from the translation catalog.

The translation dictionary is a plain JSON file ``source -> translation``::

    {
      "Marker settings": "Настройки маркеров",
      "Accept": "Принять",
      ...
    }

Missing keys fall back to the original English text, so a partially
translated dictionary is always safe to build.

Examples::

    # build into a separate file (safe, no admin needed)
    python tools/apply.py --out build/FLEngine_x64.ru.dll

    # install next to FL Studio (needs an elevated shell)
    python tools/apply.py --install
"""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import sys
from pathlib import Path

import dfm
import pe_res

DEFAULT_DLL = r"C:\Program Files\Image-Line\FL Studio 2026\FLEngine_x64.dll"


def load_dict(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    # allow both flat {"src": "dst"} and {"entries": {...}}
    if isinstance(data, dict) and "entries" in data and isinstance(data["entries"], dict):
        data = data["entries"]
    return {k: v for k, v in data.items() if isinstance(v, str) and v.strip()}


def translate_form(root: dfm.Node, mapping: dict, stats: dict) -> bool:
    changed = False
    for node, prop, val in list(root.all_strings()):
        src = val.data
        dst = mapping.get(src)
        if dst is None:
            stats["missing"] += 1
            continue
        if dst == src:
            stats["same"] += 1
            continue
        dfm.set_text(node, prop, dst)
        stats["translated"] += 1
        changed = True
    return changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", default=DEFAULT_DLL, help="source FLEngine_x64.dll")
    ap.add_argument("--dict", default="translations/ui_ru.json", help="translation dictionary")
    ap.add_argument("--out", help="write patched DLL here")
    ap.add_argument("--install", action="store_true",
                    help="replace the DLL in place (creates .en.dll backup)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src = Path(args.dll)
    if not src.exists():
        print(f"source DLL not found: {src}", file=sys.stderr)
        return 2

    mapping = load_dict(Path(args.dict))
    print(f"dictionary entries: {len(mapping)}")

    raw = src.read_bytes()
    pe = pe_res.PE(raw)
    entries = pe.resource_entries(pe_res.RT_RCDATA)

    blobs: dict[str, bytes] = {}
    stats = {"translated": 0, "missing": 0, "same": 0}
    forms = 0
    for name, (det, _) in sorted(entries.items()):
        rva, size = struct.unpack_from("<II", pe.data, det)
        blob = bytes(pe.data[pe.rva_to_off(rva):pe.rva_to_off(rva) + size])
        if not blob.startswith(b"TPF0"):
            continue
        try:
            root = dfm.parse(blob)
        except dfm.DFMError:
            continue
        forms += 1
        if translate_form(root, mapping, stats):
            blobs[name] = dfm.write(root)

    print(f"forms: {forms}, rebuilt: {len(blobs)}")
    print(f"translated props: {stats['translated']} "
          f"(untranslated: {stats['missing']}, identical: {stats['same']})")

    if args.dry_run:
        return 0

    pe.replace_resources(blobs)
    out = Path(args.out) if args.out else None

    if args.install:
        backup = src.with_name("FLEngine_x64.en.dll")
        if not backup.exists():
            shutil.copy2(src, backup)
            print(f"backup: {backup}")
        if out is None:
            out = src
    elif out is None:
        out = Path("build") / "FLEngine_x64.ru.dll"

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pe.tobytes())
    print(f"written: {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
