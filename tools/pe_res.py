"""Minimal PE resource patching helpers (stdlib only).

Replacement data is appended to the end of the last section and the
corresponding ``IMAGE_RESOURCE_DATA_ENTRY`` records are repointed.  This
keeps the resource directory itself untouched and works for DLLs of any
size, without adding a new section header.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Dict, Tuple

RT_RCDATA = 10


class PEError(Exception):
    pass


@dataclass
class Section:
    index: int
    name: str
    va: int
    vsize: int
    raw_ptr: int
    raw_size: int
    header_off: int


class PE:
    def __init__(self, data: bytes):
        self.data = bytearray(data)
        if self.data[:2] != b"MZ":
            raise PEError("not a PE file")
        e_lfanew = struct.unpack_from("<I", self.data, 0x3C)[0]
        if self.data[e_lfanew:e_lfanew + 4] != b"PE\0\0":
            raise PEError("bad PE signature")
        self.nt = e_lfanew
        coff = e_lfanew + 4
        self.num_sections = struct.unpack_from("<H", self.data, coff + 2)[0]
        self.opt_size = struct.unpack_from("<H", self.data, coff + 16)[0]
        self.opt = coff + 20
        self.magic = struct.unpack_from("<H", self.data, self.opt)[0]
        if self.magic == 0x20B:
            self.file_align = struct.unpack_from("<I", self.data, self.opt + 36)[0]
            self.sect_align = struct.unpack_from("<I", self.data, self.opt + 32)[0]
            self.size_of_image_off = self.opt + 56
            self.data_dirs = self.opt + 112
            self.num_dirs = struct.unpack_from("<I", self.data, self.opt + 108)[0]
        elif self.magic == 0x10B:
            self.file_align = struct.unpack_from("<I", self.data, self.opt + 36)[0]
            self.sect_align = struct.unpack_from("<I", self.data, self.opt + 32)[0]
            self.size_of_image_off = self.opt + 56
            self.data_dirs = self.opt + 96
            self.num_dirs = struct.unpack_from("<I", self.data, self.opt + 92)[0]
        else:
            raise PEError("unknown optional header magic")
        self.sections = []
        sec_off = self.opt + self.opt_size
        for i in range(self.num_sections):
            off = sec_off + i * 40
            name = bytes(self.data[off:off + 8]).rstrip(b"\0").decode("latin1")
            vsize, va, raw_size, raw_ptr = struct.unpack_from("<IIII", self.data, off + 8)
            self.sections.append(Section(i, name, va, vsize, raw_ptr, raw_size, off))

    # ------------------------------------------------------------------
    def rva_to_off(self, rva: int) -> int:
        for s in self.sections:
            span = max(s.vsize, s.raw_size)
            if s.va <= rva < s.va + span:
                return s.raw_ptr + (rva - s.va)
        raise PEError(f"RVA {rva:#x} not mapped")

    def off_to_rva(self, off: int) -> int:
        for s in self.sections:
            if s.raw_ptr <= off < s.raw_ptr + s.raw_size:
                return s.va + (off - s.raw_ptr)
        raise PEError(f"offset {off:#x} not mapped")

    # ------------------------------------------------------------------
    def resource_entries(self, rtype: int = RT_RCDATA) -> Dict[str, Tuple[int, int]]:
        """Map resource name -> (data_entry_rva, data_entry_file_offset)."""
        ddir_rva, ddir_size = struct.unpack_from("<II", self.data, self.data_dirs + 16)
        if not ddir_rva:
            return {}
        root_off = self.rva_to_off(ddir_rva)
        out: Dict[str, Tuple[int, int]] = {}
        n_entries = (struct.unpack_from("<H", self.data, root_off + 12)[0]
                     + struct.unpack_from("<H", self.data, root_off + 14)[0])
        for i in range(n_entries):
            e = root_off + 16 + i * 8
            name_field, target = struct.unpack_from("<II", self.data, e)
            is_name = bool(name_field & 0x80000000)
            if is_name or name_field != rtype:
                continue
            tdir = root_off + (target & 0x7FFFFFFF)
            n2 = (struct.unpack_from("<H", self.data, tdir + 12)[0]
                  + struct.unpack_from("<H", self.data, tdir + 14)[0])
            for j in range(n2):
                e2 = tdir + 16 + j * 8
                nf2, t2 = struct.unpack_from("<II", self.data, e2)
                if nf2 & 0x80000000:
                    n_off = root_off + (nf2 & 0x7FFFFFFF)
                    n_len = struct.unpack_from("<H", self.data, n_off)[0]
                    nm = self.data[n_off + 2:n_off + 2 + n_len * 2].decode("utf-16-le")
                else:
                    nm = str(nf2)
                ldir = root_off + (t2 & 0x7FFFFFFF)
                if struct.unpack_from("<H", self.data, ldir + 12)[0] == 0 and \
                   struct.unpack_from("<H", self.data, ldir + 14)[0] == 0:
                    continue
                e3 = ldir + 16
                _, t3 = struct.unpack_from("<II", self.data, e3)
                out[nm] = (root_off + t3, root_off + t3)
        return out

    def resource_data(self, name: str) -> bytes:
        entries = self.resource_entries()
        if name not in entries:
            raise PEError(f"resource {name} not found")
        det, _ = entries[name]
        rva, size = struct.unpack_from("<II", self.data, det)
        off = self.rva_to_off(rva)
        return bytes(self.data[off:off + size])

    # ------------------------------------------------------------------
    def replace_resources(self, blobs: Dict[str, bytes]) -> None:
        """Put ``blobs`` into a new read-only section and repoint the entries."""
        if not blobs:
            return
        entries = self.resource_entries()
        missing = [n for n in blobs if n not in entries]
        if missing:
            raise PEError(f"unknown resources: {missing}")

        # The Authenticode table lives at the very end of the file; remove it so
        # that the new section can be appended (the signature is invalid anyway).
        sec_rva, sec_size = struct.unpack_from("<II", self.data, self.data_dirs + 32)
        if sec_rva and sec_rva + sec_size == len(self.data):
            del self.data[sec_rva:]

        sec_table_end = self.opt + self.opt_size + self.num_sections * 40
        if sec_table_end + 40 > struct.unpack_from("<I", self.data, self.opt + 60)[0]:
            raise PEError("no room for a new section header")
        if self.num_sections >= 96:
            raise PEError("too many sections")

        last_va_end = max(s.va + max(s.vsize, s.raw_size) for s in self.sections)
        new_va = (last_va_end + self.sect_align - 1) // self.sect_align * self.sect_align
        raw = len(self.data)
        pad = (-raw) % self.file_align
        self.data.extend(b"\0" * pad)
        raw = len(self.data)

        payload = bytearray()
        new_rvas: Dict[str, Tuple[int, int]] = {}
        for name, blob in sorted(blobs.items()):
            while len(payload) % 16:
                payload.append(0)
            new_rvas[name] = (new_va + len(payload), len(blob))
            payload.extend(blob)
        self.data.extend(payload)

        # section header
        hdr = sec_table_end
        self.data[hdr:hdr + 8] = b".rures\0\0"
        struct.pack_into("<I", self.data, hdr + 8, len(payload))        # VirtualSize
        struct.pack_into("<I", self.data, hdr + 12, new_va)             # VirtualAddress
        struct.pack_into("<I", self.data, hdr + 16, len(payload))       # SizeOfRawData
        struct.pack_into("<I", self.data, hdr + 20, raw)                # PointerToRawData
        struct.pack_into("<I", self.data, hdr + 24, 0)                  # relocs
        struct.pack_into("<I", self.data, hdr + 28, 0)                  # linenums
        struct.pack_into("<H", self.data, hdr + 32, 0)                  # reloc count
        struct.pack_into("<H", self.data, hdr + 34, 0)                  # line count
        struct.pack_into("<I", self.data, hdr + 36, 0x40000040)         # INITIALIZED_DATA | MEM_READ

        struct.pack_into("<H", self.data, self.nt + 6, self.num_sections + 1)
        new_image = (new_va + len(payload) + self.sect_align - 1) // self.sect_align * self.sect_align
        struct.pack_into("<I", self.data, self.size_of_image_off, new_image)
        # drop the (now bogus) security directory
        struct.pack_into("<II", self.data, self.data_dirs + 32, 0, 0)

        for name, (rva, size) in new_rvas.items():
            det, _ = entries[name]
            struct.pack_into("<II", self.data, det, rva, size)

    def tobytes(self) -> bytes:
        return bytes(self.data)
