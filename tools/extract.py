"""Extract every translatable string from FL Studio's DFM form resources.

Usage::

    python tools/extract.py "C:/Program Files/Image-Line/FL Studio 2026/FLEngine_x64.dll" \
        --out translations/dfm_catalog.json

The catalog is the file translators edit.  Each entry::

    {
      "resource": "TMEWAVPROPFORM",   # form (RCDATA resource) name
      "path": "TMEWAVPropForm/OkBtn", # object path inside the form
      "prop": "Caption",              # property name
      "source": "Accept",             # English text
      "text": "",                     # translation (fill this in)
      "kind": "caption"               # hint for translators
    }
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pe_res
import dfm

# Properties that are never shown to the user.
SKIP_PROPS = {
    "ClassName", "StyleName", "ThemeID", "Hint", "OnClick", "OnChange",
    "OnCreate", "OnDestroy", "OnShow", "OnHide", "OnPaint", "OnResize",
    "QuickFont.Name", "Font.Name", "Name", "HelpKeyword", "PopupMenu",
    "MaxText", "DefaultExt", "FileName",
}

# Strings that are identifiers / theme paths / class names rather than prose.
IDENT_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")
CLASS_RE = re.compile(r"^T[A-Z][A-Za-z0-9_]*$")
FONT_ID_RE = re.compile(r"^[A-Za-z]_[A-Za-z][A-Za-z0-9_]*$")


def classify(prop: str, text: str) -> str:
    if prop in ("Caption", "Text", "Title", "Hint"):
        return "caption"
    if prop in ("Items.Strings", "Lines.Strings", "Values.Strings"):
        return "list"
    if prop in ("Text", "Header", "Footer"):
        return "text"
    return "other"


def translatable(prop: str, text: str) -> bool:
    if prop in SKIP_PROPS:
        return False
    if len(text.strip()) < 2:
        return False
    if len(text) > 400:
        return False
    if text.strip().isdigit():
        return False
    if IDENT_RE.match(text):
        return False
    if CLASS_RE.match(text):
        return False
    if FONT_ID_RE.match(text):
        return False
    # theme ids / internal keys: lowercase words with dots, no spaces
    if " " not in text and text.islower() and "." in text:
        return False
    # hotkey specs like "Ctrl+Alt+L"
    if re.fullmatch(r"([A-Za-z0-9]+\+)+[A-Za-z0-9]+", text):
        return False
    return True


def object_path(node: dfm.Node, parents: list) -> str:
    return "/".join(parents + [node.name])


def collect(root: dfm.Node, resource: str, out: list) -> None:
    def visit(node: dfm.Node, parents: list):
        path = object_path(node, parents)
        for prop, val in node.props:
            if not val.is_string() or not isinstance(val.data, str):
                continue
            if let := translatable(prop, val.data):
                out.append({
                    "resource": resource,
                    "path": path,
                    "prop": prop,
                    "source": val.data,
                    "text": "",
                    "kind": classify(prop, val.data),
                })
        for ch in node.children:
            visit(ch, parents + [node.name])
    visit(root, [])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dll")
    ap.add_argument("--out", default="translations/dfm_catalog.json")
    args = ap.parse_args()

    data = Path(args.dll).read_bytes()
    pe = pe_res.PE(data)
    entries = pe.resource_entries(pe_res.RT_RCDATA)

    catalog = []
    forms = 0
    for name, (det, _) in sorted(entries.items()):
        rva, size = __import__("struct").unpack_from("<II", pe.data, det)
        blob = bytes(pe.data[pe.rva_to_off(rva):pe.rva_to_off(rva) + size])
        if not blob.startswith(b"TPF0"):
            continue
        try:
            root = dfm.parse(blob)
        except dfm.DFMError as ex:
            print(f"skip {name}: {ex}", file=sys.stderr)
            continue
        forms += 1
        collect(root, name, catalog)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")

    uniq = len({e["source"] for e in catalog})
    print(f"forms: {forms}")
    print(f"strings: {len(catalog)} ({uniq} unique)")
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
