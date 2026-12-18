#!/usr/bin/env python3
"""Validate translated batches against hard rules.

Hard-fail (item rejected):
  - placeholder multiset mismatch (%s, %d, %%, %.0f, %.1f, %.2f, %.3f)
  - lost or gained '|' pipe markers
  - lost or gained '&' accelerator (unless source has none)
  - lost or gained newlines
  - lost or gained leading/trailing whitespace
  - empty translation or identical to English (ru == en)
  - unexpected Latin letters outside whitelist (plugin names, MIDI, EQ, etc.)

Soft-warning (flagged for review):
  - length growth > 2x for short strings (<=30 chars) — menu overflow risk
  - glossary term translated inconsistently
  - ru == de (possible copy-paste from German)

Usage:
  python tools/validate.py --batch translations/batches/batch_001.json --out-dir translations/batches
  python tools/validate.py --compare --batch-dir translations/batches --models deepseek,gemma,nemotron
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


# Whitelist of English tokens allowed in RU translation (case-insensitive)
WHITELIST = {
    "MIDI", "EQ", "LFO", "BPM", "WAV", "MP3", "FLAC", "OGG", "AIFF",
    "VST", "AU", "ASIO", "DMX", "OSC", "MPE", "CPU", "GPU", "GUI", "API",
    "SDK", "UI", "XML", "JSON", "HTML", "URL", "HTTP", "HTTPS", "FTP", "ZIP",
    "DB", "DBFS", "HZ", "KHZ", "MHZ", "GHZ", "MS", "S", "PX",
    "RGB", "RGBA", "HSV", "HSL",
    "WINDOWS", "MACOS", "LINUX", "UBUNTU", "DEBIAN", "FEDORA",
    "IMAGE-LINE", "FL STUDIO", "EDISON", "NEWTON", "NEWTONE", "MAXIMUS",
    "GROSS BEAT", "FRUITY", "SYTRUS", "HARMOR", "HARMLESS", "TOXIC BIOHAZARD",
    "SAWER", "MORPHINE", "POIZONE", "SAKURA", "DIRECTWAVE", "SLICEX",
    "PLAYLIST", "PIANO ROLL", "STEP SEQUENCER", "CHANNEL RACK", "MIXER",
    "BROWSER", "PATTERN", "PROJECT", "TEMPLATE", "PLUGIN", "GENERATOR",
    "EFFECT", "WRAPPER", "PRESET", "PATCHER",
    "LEFT", "RIGHT", "TOP", "BOTTOM", "CENTER", "CENTRE",
    "ON", "OFF", "YES", "NO", "OK", "CANCEL", "APPLY", "RESET", "DEFAULT",
    "AUTO", "MANUAL", "NONE", "ALL", "ANY",
    "MIN", "MAX", "LIMIT", "THRESHOLD", "RATIO", "GAIN", "PAN", "VOLUME",
    "MASTER", "SEND", "INSERT", "RETURN", "PRE", "POST",
    "MONO", "STEREO", "SURROUND",
    "LINEAR", "LOG", "LOGARITHMIC", "EXPONENTIAL",
    "ATTACK", "DECAY", "SUSTAIN", "RELEASE", "HOLD",
    "CUTOFF", "RESONANCE", "RESO", "Q", "FREQ", "FREQUENCY",
    "LOWPASS", "HIGHPASS", "BANDPASS", "NOTCH", "ALLPASS",
    "LPF", "HPF", "BPF", "BRF",
    "DRY", "WET", "MIX", "BLEND",
    "NOTE", "VELOCITY", "PITCH", "OCTAVE", "KEY", "SCALE", "CHORD", "ARPEGGIO",
    "PORTAMENTO", "GLIDE", "LEGATO", "VIBRATO", "TREMOLO",
    "ENVELOPE", "ADSR", "ADSR",
    "QUANTIZE", "SNAP", "SWING", "GROOVE", "HUMANIZE",
    "RECORD", "PLAY", "STOP", "PAUSE", "LOOP", "REPEAT",
    "UNDO", "REDO", "CUT", "COPY", "PASTE", "DELETE", "DUPLICATE",
    "SELECT", "DESELECT", "INVERT", "ALL", "NONE",
    "ZOOM", "FIT", "FULL", "NORMAL",
    "SAVE", "LOAD", "EXPORT", "IMPORT", "RENDER", "BOUNCE", "FREEZE",
    "OPEN", "CLOSE", "NEW", "EXIT", "QUIT",
    "FILE", "EDIT", "VIEW", "OPTIONS", "TOOLS", "HELP", "WINDOW",
    "ADD", "REMOVE", "RENAME", "MOVE", "COPY", "PASTE", "CLONE",
    "ENABLE", "DISABLE", "SHOW", "HIDE", "LOCK", "UNLOCK",
    "LINK", "UNLINK", "GROUP", "UNGROUP", "MERGE", "SPLIT",
    "ALIGN", "DISTRIBUTE", "ARRANGE", "ORDER",
    "COLOR", "COLOUR", "FONT", "SIZE", "STYLE", "BOLD", "ITALIC", "UNDERLINE",
    "LANGUAGE", "ENGLISH", "RUSSIAN", "GERMAN", "FRENCH", "SPANISH", "JAPANESE", "CHINESE",
    "THEME", "SKIN", "LAYOUT", "WORKSPACE", "PRESET", "TEMPLATE",
}

# Placeholder patterns (order matters: longer first)
PLACEHOLDER_PATTERNS = [
    r"%\.\df",   # %.0f, %.1f, etc.
    r"%s",
    r"%d",
    r"%%",
    r"%f",
]

PLACEHOLDER_RE = re.compile("|".join(PLACEHOLDER_PATTERNS))

# Single-token names that may legitimately stay identical to English
ALLOW_IDENTICAL_NAMES = {
    "aqua", "black", "white", "gray", "grey", "silver", "red", "maroon",
    "yellow", "olive", "lime", "green", "teal", "cyan", "blue", "navy",
    "purple", "magenta", "pink", "brown", "gold", "orange", "violet",
    "indigo", "ivory", "beige", "crimson", "coral", "salmon", "khaki",
    "glass", "metal", "wood", "plastic", "chrome", "neon", "dark", "light",
}


def extract_placeholders(s: str) -> Counter:
    """Return Counter of placeholder tokens in string."""
    return Counter(PLACEHOLDER_RE.findall(s))


def count_pipes(s: str) -> int:
    return s.count("|")


def count_amps(s: str) -> int:
    return s.count("&")


def count_newlines(s: str) -> int:
    return s.count("\n")


def leading_ws(s: str) -> str:
    return s[:len(s) - len(s.lstrip())]


def trailing_ws(s: str) -> str:
    return s[len(s.rstrip()):]


def has_unexpected_latin(ru: str, en: str) -> list[str]:
    """Find Latin words in RU that aren't in EN and aren't whitelisted.

    Tokens are pure Latin alphanumerics (hyphens, dots, slashes and quotes are
    treated as separators, so technical prefixes like "MIDI-файл" or
    "wave-файл" are not flagged as stray English words).
    """
    latin_words = re.findall(r"[A-Za-z][A-Za-z0-9]*", ru)
    en_latin = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", en)}
    bad = []
    for w in latin_words:
        if w.lower() in en_latin:
            continue
        if w.upper() in WHITELIST:
            continue
        # abbreviation + digits, e.g. OSC2, LFO1, EQ3, F2
        core = re.sub(r"\d+$", "", w).upper()
        if core and core in WHITELIST:
            continue
        if len(w) <= 2:  # single/double letter variables
            continue
        # hex colours like FF0000 in tooltip samples
        if re.fullmatch(r"[0-9A-F]{6}", w) and any(ch.isdigit() for ch in w):
            continue
        bad.append(w)
    return bad


# Glossary loading
GLOSSARY_MAP = {}  # en_term -> ru_term


def load_glossary(path: Path):
    global GLOSSARY_MAP
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in data.get("terms", []):
        en = item.get("en", "").strip()
        ru = item.get("ru", "").strip()
        if en and ru:
            GLOSSARY_MAP[en.lower()] = ru


def _term_in_text(term: str, text: str) -> bool:
    """Whole-word (or phrase) match, ignoring case."""
    if not term:
        return False
    pattern = r"(?<![A-Za-zА-Яа-яЁё])" + re.escape(term) + r"(?![A-Za-zА-Яа-яЁё])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _ru_term_present(ru_term: str, ru: str) -> bool:
    """Allow Russian inflection: match the first 5+ chars of each RU word."""
    ru_low = ru.lower()
    variants = [v.strip().lower() for v in re.split(r"[/()]", ru_term) if v.strip()]
    for v in variants:
        if _term_in_text(v, ru):
            return True
        # stem match for inflected forms (Паттерн -> Паттерны, клиппинга ...)
        words = [w for w in re.findall(r"[А-Яа-яЁёA-Za-z]+", v) if len(w) >= 4]
        if words and all(any(tok.startswith(w[:5]) for tok in re.findall(r"[А-Яа-яЁёA-Za-z]+", ru_low)) for w in words):
            return True
    return False


def check_glossary_consistency(ru: str, en: str) -> list[str]:
    """Return glossary terms present in EN but seemingly not used in RU."""
    warnings = []
    for en_term, ru_term in GLOSSARY_MAP.items():
        if _term_in_text(en_term, en) and not _ru_term_present(ru_term, ru):
            warnings.append(f"glossary:{en_term}->{ru_term}")
    return warnings


def validate_item(en: str, de: str, ru: str) -> tuple[list[str], list[str]]:
    """Return (hard_fails, soft_warnings)."""
    hard = []
    soft = []

    # 1. Placeholder multiset match
    en_ph = extract_placeholders(en)
    ru_ph = extract_placeholders(ru)
    if en_ph != ru_ph:
        hard.append(f"placeholders: en={dict(en_ph)} ru={dict(ru_ph)}")

    # 2. Pipe count match
    en_pipes = count_pipes(en)
    ru_pipes = count_pipes(ru)
    if en_pipes != ru_pipes:
        hard.append(f"pipes: en={en_pipes} ru={ru_pipes}")

    # 3. Ampersand count match (if source has any)
    en_amps = count_amps(en)
    ru_amps = count_amps(ru)
    if en_amps > 0 and en_amps != ru_amps:
        hard.append(f"amps: en={en_amps} ru={ru_amps}")

    # 4. Newline count match
    en_nl = count_newlines(en)
    ru_nl = count_newlines(ru)
    if en_nl != ru_nl:
        hard.append(f"newlines: en={en_nl} ru={ru_nl}")

    # 5. Leading/trailing whitespace preserved exactly
    if leading_ws(en) != leading_ws(ru):
        hard.append(f"lead_ws: en={leading_ws(en)!r} ru={leading_ws(ru)!r}")
    if trailing_ws(en) != trailing_ws(ru):
        hard.append(f"trail_ws: en={trailing_ws(en)!r} ru={trailing_ws(ru)!r}")

    # 6. Not empty, not identical to English
    if not ru or not ru.strip():
        hard.append("empty")
    elif ru == en:
        core = re.sub(r"^[\|&\s]+|[\.\s]+$", "", en)
        if core.lower() in ALLOW_IDENTICAL_NAMES:
            soft.append(f"identical_proper_name: {core}")
        else:
            hard.append("identical_to_en")

    # 7. Unexpected Latin
    bad_latin = has_unexpected_latin(ru, en)
    if bad_latin:
        hard.append(f"unexpected_latin: {bad_latin[:5]}")

    # Soft warnings
    # Length growth for short strings
    if len(en) <= 30 and len(ru) > len(en) * 2:
        soft.append(f"length_growth_2x: en={len(en)} ru={len(ru)}")

    # Glossary consistency
    gloss_warn = check_glossary_consistency(ru, en)
    soft.extend(gloss_warn)

    # ru == de (possible copy-paste)
    if ru == de and ru != en:
        soft.append("ru_equals_de")

    return hard, soft


def validate_batch(batch_path: Path, glossary_path: Path, out_dir: Path) -> dict:
    load_glossary(glossary_path)
    data = json.loads(batch_path.read_text(encoding="utf-8"))
    items = data.get("items", [])

    results = []
    stats = Counter()
    for it in items:
        en = it["msgid"]
        de = it.get("de", "")
        ru = it.get("ru", "")  # filled by model
        hard, soft = validate_item(en, de, ru)
        ok = len(hard) == 0
        stats["total"] += 1
        if ok:
            stats["passed"] += 1
        else:
            stats["hard_fail"] += 1
        if soft:
            stats["soft_warn"] += 1
        results.append({
            "msgid": en,
            "de": de,
            "ru": ru,
            "hard_fails": hard,
            "soft_warnings": soft,
            "ok": ok,
        })

    # Write validated batch
    out_name = batch_path.stem + "_validated.json"
    out_path = out_dir / out_name
    out_path.write_text(json.dumps({
        "meta": {"source": str(batch_path), "stats": dict(stats)},
        "items": results
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Validated: {stats['passed']}/{stats['total']} passed, "
          f"{stats['hard_fail']} hard-fail, {stats['soft_warn']} soft-warn")
    print(f"Written: {out_path}")

    return {"stats": stats, "results": results, "out_path": out_path}


def compare_models(batch_dir: Path, model_names: list[str]) -> dict:
    """Compare validated results across models for the same source batch."""
    # Expect files like batch_001_deepseek_validated.json
    by_model = {}
    for model in model_names:
        files = list(batch_dir.glob(f"*{model}*_validated.json"))
        if not files:
            files = list(batch_dir.glob(f"pilot*_{model}_validated.json"))
        if files:
            by_model[model] = json.loads(files[0].read_text(encoding="utf-8"))
            print(f"Loaded {model}: {len(files[0].name)} items")

    if len(by_model) < 2:
        print("Need at least 2 models to compare")
        return {}

    # Align by msgid
    all_msgids = set()
    for m in by_model.values():
        all_msgids.update(it["msgid"] for it in m["items"])

    comparison = []
    for msgid in sorted(all_msgids):
        row = {"msgid": msgid}
        for model, data in by_model.items():
            item = next((it for it in data["items"] if it["msgid"] == msgid), None)
            if item:
                row[model] = {
                    "ru": item["ru"],
                    "hard": item["hard_fails"],
                    "soft": item["soft_warnings"],
                    "ok": item["ok"],
                }
            else:
                row[model] = None
        comparison.append(row)

    # Summary
    summary = {}
    for model in model_names:
        hard = sum(1 for r in comparison if r.get(model) and not r[model]["ok"])
        soft = sum(1 for r in comparison if r.get(model) and r[model]["soft"])
        ok = sum(1 for r in comparison if r.get(model) and r[model]["ok"])
        summary[model] = {"ok": ok, "hard_fail": hard, "soft_warn": soft}

    out = {"summary": summary, "details": comparison}
    out_path = batch_dir / "pilot_comparison.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Comparison written: {out_path}")
    for model, s in summary.items():
        print(f"  {model}: ok={s['ok']} hard={s['hard_fail']} soft={s['soft_warn']}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate translation batches")
    ap.add_argument("--batch", help="Single batch file to validate")
    ap.add_argument("--batch-dir", default="translations/batches",
                    help="Directory with batches (for --compare)")
    ap.add_argument("--glossary", default="glossary/terms_ru_en.json",
                    help="Glossary for consistency check")
    ap.add_argument("--out-dir", default="translations/batches",
                    help="Output directory for validated files")
    ap.add_argument("--compare", action="store_true",
                    help="Compare models (expects *_validated.json files)")
    ap.add_argument("--models", default="deepseek,gemma,nemotron",
                    help="Comma-separated model names for --compare")
    args = ap.parse_args()

    base = Path(__file__).parent.parent
    glossary = base / args.glossary
    out_dir = base / args.out_dir

    if args.compare:
        batch_dir = base / args.batch_dir
        models = [m.strip() for m in args.models.split(",")]
        compare_models(batch_dir, models)
        return 0

    if not args.batch:
        print("Need --batch or --compare", file=sys.stderr)
        return 2

    batch_path = base / args.batch
    validate_batch(batch_path, glossary, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())