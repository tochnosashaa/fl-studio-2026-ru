#!/usr/bin/env python3
"""Unattended free-tier translation runner via the local OpenCode HTTP API.

Uses POST /api/session/{id}/generate (transient, no history growth) on a
session whose model is a free one (e.g. google/gemma-4-26b-a4b-it).

The runner is resumable: every finished chunk is written to --out-dir and
recorded in the state file, so an interrupted night run continues where it
stopped. Rate-limit errors (HTTP 429 / "Rate limit exceeded") are retried with
backoff.

Example:
  python tools/api_translate_run.py --session-id ses_xxx \
      --chunk 60 --out-dir translations/batches/api \
      --log translations/batches/api_run.log
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent.parent

GLOSSARY_HINT = (
    "Pattern=Паттерн, Playlist=Плейлист, Channel Rack=Рэк каналов, "
    "Step Sequencer=Степ-секвенсор, Piano Roll=Пиано-ролл, Mixer=Микшер, "
    "Browser=Браузер, Generator=Генератор, Effect=Эффект, Wrapper=Обёртка, "
    "Preset=Пресет, Patcher=Патчер, Insert=Инсерт, Send=Посыл, Master=Мастер, "
    "Sidechain=Сайдчейн, Velocity=Сила нажатия, Quantize=Квантизация, "
    "Snap=Привязка, Swing=Свинг, Automation Clip=Клип автоматизации, "
    "Cutoff=Срез, Reverb=Реверберация, Envelope=Огибающая"
)

PROMPT_HEAD = (
    "You are a professional RU localizer for FL Studio. Translate each item's "
    "'msgid' from English to Russian.\n"
    "HARD RULES: keep the exact multiset of placeholders (%s %d %% %.0f %.1f %.2f "
    "%.3f %f); keep the exact number of '|' characters; keep the exact number of "
    "'&' characters with '&' placed before a letter; keep '\\n' count and leading/"
    "trailing spaces byte-for-byte. Do not translate plugin/brand names and "
    "abbreviations (MIDI EQ LFO BPM VST dB Hz OSC FX ASIO Image-Line FL Studio "
    "Sytrus Harmor Maximus Edison Newtone Newtime Patcher Slicex DirectWave). "
    "Translate every ordinary English word; only such names stay Latin. "
    f"Glossary: {GLOSSARY_HINT}. "
    "Short menu items stay short. Strings made only of numbers/symbols stay "
    "unchanged. If an item is already Russian or is a pure proper name, repeat it.\n"
    "OUTPUT: only a JSON array [{\"msgid\":\"...\",\"ru\":\"...\"}] in the same "
    "order, no prose, no code fences.\n"
    "ITEMS:\n"
)


def log(path: Path, msg: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def find_opencode() -> str:
    cand = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
    if cand.exists():
        return str(cand)
    return "opencode"


OPENCODE_EXE = find_opencode()


def call_generate(session_id: str, prompt: str, timeout: int = 240) -> tuple[str | None, str]:
    """Return (text, error). error is '' on success."""
    body = json.dumps({"prompt": prompt}, ensure_ascii=False)
    try:
        proc = subprocess.run(
            [OPENCODE_EXE, "api", "post", f"/api/session/{session_id}/generate",
             "--data", body],
            capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except FileNotFoundError as exc:
        return None, f"exe not found: {exc}"

    out = (proc.stdout or "") + (proc.stderr or "")
    if '"data"' not in out:
        return None, out.strip()[:400] or "empty response"
    try:
        payload = json.loads(out[out.index("{"):])
        return payload["data"]["text"], ""
    except Exception as exc:  # noqa: BLE001
        return None, f"parse:{exc}: {out[:300]}"


def parse_array(text: str) -> list[dict] | None:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t)
    i, j = t.find("["), t.rfind("]")
    if i < 0 or j < 0:
        return None
    try:
        data = json.loads(t[i:j + 1])
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, list):
        return None
    return [x for x in data if isinstance(x, dict) and "msgid" in x]


def is_rate_limit(err: str) -> bool:
    low = err.lower()
    return "rate limit" in low or "429" in low or "quota" in low


def load_queue(chunk: int, batches_dir: str = "translations/batches") -> list[tuple[str, list[dict]]]:
    """Return [(name, items)] chunks across all non-pilot batch files."""
    chunks = []
    files = sorted((BASE / batches_dir).glob("batch_*.json"))
    for f in files:
        items = json.loads(f.read_text(encoding="utf-8"))["items"]
        for k in range(0, len(items), chunk):
            part = items[k:k + chunk]
            chunks.append((f"{f.stem}_{k // chunk + 1:02d}", part))
    return chunks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session-id", required=True)
    ap.add_argument("--chunk", type=int, default=60)
    ap.add_argument("--batches-dir", default="translations/batches",
                    help="directory with batch_*.json queue files")
    ap.add_argument("--out-dir", default="translations/batches/api")
    ap.add_argument("--log", default="translations/batches/api_run.log")
    ap.add_argument("--sleep-ok", type=float, default=32.0,
                    help="pause between successful calls (rate limit pacing)")
    ap.add_argument("--max-retries", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="stop after N chunks")
    ap.add_argument("--shard", type=int, default=0, help="shard index (0-based)")
    ap.add_argument("--of", type=int, default=1, help="number of shards")
    args = ap.parse_args()

    out_dir = BASE / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = BASE / args.log

    queue = load_queue(args.chunk, args.batches_dir)
    if args.of > 1:
        queue = [c for i, c in enumerate(queue) if i % args.of == args.shard]
    log(log_path, f"queue: {len(queue)} chunks of <= {args.chunk} items (shard {args.shard}/{args.of})")

    done = 0
    for name, items in queue:
        target = out_dir / f"{name}.json"
        if target.exists():
            continue
        if args.limit and done >= args.limit:
            break

        compact = [{"msgid": it["msgid"], "de": it.get("de", "")[:120]} for it in items]
        prompt = PROMPT_HEAD + json.dumps(compact, ensure_ascii=False)
        log(log_path, f"START {name} ({len(items)} items, prompt {len(prompt)} chars)")

        result = None
        for attempt in range(1, args.max_retries + 1):
            text, err = call_generate(args.session_id, prompt)
            if err and is_rate_limit(err):
                wait = 45 + attempt * 15
                log(log_path, f"  rate limited (attempt {attempt}), sleep {wait}s")
                time.sleep(wait)
                continue
            if err:
                log(log_path, f"  error (attempt {attempt}): {err}")
                time.sleep(10)
                continue
            parsed = parse_array(text or "")
            if parsed is None:
                log(log_path, "  unparseable output, retrying")
                time.sleep(5)
                continue
            result = parsed
            break

        if result is None:
            log(log_path, f"FAILED {name}")
            continue

        target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        missing = len({it["msgid"] for it in items} - {r["msgid"] for r in result})
        log(log_path, f"DONE {name}: {len(result)} items, missing {missing}")
        done += 1
        time.sleep(args.sleep_ok)

    log(log_path, f"finished: {done} chunks processed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())