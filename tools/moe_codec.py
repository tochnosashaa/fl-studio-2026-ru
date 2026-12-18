"""Reader/writer for FL Studio's ``.moe`` language container.

The container is a thin obfuscation wrapper around a standard gettext
``.mo`` file::

    offset 0     4 bytes    version tag: 00 01 00 00
    offset 4   256 bytes    fixed block, identical in every language pack
    offset 260  N bytes     the .mo file XORed with a 2048-byte keystream
    offset ... 1 byte       00

The keystream is fixed (it does not depend on the language), so it can be
recovered from any one pack plus its decrypted ``.mo`` (see
``tools/mo_dump.py`` for getting the decrypted file out of a running FL
Studio).  Once recovered, packs can be decrypted and rebuilt locally.

This module is deliberately dependency-free.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import List, Tuple

MAGIC = 0x950412DE
HEADER_OFFSET = 260
KEY_LEN = 2048


class MoeError(Exception):
    pass


# --------------------------------------------------------------------------
# gettext MO
# --------------------------------------------------------------------------
def parse_mo(blob: bytes) -> List[Tuple[bytes, bytes]]:
    """Return [(msgid, msgstr), ...] including the PO header entry at [0]."""
    if len(blob) < 28:
        raise MoeError("MO too short")
    magic, rev, nstr, orig, trans = struct.unpack_from("<IIIII", blob, 0)
    if magic != MAGIC:
        raise MoeError(f"bad MO magic {magic:#x}")
    out = []
    for i in range(nstr):
        l1, o1 = struct.unpack_from("<II", blob, orig + 8 * i)
        l2, o2 = struct.unpack_from("<II", blob, trans + 8 * i)
        out.append((blob[o1:o1 + l1], blob[o2:o2 + l2]))
    return out


def _hashpjw(s: bytes) -> int:
    h = 0
    for c in s:
        h = (h << 4) + c
        g = h & 0xF0000000
        if g:
            h ^= g >> 24
            h ^= g
    return h & 0xFFFFFFFF


def _is_prime(x: int) -> bool:
    if x < 2:
        return False
    i = 2
    while i * i <= x:
        if x % i == 0:
            return False
        i += 1
    return True


def build_mo(pairs: List[Tuple[bytes, bytes]]) -> bytes:
    """Serialise [(msgid, msgstr)] into a gettext MO file (with hash table).

    Entries are sorted by msgid, as required by the MO spec.
    """
    pairs = sorted(pairs, key=lambda p: p[0])
    n = len(pairs)

    hs = 0
    if n >= 2:
        hs = int(n * 4 / 3)
        while not _is_prime(hs):
            hs += 1

    orig_tab = 28
    trans_tab = orig_tab + 8 * n
    hash_tab = trans_tab + 8 * n
    data_off = hash_tab + (4 * hs if hs else 0)

    data = bytearray()
    orig_entries = []
    trans_entries = []
    for msgid, msgstr in pairs:
        off = data_off + len(data)
        data += msgid + b"\x00"
        orig_entries.append((len(msgid), off))
        off = data_off + len(data)
        data += msgstr + b"\x00"
        trans_entries.append((len(msgstr), off))

    hashes = [0] * hs
    if hs:
        for i, (msgid, _) in enumerate(pairs):
            slot = _hashpjw(msgid) % hs
            while hashes[slot] != 0:
                slot = (slot + 1) % hs
            hashes[slot] = i + 1

    out = bytearray()
    out += struct.pack("<IIIIIII", MAGIC, 0, n, orig_tab, trans_tab,
                       hs, hash_tab if hs else 0)
    for length, off in orig_entries:
        out += struct.pack("<II", length, off)
    for length, off in trans_entries:
        out += struct.pack("<II", length, off)
    for value in hashes:
        out += struct.pack("<I", value)
    out += data
    return bytes(out)


# --------------------------------------------------------------------------
# .moe container
# --------------------------------------------------------------------------
@dataclass
class MoeKey:
    header: bytes   # first HEADER_OFFSET bytes of the container
    key: bytes      # KEY_LEN bytes of keystream

    def to_bytes(self) -> bytes:
        if len(self.header) != HEADER_OFFSET or len(self.key) != KEY_LEN:
            raise MoeError("bad key material")
        return self.header + self.key

    @classmethod
    def from_bytes(cls, blob: bytes) -> "MoeKey":
        if len(blob) != HEADER_OFFSET + KEY_LEN:
            raise MoeError("bad key file")
        return cls(blob[:HEADER_OFFSET], blob[HEADER_OFFSET:])


def derive_key(moe: bytes, mo: bytes) -> MoeKey:
    """Recover header + keystream from one encrypted/plaintext pair."""
    if not moe.startswith(b"\x00\x01\x00\x00"):
        raise MoeError("unexpected .moe version tag")
    if len(moe) < HEADER_OFFSET + len(mo):
        raise MoeError("plaintext is longer than the container")
    body = moe[HEADER_OFFSET:HEADER_OFFSET + len(mo)]
    stream = bytes(a ^ b for a, b in zip(body, mo))
    key = stream[:KEY_LEN]
    # The very last bytes of a pack may be padding/trailer; ignore the tail.
    check = max(0, len(stream) - 16)
    bad = sum(1 for i in range(check) if stream[i] != key[i % KEY_LEN])
    if bad > check * 0.001:
        raise MoeError(f"keystream is not {KEY_LEN}-periodic ({bad} mismatches)")
    return MoeKey(moe[:HEADER_OFFSET], key)


def decrypt(moe: bytes, key: MoeKey) -> bytes:
    if moe[:4] != key.header[:4]:
        raise MoeError("version tag mismatch")
    body = moe[HEADER_OFFSET:]
    if body.endswith(b"\x00"):
        body = body[:-1]
    return bytes(b ^ key.key[i % KEY_LEN] for i, b in enumerate(body))


def encrypt(mo: bytes, key: MoeKey) -> bytes:
    body = bytes(b ^ key.key[i % KEY_LEN] for i, b in enumerate(mo))
    return key.header + body + b"\x00"
