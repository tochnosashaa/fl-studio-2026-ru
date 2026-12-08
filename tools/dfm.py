"""Delphi binary DFM (form resource) reader/writer.

FL Studio stores all of its VCL dialogs as ``RCDATA`` resources in
``FLEngine_x64.dll``.  Every resource is a binary ``TPF0`` stream that is
read by Delphi's ``TReader`` at runtime.  The stream is fully
self-describing: every string carries its own length and every value its
type tag, so a resource can be rebuilt from scratch with a different size
without breaking anything.

This module parses such a stream into a small object tree, lets you walk
and edit the string values, and serialises the tree back to bytes.

Value tags (Delphi ``TValueType``)::

    vaNull=0  vaList=1   vaInt8=2   vaInt16=3  vaInt32=4  vaExtended=5
    vaString=6 vaIdent=7 vaFalse=8  vaTrue=9   vaBinary=10 vaSet=11
    vaLString=12 vaNil=13 vaCollection=14 vaSingle=15 vaCurrency=16
    vaDate=17 vaWString=18 vaInt64=19 vaUTF8String=20 vaDouble=21
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Any, List, Optional


VA_NULL = 0
VA_LIST = 1
VA_INT8 = 2
VA_INT16 = 3
VA_INT32 = 4
VA_EXTENDED = 5
VA_STRING = 6
VA_IDENT = 7
VA_FALSE = 8
VA_TRUE = 9
VA_BINARY = 10
VA_SET = 11
VA_LSTRING = 12
VA_NIL = 13
VA_COLLECTION = 14
VA_SINGLE = 15
VA_CURRENCY = 16
VA_DATE = 17
VA_WSTRING = 18
VA_INT64 = 19
VA_UTF8STRING = 20
VA_DOUBLE = 21

# Fixed-size value tags -> byte width
_FIXED = {
    VA_INT8: 1,
    VA_INT16: 2,
    VA_INT32: 4,
    VA_EXTENDED: 10,
    VA_SINGLE: 4,
    VA_CURRENCY: 8,
    VA_DATE: 8,
    VA_INT64: 8,
    VA_DOUBLE: 8,
}

STRING_TAGS = {VA_STRING, VA_LSTRING, VA_WSTRING, VA_UTF8STRING}


class DFMError(Exception):
    pass


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def byte(self) -> int:
        if self.pos >= len(self.data):
            raise DFMError("unexpected end of stream")
        b = self.data[self.pos]
        self.pos += 1
        return b

    def raw(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise DFMError("unexpected end of stream")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def u32(self) -> int:
        return struct.unpack("<I", self.raw(4))[0]

    def short_string(self) -> str:
        n = self.byte()
        if n == 0xFF:
            n = self.u32()
        return self.raw(n).decode("cp1252", "replace")


class _Writer:
    def __init__(self):
        self.buf = bytearray()

    def byte(self, b: int) -> None:
        self.buf.append(b & 0xFF)

    def raw(self, b: bytes) -> None:
        self.buf += b

    def u32(self, v: int) -> None:
        self.buf += struct.pack("<I", v)

    def short_string(self, s: str) -> None:
        b = s.encode("cp1252", "replace")
        if len(b) >= 0xFF:
            self.byte(0xFF)
            self.u32(len(b))
        else:
            self.byte(len(b))
        self.raw(b)


@dataclass
class Value:
    """A single property value; ``kind`` is the vaXxx tag."""
    kind: int
    data: Any = None

    def is_string(self) -> bool:
        return self.kind in STRING_TAGS


@dataclass
class Node:
    cls: str
    name: str
    props: List[tuple] = field(default_factory=list)   # (prop_name, Value)
    children: List["Node"] = field(default_factory=list)
    flags: int = 0
    childpos: Optional[int] = None

    # -- convenience --------------------------------------------------
    def walk(self):
        yield self
        for ch in self.children:
            yield from ch.walk()

    def all_strings(self):
        """Yield (node, prop_name, Value) for every string property."""
        for node in self.walk():
            for pname, val in node.props:
                if val.is_string() and isinstance(val.data, str):
                    yield node, pname, val


def _read_value(r: _Reader) -> Value:
    tag = r.byte()
    if tag in _FIXED:
        return Value(tag, r.raw(_FIXED[tag]))
    if tag == VA_NULL:
        return Value(tag)
    if tag == VA_NIL:
        return Value(tag)
    if tag == VA_FALSE:
        return Value(tag, False)
    if tag == VA_TRUE:
        return Value(tag, True)
    if tag in (VA_STRING, VA_LSTRING):
        n = r.byte() if tag == VA_STRING else r.u32()
        if n == 0xFF and tag == VA_STRING:
            n = r.u32()
        return Value(tag, r.raw(n).decode("cp1252", "replace"))
    if tag == VA_UTF8STRING:
        n = r.u32()
        return Value(tag, r.raw(n).decode("utf-8", "replace"))
    if tag == VA_WSTRING:
        n = r.u32()
        return Value(tag, r.raw(n * 2).decode("utf-16-le", "replace"))
    if tag == VA_IDENT:
        return Value(tag, r.short_string())
    if tag == VA_BINARY:
        n = r.u32()
        return Value(tag, r.raw(n))
    if tag == VA_SET:
        items = []
        while True:
            item = r.short_string()
            if not item:
                break
            items.append(item)
        return Value(tag, items)
    if tag == VA_LIST:
        items = []
        while r.pos < len(r.data):
            if r.data[r.pos] == VA_NULL:
                r.pos += 1
                break
            items.append(_read_value(r))
        return Value(tag, items)
    if tag == VA_COLLECTION:
        items = []
        while True:
            if r.byte() == 0:
                break
            props = _read_props(r)
            items.append(props)
        return Value(tag, items)
    raise DFMError(f"unknown value tag {tag} at offset {r.pos - 1}")


def _read_props(r: _Reader) -> List[tuple]:
    props: List[tuple] = []
    while True:
        pname = r.short_string()
        if not pname:
            return props
        props.append((pname, _read_value(r)))


def _read_node(r: _Reader, flags: int = 0, childpos: Optional[int] = None) -> Node:
    cls = r.short_string()
    name = r.short_string()
    props = _read_props(r)
    node = Node(cls=cls, name=name, props=props, flags=flags, childpos=childpos)
    while True:
        b = r.byte()
        if b == 0:
            break
        if b != 0xFF and b >= 0xF0:
            # 0xF0 | flags precedes every child component.
            cflags = b & 0x0F
            cpos = None
            if cflags & 0x02:          # ffChildPos
                cpos = struct.unpack("<H", r.raw(2))[0]
            node.children.append(_read_node(r, cflags, cpos))
        else:
            # A bare length byte: child without a prefix.
            r.pos -= 1
            node.children.append(_read_node(r))
    return node


def parse(data: bytes) -> Node:
    if not data.startswith(b"TPF0"):
        raise DFMError("not a binary DFM stream")
    r = _Reader(data)
    r.pos = 4
    flags = 0
    childpos: Optional[int] = None
    if 0xF0 <= r.data[r.pos] < 0xFF:
        flags = r.byte() & 0x0F
        if flags & 0x02:
            childpos = struct.unpack("<H", r.raw(2))[0]
    root = _read_node(r, flags, childpos)
    if r.pos != len(r.data):
        raise DFMError(f"trailing bytes: parsed {r.pos} of {len(r.data)}")
    return root


def _write_value(w: _Writer, v: Value) -> None:
    w.byte(v.kind)
    if v.kind in _FIXED:
        w.raw(v.data)
    elif v.kind in (VA_NULL, VA_NIL):
        pass
    elif v.kind == VA_FALSE:
        pass
    elif v.kind == VA_TRUE:
        pass
    elif v.kind == VA_STRING:
        w.short_string(v.data)
    elif v.kind == VA_LSTRING:
        b = v.data.encode("cp1252", "replace")
        w.u32(len(b))
        w.raw(b)
    elif v.kind == VA_UTF8STRING:
        b = v.data.encode("utf-8")
        w.u32(len(b))
        w.raw(b)
    elif v.kind == VA_WSTRING:
        b = v.data.encode("utf-16-le")
        w.u32(len(b) // 2)
        w.raw(b)
    elif v.kind == VA_IDENT:
        w.short_string(v.data)
    elif v.kind == VA_BINARY:
        w.u32(len(v.data))
        w.raw(v.data)
    elif v.kind == VA_SET:
        for item in v.data:
            w.short_string(item)
        w.short_string("")
    elif v.kind == VA_LIST:
        for item in v.data:
            _write_value(w, item)
        w.byte(VA_NULL)
    elif v.kind == VA_COLLECTION:
        for props in v.data:
            w.byte(1)
            _write_props(w, props)
        w.byte(0)
    else:
        raise DFMError(f"cannot write tag {v.kind}")


def _write_props(w: _Writer, props: List[tuple]) -> None:
    for pname, val in props:
        w.short_string(pname)
        _write_value(w, val)
    w.short_string("")


def _write_node(w: _Writer, n: Node) -> None:
    if n.flags:
        w.byte(0xF0 | n.flags)
        if n.flags & 0x02 and n.childpos is not None:
            w.raw(struct.pack("<H", n.childpos))
    w.short_string(n.cls)
    w.short_string(n.name)
    _write_props(w, n.props)
    for ch in n.children:
        if ch.flags or ch.childpos is not None:
            flags = ch.flags or 0x02
            w.byte(0xF0 | flags)
            if flags & 0x02:
                w.raw(struct.pack("<H", ch.childpos or 0))
        _write_node(w, Node(ch.cls, ch.name, ch.props, ch.children, 0, None))
    w.byte(0)


def write(root: Node) -> bytes:
    w = _Writer()
    w.raw(b"TPF0")
    _write_node(w, root)
    return bytes(w.buf)


def set_text(node: Node, prop: str, text: str) -> bool:
    """Replace a string property, switching to UTF-8 when non-ASCII."""
    for pname, val in node.props:
        if pname != prop or not val.is_string():
            continue
        if text.isascii():
            val.kind = VA_STRING if len(text) < 0xFF else VA_LSTRING
        else:
            val.kind = VA_UTF8STRING
        val.data = text
        return True
    return False
