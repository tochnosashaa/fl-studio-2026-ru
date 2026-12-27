"""Install language packs into FL Studio (needs administrator rights).

The tool is deliberately conservative:

* makes a one-time backup ``<slot>.moe.orig`` next to the original;
* stores the Russian and English packs as ``<slot>.moe.ru`` and
  ``<slot>.moe.en``;
* activates one of them as ``<slot>.moe`` (``--start ru`` by default,
  ``--start en`` to get English first);
* optionally grants the current user write access to the ``Languages``
  folder, so ``tools/toggle.py`` works without elevation.

Examples::

    python tools/install_moe.py --moe build/ru.moe --en build/en.moe
    python tools/install_moe.py --moe ru.moe --en en.moe --start en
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
    ap.add_argument("--start", default="en", choices=("ru", "en"),
                    help="which language to activate first (default: en)")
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
            "--start", args.start,
        ]
        if args.no_acl:
            elevated.append("--no-acl")
        elevate(elevated)
        return 0

    if not Path(args.moe).exists():
        print(f"pack not found: {args.moe}", file=sys.stderr)
        return 2
    if not Path(args.en).exists():
        print(f"English pack not found: {args.en}", file=sys.stderr)
        return 2

    lang_dir = Path(args.fl_folder) / "System" / "Languages"
    target = lang_dir / f"{args.slot}.moe"
    backup = lang_dir / f"{args.slot}.moe.orig"
    ru_master = lang_dir / f"{args.slot}.moe.ru"
    en_master = lang_dir / f"{args.slot}.moe.en"

    if not target.exists():
        print(f"language slot not found: {target}", file=sys.stderr)
        return 2

    if not backup.exists():
        shutil.copy2(target, backup)
        print(f"backup: {backup}")
    else:
        print(f"backup already exists: {backup}")

    shutil.copy2(args.moe, ru_master)
    shutil.copy2(args.en, en_master)
    print(f"russian pack: {ru_master}")
    print(f"english pack: {en_master}")

    start_master = ru_master if args.start == "ru" else en_master
    tmp = lang_dir / f"{args.slot}.moe.tmp"
    shutil.copy2(start_master, tmp)
    tmp.replace(target)
    print(f"active pack: {target} ({args.start.upper()})")

    if not args.no_acl:
        user = getpass.getuser()
        r = subprocess.run(["icacls", str(lang_dir), "/grant", f"{user}:(OI)(CI)M"],
                           capture_output=True, text=True)
        print(f"acl for {user}: {'ok' if r.returncode == 0 else r.stderr.strip()}")

    print()
    print("Done. In FL Studio choose: Options -> General settings -> Language -> German")
    print("(the language packs live in the 'de' slot).")
    if args.start == "en":
        print("The interface will stay in ENGLISH; switch to Russian with the hotkey.")
    else:
        print("The interface will switch to RUSSIAN.")
    print("Start the hotkey listener: python tools/toggle.py  (Ctrl+Alt+Shift+L).")
    print("Autostart at login: python tools/setup_startup.py --start")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
