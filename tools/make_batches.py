#!/usr/bin/env python3
"""Create stratified translation batches from the FL Studio msgid catalog.

Usage:
  # Pilot: 300 stratified samples with seed
  python tools/make_batches.py --sample 300 --seed 42 --out-dir translations/batches

  # Full run: ~150-200 per batch, all remaining
  python tools/make_batches.py --batch-size 180 --out-dir translations/batches

Outputs:
  translations/batches/batch_NNN.json  - {"items": [{"msgid": "...", "de": "...", "flags": {...}}, ...], "meta": {...}}
  translations/batches/skipped.json    - items not needing translation (pure numbers, symbols, URLs)
  translations/batches/coverage.json   - summary stats
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moe_codec


# --- classification ---------------------------------------------------------

class Flags:
    """Risk flags for a single msgid."""
    __slots__ = ("amp", "pct", "pipe", "nl", "long", "gloss", "lead_ws", "trail_ws", "skip_reason")

    def __init__(self):
        self.amp = False      # contains &
        self.pct = False      # contains %s, %d, %%, %.0f etc.
        self.pipe = False     # contains |
        self.nl = False       # contains \n
        self.long = False     # len > 100
        self.gloss = False    # contains glossary term
        self.lead_ws = False  # leading whitespace
        self.trail_ws = False # trailing whitespace
        self.skip_reason = None  # if set, item is skipped entirely

    def any_risk(self) -> bool:
        return any([self.amp, self.pct, self.pipe, self.nl, self.long])

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in ("amp", "pct", "pipe", "nl", "long", "gloss", "lead_ws", "trail_ws")}
        if self.skip_reason:
            d["skip_reason"] = self.skip_reason
        return d


# Terms that should NOT be translated (whitelist)
WHITELIST_KEEP_EN = {
    "MIDI", "EQ", "LFO", "BPM", "WAV", "MP3", "FLAC", "OGG", "AIFF",
    "VST", "AU", "ASIO", "DMX", "OSC", "MPE", "CPU", "GPU", "GUI", "API",
    "SDK", "UI", "XML", "JSON", "HTML", "URL", "HTTP", "HTTPS", "FTP",
    "dB", "Hz", "kHz", "ms", "s", "px", "RGB", "RGBA", "HSV", "HSL",
    "Windows", "macOS", "Linux", "Ubuntu", "Debian", "Fedora",
    "Image-Line", "FL Studio", "Edison", "Newton", "Newtone", "Maximus",
    "Gross Beat", "Fruity", "Sytrus", "Harmor", "Harmless", "Toxic Biohazard",
    "Sawer", "Morphine", "Poizone", "Sakura", "DirectWave", "Slicex",
    "Playlist", "Piano roll", "Step Sequencer", "Channel Rack", "Mixer",
    "Browser", "Pattern", "Project", "Template", "Plugin", "Generator",
    "Effect", "Wrapper", "Preset", "Patcher",
}

GLOSSARY_TERMS = set()  # populated from glossary


def load_glossary(path: Path):
    global GLOSSARY_TERMS
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in data.get("terms", []):
        en = item.get("en", "").strip()
        if en:
            GLOSSARY_TERMS.add(en)


def classify(msgid: str, de: str) -> Flags:
    f = Flags()
    s = msgid

    # Skip criteria: pure numbers, symbols, very short non-words, URLs
    stripped = s.strip()
    if not stripped:
        f.skip_reason = "empty"
        return f
    if all(c in "0123456789.,-+/*%()[]{}<>|\\~`!@#$^&*_= " for c in stripped):
        f.skip_reason = "symbols_only"
        return f
    if len(stripped) <= 2 and not any(c.isalpha() for c in stripped):
        f.skip_reason = "too_short_no_alpha"
        return f
    if stripped.startswith(("http://", "https://", "ftp://", "mailto:")):
        f.skip_reason = "url"
        return f
    if stripped in WHITELIST_KEEP_EN:
        f.skip_reason = "whitelist"
        return f
    # Measurement-only labels: numbers, signs, units and placeholders, no words
    measure = stripped
    for token in ("%s", "%d", "%%", "%.0f", "%.1f", "%.2f", "%.3f", "%f"):
        measure = measure.replace(token, " ")
    measure = re.sub(r"\b(dB|dBFS|Hz|kHz|MHz|ms|px|%)\b", " ", measure, flags=re.IGNORECASE)
    if not re.search(r"[A-Za-zА-Яа-яЁё]{2,}", measure):
        f.skip_reason = "measurement_only"
        return f
    # Technical/internal formatting codes (not user-visible UI text)
    # Patterns like |^d..., |^b^a..., |^a^b... with ^ formatting codes
    # These are internal parameter names, not user-facing text
    if re.match(r"^\|(\^[a-z]+)+[A-Za-z0-9]", stripped):
        f.skip_reason = "technical_fmt"
        return f
    # Strings that are purely formatting codes with no translatable content
    if re.fullmatch(r"[\|^a-zA-Z0-9\s]+", stripped) and not any(c.isalpha() for c in stripped if c.isascii()):
        # Only formatting chars, digits, spaces - no real words
        if not re.search(r"[A-Za-z]{3,}", stripped):  # no word of 3+ letters
            f.skip_reason = "technical_fmt"
            return f
    # All-caps short abbreviation labels, e.g. "INV FB" - not translatable.
    # Longer phrases like "KEEP PITCH" must still be translated, so cap total letters.
    words = re.findall(r"[A-Za-z]+", stripped)
    if words and all(w.isupper() and len(w) <= 5 for w in words):
        if sum(len(w) for w in words) <= 7:
            f.skip_reason = "uppercase_label"
            return f

    # Risk flags
    f.amp = "&" in s
    f.pct = any(p in s for p in ("%s", "%d", "%%", "%.0f", "%.1f", "%.2f", "%.3f", "%f"))
    f.pipe = "|" in s
    f.nl = "\n" in s
    f.long = len(s) > 100
    f.lead_ws = s != s.lstrip()
    f.trail_ws = s != s.rstrip()

    # Glossary match (word boundary-ish)
    for term in GLOSSARY_TERMS:
        if f" {term} " in f" {s} " or s.startswith(term + " ") or s.endswith(" " + term):
            f.gloss = True
            break

    return f


# --- stratification ---------------------------------------------------------

STRATA_ORDER = ["amp", "pct", "pipe", "gloss", "long", "plain"]


def assign_stratum(flags: Flags) -> str:
    """Return primary stratum for stratified sampling."""
    if flags.amp:
        return "amp"
    if flags.pct:
        return "pct"
    if flags.pipe:
        return "pipe"
    if flags.gloss:
        return "gloss"
    if flags.long:
        return "long"
    return "plain"


def stratified_sample(items: list[dict], n: int, seed: int) -> list[dict]:
    """Pick n items with proportional representation from each stratum."""
    random.seed(seed)
    by_stratum = {k: [] for k in STRATA_ORDER}
    for it in items:
        by_stratum[it["stratum"]].append(it)

    # Proportional allocation with minimum 1 per non-empty stratum
    total = sum(len(v) for v in by_stratum.values())
    allocated = {}
    remaining = n
    for stratum in STRATA_ORDER:
        pool = len(by_stratum[stratum])
        if pool == 0:
            allocated[stratum] = 0
            continue
        share = round(n * pool / total)
        share = min(share, pool)
        share = max(share, 1) if remaining > 0 else 0
        share = min(share, remaining)
        allocated[stratum] = share
        remaining -= share

    # Distribute leftovers
    for stratum in STRATA_ORDER:
        if remaining <= 0:
            break
        pool = len(by_stratum[stratum]) - allocated[stratum]
        add = min(pool, remaining)
        allocated[stratum] += add
        remaining -= add

    # Sample
    out = []
    for stratum in STRATA_ORDER:
        k = allocated[stratum]
        if k > 0:
            out.extend(random.sample(by_stratum[stratum], k))
    return out


# --- main -------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Create translation batches")
    ap.add_argument("--base-mo", default="research/de_plain.mo",
                    help="Path to decrypted reference MO")
    ap.add_argument("--dict", default="translations/messages_ru.json",
                    help="Current RU dictionary (to exclude already done)")
    ap.add_argument("--glossary", default="glossary/terms_ru_en.json",
                    help="Glossary for term flagging")
    ap.add_argument("--out-dir", default="translations/batches",
                    help="Output directory for batches")
    ap.add_argument("--batch-size", type=int, default=180,
                    help="Items per batch (full run)")
    ap.add_argument("--sample", type=int, default=0,
                    help="Pilot mode: total stratified sample size (e.g., 300)")
    ap.add_argument("--seed", type=int, default=42, help="Random seed for pilot")
    ap.add_argument("--resume", action="store_true",
                    help="Skip items already present in existing batch files")
    args = ap.parse_args()

    base_dir = Path(__file__).parent.parent
    base_mo = base_dir / args.base_mo
    dict_path = base_dir / args.dict
    glossary_path = base_dir / args.glossary
    out_dir = base_dir / args.out_dir

    # Load data
    print(f"Loading {base_mo}...")
    entries = moe_codec.parse_mo(base_mo.read_bytes())[1:]  # skip header
    msgids = [m.decode("utf-8", "replace") for m, s in entries]
    de_strs = [s.decode("utf-8", "replace") for m, s in entries]

    # Load existing RU dict
    existing = set()
    if dict_path.exists():
        data = json.loads(dict_path.read_text(encoding="utf-8"))
        existing = set(data.get("entries", {}).keys())
    print(f"Existing translations: {len(existing)}")

    # Load glossary
    load_glossary(glossary_path)
    print(f"Glossary terms: {len(GLOSSARY_TERMS)}")

    # Classify all items
    items = []
    skipped = []
    for msgid, de in zip(msgids, de_strs):
        if msgid in existing:
            continue
        flags = classify(msgid, de)
        if flags.skip_reason:
            skipped.append({"msgid": msgid, "de": de, "reason": flags.skip_reason})
            continue
        stratum = assign_stratum(flags)
        items.append({
            "msgid": msgid,
            "de": de,
            "stratum": stratum,
            "flags": flags.to_dict(),
        })

    print(f"Translatable items: {len(items)}")
    print(f"Skipped (no translation needed): {len(skipped)}")
    c = Counter(it["stratum"] for it in items)
    for s in STRATA_ORDER:
        print(f"  {s}: {c.get(s, 0)}")

    # Handle resume: read already-batched msgids
    if args.resume:
        done = set()
        for f in out_dir.glob("batch_*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                for it in data.get("items", []):
                    done.add(it["msgid"])
            except Exception:
                pass
        items = [it for it in items if it["msgid"] not in done]
        print(f"After resume filter: {len(items)} remaining")

    out_dir.mkdir(parents=True, exist_ok=True)

    if args.sample > 0:
        # Pilot mode: single stratified sample file
        sample = stratified_sample(items, args.sample, args.seed)
        batch_file = out_dir / "pilot_sample.json"
        batch_file.write_text(json.dumps({
            "meta": {"type": "pilot", "sample_size": args.sample, "seed": args.seed,
                     "strata_counts": Counter(it["stratum"] for it in sample)},
            "items": sample
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Pilot sample written: {batch_file} ({len(sample)} items)")
    else:
        # Full run: sequential batches
        batch_num = 1
        for i in range(0, len(items), args.batch_size):
            batch = items[i:i + args.batch_size]
            batch_file = out_dir / f"batch_{batch_num:03d}.json"
            batch_file.write_text(json.dumps({
                "meta": {"type": "full", "batch": batch_num, "size": len(batch)},
                "items": batch
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Batch {batch_num:03d}: {len(batch)} items -> {batch_file}")
            batch_num += 1

    # Write skipped and coverage
    (out_dir / "skipped.json").write_text(json.dumps({
        "count": len(skipped),
        "by_reason": Counter(s["reason"] for s in skipped),
        "items": skipped
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    (out_dir / "coverage.json").write_text(json.dumps({
        "total_catalog": len(msgids),
        "already_translated": len(existing),
        "translatable_now": len(items),
        "skipped": len(skipped),
        "strata_distribution": dict(c),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())