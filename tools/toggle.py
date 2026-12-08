"""Global-hotkey switcher: FL Studio UI in Russian <-> English.

The idea: keep two engine DLLs side by side in the FL Studio folder::

    FLEngine_x64.dll       # active one
    FLEngine_x64.en.dll    # pristine English backup

Press the hotkey (default ``Ctrl+Alt+Shift+L``) and the tool swaps the two
files, so you can jump back to English for a tutorial and return to the
Russian UI for practice.  Because FL Studio loads every string at start-up,
a restart is required - the tool offers to do it for you.

Run it once with administrator rights (or let it self-elevate) because
FL Studio lives in ``C:\\Program Files``.

Examples::

    python tools/toggle.py                       # start the hotkey listener
    python tools/toggle.py --hotkey ctrl+alt+r
    python tools/toggle.py --switch-once          # swap now and exit
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_FOLDER = Path(r"C:\Program Files\Image-Line\FL Studio 2026")
ACTIVE = "FLEngine_x64.dll"
BACKUP = "FLEngine_x64.en.dll"

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 1, 2, 4, 8
MOD_NAMES = {"alt": MOD_ALT, "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
             "shift": MOD_SHIFT, "win": MOD_WIN}


def parse_hotkey(text: str) -> tuple[int, int]:
    mods = 0
    key = None
    for part in text.lower().replace("+", " ").split():
        if part in MOD_NAMES:
            mods |= MOD_NAMES[part]
        elif len(part) == 1:
            key = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit():
            key = 0x6F + int(part[1:])          # VK_F1 = 0x70
    if key is None:
        raise SystemExit(f"cannot parse hotkey: {text}")
    return mods, key


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevate() -> None:
    params = " ".join(f'"{a}"' for a in sys.argv)
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def swap(folder: Path) -> str:
    active = folder / ACTIVE
    backup = folder / BACKUP
    if not active.exists():
        raise SystemExit(f"not found: {active}")
    if not backup.exists():
        # first run: assume the current file is English and remember it
        shutil.copy2(active, backup)
        print(f"created English backup: {backup}")
        return "backup"
    tmp = folder / (ACTIVE + ".tmp")
    os.replace(active, tmp)
    os.replace(backup, active)
    os.replace(tmp, backup)
    return "swapped"


def fl_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq FL64.exe"],
                         capture_output=True, text=True).stdout
    return "FL64.exe" in out


def restart_fl(folder: Path) -> None:
    subprocess.run(["taskkill", "/IM", "FL64.exe", "/F"], capture_output=True)
    exe = folder / "FL64.exe"
    if exe.exists():
        subprocess.Popen([str(exe)], cwd=str(folder))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default=str(DEFAULT_FOLDER))
    ap.add_argument("--hotkey", default="ctrl+alt+shift+l")
    ap.add_argument("--switch-once", action="store_true")
    ap.add_argument("--no-elevate", action="store_true")
    args = ap.parse_args()

    folder = Path(args.folder)
    if not is_admin() and not args.no_elevate:
        print("Requesting administrator rights (needed to write into Program Files)...")
        elevate()
        return 0

    if args.switch_once:
        result = swap(folder)
        print(f"switch: {result}")
        if fl_running():
            ans = ctypes.windll.user32.MessageBoxW(
                None, "Перезапустить FL Studio, чтобы применить язык?",
                "FL Studio RU", 4 | 0x40)  # MB_YESNO | MB_ICONQUESTION
            if ans == 6:
                restart_fl(folder)
        return 0

    if not (folder / BACKUP).exists():
        swap(folder)
        print("English backup created. Run the tool again to start switching.")

    mods, key = parse_hotkey(args.hotkey)
    HOTKEY_ID = 0xB001
    if not ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, mods, key):
        raise SystemExit("hotkey is already taken; choose another with --hotkey")

    print(f"FL Studio RU switch is active. Hotkey: {args.hotkey.upper()}")
    print("Close this window to stop.")
    msg = wt.MSG()
    try:
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                result = swap(folder)
                print(f"[{result}] files swapped")
                ans = ctypes.windll.user32.MessageBoxW(
                    None,
                    "Язык переключён. Перезапустить FL Studio сейчас?\n"
                    "(несохранённые изменения будут потеряны)",
                    "FL Studio RU", 4 | 0x40)
                if ans == 6:
                    restart_fl(folder)
    except KeyboardInterrupt:
        pass
    finally:
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
