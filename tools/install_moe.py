"""Install a built ``.moe`` pack into FL Studio (needs administrator rights).

The tool is deliberately conservative:

* makes a one-time backup ``<slot>.moe.orig`` next to the original;
* puts the Russian pack into an existing language slot (default ``de``);
* stores an English (untranslated) pack next to it as ``<slot>.moe.en``
  so ``tools/toggle.py`` can flip between RU and EN without a rebuild;
* optionally grants the current user write access to the ``Languages``
  folder, so later toggles do not require elevation.

Examples::

    python tools/install_moe.py --moe build/ru.moe --en build/en.moe
    python tools/install_moe.py --moe build/ru.moe --slot fr --no-acl
"""

from __future__ import annotations

import argparse
import ctypes
import getpass
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_FOLDER = Path(r"C:\Program Files\Image-Line\FL Studio 2026")
SLOTS = ("de", "es", "fr", "ja", "ko", "vi", "zh")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv
    params = " ".join(f'"{a}"' for a in argv)
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fl-folder", default=str(DEFAULT_FOLDER))
    ap.add_argument("--moe", default="build/ru.moe")
    ap.add_argument("--en", default="build/en.moe")
    ap.add_argument("--slot", default="de", choices=SLOTS)
    ap.add_argument("--no-acl", action="store_true", help="do not touch folder permissions")
    args = ap.parse_args()

    # Resolve before elevation: the elevated process may start in another cwd.
    args.fl_folder = str(Path(args.fl_folder).resolve())
    args.moe = str(Path(args.moe).resolve())
    args.en = str(Path(args.en).resolve())

    if not is_admin():
        print("Requesting administrator rights...")
        elevated = [
            str(Path(sys.argv[0]).resolve()),
            "--fl-folder", args.fl_folder,
            "--moe", args.moe,
            "--en", args.en,
            "--slot", args.slot,
        ]
        if args.no_acl:
            elevated.append("--no-acl")
        elevate(elevated)
        return 0

    if not Path(args.moe).exists():
        print(f"pack not found: {args.moe}", file=sys.stderr)
        return 2

    lang_dir = Path(args.fl_folder) / "System" / "Languages"
    target = lang_dir / f"{args.slot}.moe"
    backup = lang_dir / f"{args.slot}.moe.orig"
    english = lang_dir / f"{args.slot}.moe.en"

    if not target.exists():
        print(f"language slot not found: {target}", file=sys.stderr)
        return 2

    if not backup.exists():
        shutil.copy2(target, backup)
        print(f"backup: {backup}")

    shutil.copy2(args.moe, target)
    print(f"installed: {args.moe} -> {target}")
    if Path(args.en).exists():
        shutil.copy2(args.en, english)
        print(f"english pack: {english}")

    if not args.no_acl:
        user = getpass.getuser()
        r = subprocess.run(["icacls", str(lang_dir), "/grant", f"{user}:(OI)(CI)M"],
                           capture_output=True, text=True)
        print(f"acl for {user}: {'ok' if r.returncode == 0 else r.stderr.strip()}")

    print()
    print("Done. Start FL Studio: Options -> General settings -> Language -> German")
    print("(the Russian pack lives in that slot).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
