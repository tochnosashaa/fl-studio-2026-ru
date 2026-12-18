"""Build a Russian ``.moe`` language pack for FL Studio 2026.

Input is a translation dictionary ``{"English msgid": "Русский текст"}``.
Untranslated msgids fall back to English (or German if you pass
``--fallback german`` together with a German base pack).

The obfuscation key is recovered once from a reference pack:

    python tools/moe_pack.py \
        --base-moe "C:\\Program Files\\Image-Line\\FL Studio 2026\\System\\Languages\\de.moe" \
        --base-mo  research/de_plain.mo \
        --dict     translations/messages_ru.json \
        --save-key research/moe_key.bin \
        --out      build/ru.moe

Later builds can reuse the saved key instead of the plaintext MO:

    python tools/moe_pack.py --key research/moe_key.bin \
        --dict translations/messages_ru.json --out build/ru.moe
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import moe_codec


def load_dict(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("entries"), dict):
        data = data["entries"]
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-moe", help="reference .moe (any language)")
    ap.add_argument("--base-mo", help="decrypted .mo of that reference pack")
    ap.add_argument("--key", help="saved key file (header + keystream)")
    ap.add_argument("--save-key", help="write the derived key here")
    ap.add_argument("--dict", default="translations/messages_ru.json")
    ap.add_argument("--fallback", choices=["english", "german"], default="english")
    ap.add_argument("--out", default="build/ru.moe")
    args = ap.parse_args()

    if args.key:
        key = moe_codec.MoeKey.from_bytes(Path(args.key).read_bytes())
        reference_moe = None
    else:
        if not (args.base_moe and args.base_mo):
            print("need --key or both --base-moe and --base-mo", file=sys.stderr)
            return 2
        reference_moe = Path(args.base_moe).read_bytes()
        base_mo = Path(args.base_mo).read_bytes()
        key = moe_codec.derive_key(reference_moe, base_mo)
        print(f"key derived from {args.base_moe}")
        if args.save_key:
            Path(args.save_key).write_bytes(key.to_bytes())
            print(f"key saved to {args.save_key}")

    # The reference MO supplies the msgid list.  Without a plaintext MO we can
    # decrypt the reference pack on the fly.
    if args.base_mo:
        base_mo = Path(args.base_mo).read_bytes()
    elif reference_moe is not None:
        base_mo = moe_codec.decrypt(reference_moe, key)
    else:
        print("need --base-mo to know the msgid list", file=sys.stderr)
        return 2

    entries = moe_codec.parse_mo(base_mo)
    header = entries[0]
    mapping = load_dict(Path(args.dict))
    print(f"dictionary entries: {len(mapping)}   base entries: {len(entries):,}")

    out_entries = [header]
    translated = 0
    seen = {m for m, _ in entries[1:]}
    for msgid, msgstr in entries[1:]:
        key_text = msgid.decode("utf-8", "replace")
        ru = mapping.get(key_text)
        if ru is not None:
            out_entries.append((msgid, ru.encode("utf-8")))
            translated += 1
        elif args.fallback == "german":
            out_entries.append((msgid, msgstr))
        else:
            out_entries.append((msgid, msgid))
    # Extra msgids absent from the reference catalog (for UI labels that the
    # reference pack does not translate, e.g. uppercase browser tab names).
    for key_text, ru in mapping.items():
        if key_text.encode("utf-8") not in seen:
            out_entries.append((key_text.encode("utf-8"), ru.encode("utf-8")))
            translated += 1
    print(f"translated: {translated:,} of {len(out_entries) - 1:,}")

    mo = moe_codec.build_mo(out_entries)
    blob = moe_codec.encrypt(mo, key)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    print(f"written: {out} ({len(blob):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
