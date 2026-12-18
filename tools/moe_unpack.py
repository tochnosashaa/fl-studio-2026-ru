"""Decrypt (or build) FL Studio ``.moe`` language packs.

    # .moe -> .mo (needs a key file produced by moe_pack.py --save-key)
    python tools/moe_unpack.py --moe de.moe --key research/moe_key.bin --out de.mo

    # print statistics / sample entries of a pack
    python tools/moe_unpack.py --moe build/ru.moe --key research/moe_key.bin --stats

    # build an "English" pack (all translations disabled) for the RU/EN toggle
    python tools/moe_pack.py --key research/moe_key.bin \
        --dict /dev/null --out build/en.moe      # see --fallback english
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import moe_codec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--moe", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--out", help="write decrypted .mo here")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--show", type=int, default=0, help="print N sample entries")
    args = ap.parse_args()

    key = moe_codec.MoeKey.from_bytes(Path(args.key).read_bytes())
    blob = Path(args.moe).read_bytes()
    mo = moe_codec.decrypt(blob, key)

    if args.out:
        Path(args.out).write_bytes(mo)
        print(f"written: {args.out} ({len(mo):,} bytes)")

    if args.stats or args.show:
        entries = moe_codec.parse_mo(mo)
        header = entries[0][1].decode("utf-8", "replace")
        translated = sum(1 for m, s in entries[1:] if s != m)
        print(f"entries: {len(entries):,}  translated: {translated:,} "
              f"({translated / max(1, len(entries) - 1):.1%})")
        for line in header.splitlines():
            if line.startswith(("Language:", "Project-Id-Version:")):
                print("  " + line)
        for msgid, msgstr in entries[1:1 + max(0, args.show)]:
            print(f"  {msgid[:60]!r} -> {msgstr[:60]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
