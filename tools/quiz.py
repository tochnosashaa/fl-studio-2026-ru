"""Interactive self-check trainer for FL Studio terms (RU <-> EN).

Examples::

    python tools/quiz.py              # mix of EN->RU and RU->EN
    python tools/quiz.py --mode en-ru # only English -> Russian
    python tools/quiz.py --group Ритм
    python tools/quiz.py --list       # print the whole glossary

The quiz is deliberately terminal-based: it works even when FL Studio is
running in the foreground and does not need any dependencies.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLOSSARY = ROOT / "glossary" / "terms_ru_en.json"


def load() -> list[dict]:
    data = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    return data["terms"]


def normalise(s: str) -> str:
    return " ".join(s.lower().replace("ё", "е").split())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["mix", "en-ru", "ru-en"], default="mix")
    ap.add_argument("--group", help="filter by group name")
    ap.add_argument("--count", type=int, default=0, help="number of questions (0 = all)")
    ap.add_argument("--list", action="store_true", help="print glossary and exit")
    args = ap.parse_args()

    terms = load()
    if args.group:
        terms = [t for t in terms if t["group"].lower() == args.group.lower()]
    if not terms:
        print("no terms for this filter")
        return 1

    if args.list:
        group = None
        for t in terms:
            if t["group"] != group:
                group = t["group"]
                print(f"\n== {group} ==")
            print(f"  {t['en']:<38} {t['ru']:<40} {t['note']}")
        return 0

    random.shuffle(terms)
    if args.count:
        terms = terms[:args.count]

    score = 0
    for i, t in enumerate(terms, 1):
        direction = args.mode
        if direction == "mix":
            direction = random.choice(["en-ru", "ru-en"])
        if direction == "en-ru":
            question, answer, extra = t["en"], t["ru"], t["note"]
            print(f"\n[{i}/{len(terms)}] {t['group']}  |  EN: {question}")
        else:
            question, answer, extra = t["ru"], t["en"], t["note"]
            print(f"\n[{i}/{len(terms)}] {t['group']}  |  RU: {question}")
        try:
            reply = input("  ваш ответ (Enter = показать, q = выход): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if reply.lower() == "q":
            break
        ok = normalise(reply) == normalise(answer) if reply else False
        if ok:
            score += 1
            print("  верно!")
        else:
            print(f"  ответ: {answer}")
        print(f"  {extra}")

    print(f"\nРезультат: {score}/{len(terms)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
