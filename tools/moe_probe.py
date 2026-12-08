"""Research helper for FL Studio's ``.moe`` language files.

What we know so far (see ``docs/FINDINGS.md``):

* ``System/Languages/<code>.moe`` is a gettext ``.mo`` file wrapped in a
  custom envelope (first four bytes ``00 01 00 00``).
* The payload is NOT plaintext and NOT a standard compression container:
  byte entropy is ~7.9 bit/byte over the whole file, yet the first
  ~116 KB are byte-identical between de/ja/ko/vi/zh packs (the shared
  English msgid table), so the transform is deterministic and
  position-independent.
* ``FLEngine_x64.dll`` contains a full plaintext Chinese ``.mo`` blob
  (11 646 entries), which can be used as a known-plaintext reference.

This script prints a structural report and dumps the embedded ``.mo``.
Run it before/after any new idea - it is the lab bench for cracking the
container.

Usage::

    python tools/moe_probe.py --dll ".../FLEngine_x64.dll" \
        --lang-dir ".../System/Languages" --dump-embedded embedded_zh.mo
"""

from __future__ import annotations

import argparse
import collections
import math
import struct
from pathlib import Path

MO_MAGIC_LE = b"\xde\x12\x04\x95"


def entropy(buf: bytes) -> float:
    if not buf:
        return 0.0
    counts = collections.Counter(buf)
    n = len(buf)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def band_report(data: bytes, band: int = 8192) -> None:
    print("  entropy bands (every %d KB):" % (band // 1024))
    line = []
    for i in range(0, len(data), band):
        line.append(f"{entropy(data[i:i + band]):.2f}")
        if len(line) == 16:
            print("   ", " ".join(line))
            line = []
    if line:
        print("   ", " ".join(line))


def find_embedded_mo(dll: bytes) -> list[tuple[int, int, int]]:
    """Return (offset, nstrings, size) for every valid MO header in ``dll``."""
    found = []
    start = 0
    while True:
        pos = dll.find(MO_MAGIC_LE, start)
        if pos < 0:
            break
        start = pos + 1
        if pos + 28 > len(dll):
            continue
        magic, rev, nstr, orig, trans = struct.unpack_from("<IIIII", dll, pos)
        if rev != 0 or not (0 < nstr < 1_000_000) or orig < 28 or trans < 28:
            continue
        end = 0
        ok = True
        for idx in range(nstr):
            for base in (orig, trans):
                off = base + 8 * idx
                if off + 8 > len(dll):
                    ok = False
                    break
                length, soff = struct.unpack_from("<II", dll, pos + off)
                end = max(end, off + 8 + 0)
                end = max(end, soff + length)
            if not ok:
                break
        if ok and pos + end <= len(dll):
            found.append((pos, nstr, end))
    return found


def parse_mo(blob: bytes) -> list[tuple[bytes, bytes]]:
    _, _, nstr, orig, trans = struct.unpack_from("<IIIII", blob, 0)
    pairs = []
    for idx in range(nstr):
        l1, o1 = struct.unpack_from("<II", blob, orig + 8 * idx)
        l2, o2 = struct.unpack_from("<II", blob, trans + 8 * idx)
        pairs.append((blob[o1:o1 + l1], blob[o2:o2 + l2]))
    return pairs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", required=True)
    ap.add_argument("--lang-dir", required=True)
    ap.add_argument("--dump-embedded")
    ap.add_argument("--show", type=int, default=8, help="sample entries")
    args = ap.parse_args()

    dll = Path(args.dll).read_bytes()
    print("== embedded MO blobs in DLL ==")
    blobs = find_embedded_mo(dll)
    for off, nstr, size in blobs:
        print(f"  offset {off:#x}  entries {nstr}  size {size:,}")
    if blobs and args.dump_embedded:
        off, nstr, size = max(blobs, key=lambda b: b[1])
        Path(args.dump_embedded).write_bytes(dll[off:off + size])
        print(f"  dumped -> {args.dump_embedded}")
        pairs = parse_mo(dll[off:off + size])
        for msgid, msgstr in pairs[1:args.show + 1]:
            print(f"    {msgid!r} -> {msgstr!r}")

    lang_dir = Path(args.lang_dir)
    print("\n== .moe packs ==")
    packs = {}
    for p in sorted(lang_dir.glob("*.moe")):
        data = p.read_bytes()
        packs[p.stem] = data
        print(f"  {p.name:<8} {len(data):>8,} bytes  header={data[:4].hex()}  "
              f"entropy={entropy(data):.3f}")
    if not packs:
        return 0

    first = next(iter(packs))
    print(f"\n  entropy profile of {first}.moe:")
    band_report(packs[first])

    names = sorted(packs)
    if len(names) > 1:
        print("\n  identical-prefix matrix (bytes shared before the first difference):")
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                x, y = packs[a], packs[b]
                n = min(len(x), len(y))
                d = next((k for k in range(n) if x[k] != y[k]), n)
                print(f"    {a}/{b}: {d:,}")


if __name__ == "__main__":
    raise SystemExit(main())
