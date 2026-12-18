"""Global-hotkey switcher: FL Studio UI in Russian <-> English.

Works by swapping two language packs that ``tools/install_moe.py`` placed
next to each other::

    ...\\System\\Languages\\de.moe       # active pack
    ...\\System\\Languages\\de.moe.en    # English (untranslated) pack

Press the hotkey (default ``Ctrl+Alt+Shift+L``) and the two files are
swapped.  FL Studio reads every string at start-up, so a restart is
needed - the tool offers to do it for you.

This is the "проверка себя" mode: jump to English, try to recall the
Russian term, press the hotkey again to check yourself.

Run it once with administrator rights, or let ``install_moe.py`` grant
your account write access so the toggle works unelevated.

Examples::

    python tools/toggle.py
    python tools/toggle.py --hotkey ctrl+alt+r
    python tools/toggle.py --switch-once
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_FOLDER = Path(r"C:\Program Files\Image-Line\FL Studio 2026")
SLOT = "de.moe"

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
            key = 0x6F + int(part[1:])
    if key is None:
        raise SystemExit(f"cannot parse hotkey: {text}")
    return mods, key


def swap(lang_dir: Path) -> str:
    active = lang_dir / SLOT
    english = lang_dir / f"{SLOT}.en"
    if not active.exists() or not english.exists():
        raise SystemExit(
            f"packs not found in {lang_dir}\nrun tools/install_moe.py first")
    tmp = lang_dir / (SLOT + ".tmp")
    os.replace(active, tmp)
    os.replace(english, active)
    os.replace(tmp, english)
    # detect the new state by size, so we can report what is active
    return "EN" if active.stat().st_size < english.stat().st_size else "RU"


def fl_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq FL64.exe"],
                         capture_output=True).stdout.decode("mbcs", "replace")
    return "FL64.exe" in out


def restart_fl(folder: Path) -> None:
    subprocess.run(["taskkill", "/IM", "FL64.exe", "/F"], capture_output=True)
    exe = folder / "FL64.exe"
    if exe.exists():
        subprocess.Popen([str(exe)], cwd=str(folder))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fl-folder", default=str(DEFAULT_FOLDER))
    ap.add_argument("--hotkey", default="ctrl+alt+shift+l")
    ap.add_argument("--switch-once", action="store_true")
    args = ap.parse_args()

    lang_dir = Path(args.fl_folder) / "System" / "Languages"

    if args.switch_once:
        print("state:", swap(lang_dir))
        if fl_running():
            ans = ctypes.windll.user32.MessageBoxW(
                None, "Перезапустить FL Studio, чтобы применить язык?",
                "FL Studio RU", 4 | 0x40)
            if ans == 6:
                restart_fl(Path(args.fl_folder))
        return 0

    mods, key = parse_hotkey(args.hotkey)
    HOTKEY_ID = 0xB001
    if not ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, mods, key):
        raise SystemExit("hotkey is already taken; choose another with --hotkey")

    print(f"FL Studio RU/EN switch is active. Hotkey: {args.hotkey.upper()}")
    print("Close this window to stop.")
    msg = wt.MSG()
    try:
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                state = swap(lang_dir)
                print(f"switched to {state}")
                ans = ctypes.windll.user32.MessageBoxW(
                    None,
                    f"Язык переключён на {state}. Перезапустить FL Studio?\\n"
                    "(несохранённые изменения будут потеряны)",
                    "FL Studio RU", 4 | 0x40)
                if ans == 6:
                    restart_fl(Path(args.fl_folder))
    except KeyboardInterrupt:
        pass
    finally:
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
