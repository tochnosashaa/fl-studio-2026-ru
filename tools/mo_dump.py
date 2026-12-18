"""Dump the decrypted gettext ``.mo`` blob from a running FL Studio process.

FL Studio decrypts ``System/Languages/<code>.moe`` in memory before handing
it to the gettext layer.  Scanning the process for the MO magic gives us a
plaintext copy of a pack that is otherwise stored encrypted on disk - the
key to either cracking the container format (path A) or feeding the
translation table to a runtime hook (path B).

Usage::

    python tools/mo_dump.py --out research/de_plain.mo
    python tools/mo_dump.py --pid 1234 --anchor "Language: de"
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import struct
import subprocess
import sys
from pathlib import Path

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400

MEM_COMMIT = 0x1000
PAGE_NOACCESS = 0x01
PAGE_GUARD = 0x100

MO_MAGIC = b"\xde\x12\x04\x95"
CHUNK = 8 << 20


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wt.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wt.DWORD),
        ("Protect", wt.DWORD),
        ("Type", wt.DWORD),
    ]


k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p,
                               ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.ReadProcessMemory.restype = wt.BOOL


def find_pid(name: str = "FL64.exe") -> int:
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                         capture_output=True).stdout.decode("mbcs", "replace")
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name.lower():
            return int(parts[1])
    raise SystemExit(f"{name} is not running")


def regions(handle, max_addr: int = 0x7FFFFFFF0000):
    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
    while addr < max_addr:
        if k32.VirtualQueryEx(handle, ctypes.c_void_p(addr), ctypes.byref(mbi),
                              ctypes.sizeof(mbi)) == 0:
            break
        base = mbi.BaseAddress or 0
        size = mbi.RegionSize
        if size == 0:
            break
        yield base, size, mbi
        addr = base + size


def read(handle, addr: int, size: int) -> bytes:
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    if not k32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size,
                                 ctypes.byref(got)):
        return b""
    return buf.raw[:got.value]


def scan(handle, needle: bytes, limit_regions=None):
    """Yield (address, context_bytes) for every hit of ``needle``."""
    hits = []
    for base, size, mbi in regions(handle):
        if mbi.State != MEM_COMMIT:
            continue
        if mbi.Protect & PAGE_NOACCESS or mbi.Protect & PAGE_GUARD:
            continue
        if size > 4 << 30:
            continue
        pos = 0
        tail = b""
        while pos < size:
            n = min(CHUNK, size - pos)
            data = read(handle, base + pos, n)
            if not data:
                break
            blob = tail + data
            start = 0
            while True:
                idx = blob.find(needle, start)
                if idx < 0:
                    break
                hits.append((base + pos - len(tail) + idx, blob[idx:idx + 64]))
                start = idx + 1
            tail = blob[-len(needle):]
            pos += n
    return hits


def mo_size(handle, addr: int) -> int:
    hdr = read(handle, addr, 28)
    if len(hdr) < 20:
        return 0
    magic, rev, nstr, orig, trans = struct.unpack("<IIIII", hdr[:20])
    if magic != 0x950412DE or rev != 0 or not (0 < nstr < 500_000):
        return 0
    if not (28 <= orig < 1 << 24 and 28 <= trans < 1 << 24):
        return 0
    span = max(orig, trans) + 8 * nstr
    tables = read(handle, addr, span)
    if len(tables) < span:
        return 0
    end = span
    for base in (orig, trans):
        for i in range(nstr):
            length, off = struct.unpack_from("<II", tables, base + 8 * i)
            if off + length > 64 << 20:
                return 0
            end = max(end, off + length)
    return end


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int)
    ap.add_argument("--anchor", default="Language: de")
    ap.add_argument("--out", default="research/fl_plain.mo")
    args = ap.parse_args()

    pid = args.pid or find_pid()
    print(f"FL Studio pid: {pid}")
    handle = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
    if not handle:
        raise SystemExit(f"OpenProcess failed: {ctypes.get_last_error()}")

    print("scanning for MO magic ...")
    hits = scan(handle, MO_MAGIC)
    print(f"  {len(hits)} candidate(s)")
    best = None
    for addr, ctx in hits:
        size = mo_size(handle, addr)
        if size:
            print(f"  {addr:#x}: valid MO, {size:,} bytes")
            if best is None or size > best[1]:
                best = (addr, size)
    if best:
        blob = read(handle, best[0], best[1])
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(blob)
        print(f"dumped -> {out} ({len(blob):,} bytes)")
        header = blob[:blob.find(b"\x00", 0)] if b"\x00" in blob[:600] else b""
        return 0

    print("no valid MO header; looking for PO header text ...")
    for addr, ctx in scan(handle, args.anchor.encode()):
        print(f"  anchor at {addr:#x}: {ctx!r}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
