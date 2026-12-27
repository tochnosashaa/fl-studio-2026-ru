"""Global-hotkey switcher: FL Studio UI in Russian <-> English.

Two layouts are supported.

New layout (``install_moe.py`` current)::

    ...\\System\\Languages\\de.moe      # active pack
    ...\\System\\Languages\\de.moe.ru   # Russian master
    ...\\System\\Languages\\de.moe.en   # English master (untranslated)

The hotkey updates ``de.moe`` from the matching master without touching the
masters.  Legacy layout (release v0.1.0) with only ``de.moe`` and ``de.moe.en``
is still switched by swapping the two files.

FL Studio reads every string at start-up, so a restart is required after a
switch - the tool asks before restarting (unsaved changes would be lost).

Examples::

    python tools/toggle.py
    python tools/toggle.py --hotkey ctrl+alt+r
    python tools/toggle.py --switch-once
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
import time
from pathlib import Path

DEFAULT_FOLDER = Path(r"C:\Program Files\Image-Line\FL Studio 2026")
SLOT = "de.moe"

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 1, 2, 4, 8
MOD_NAMES = {"alt": MOD_ALT, "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
             "shift": MOD_SHIFT, "win": MOD_WIN}

MB_YESNO = 0x4
MB_ICONQUESTION = 0x20
MB_ICONERROR = 0x10
MB_SETFOREGROUND = 0x10000
MB_TOPMOST = 0x40000
IDYES = 6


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


def log(message: str) -> None:
    try:
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FLStudio2026RU"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with (folder / "toggle.log").open("a", encoding="utf-8") as f:
            f.write(f"{stamp} {message}\n")
    except Exception:
        pass


def message(text: str, title: str = "FL Studio RU/EN",
            flags: int = MB_YESNO | MB_ICONQUESTION) -> int:
    return ctypes.windll.user32.MessageBoxW(
        None, text, title, flags | MB_SETFOREGROUND | MB_TOPMOST)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def switch(lang_dir: Path) -> str:
    """Activate the other language pack. Returns ``RU`` or ``EN``."""
    active = lang_dir / SLOT
    ru = lang_dir / f"{SLOT}.ru"
    en = lang_dir / f"{SLOT}.en"

    if not active.exists():
        raise FileNotFoundError(f"активный пакет не найден: {active}")

    if ru.exists() and en.exists():
        active_hash = sha256(active)
        if active_hash == sha256(ru):
            target, state = en, "EN"
        elif active_hash == sha256(en):
            target, state = ru, "RU"
        else:
            raise RuntimeError(
                "файл de.moe не совпадает ни с de.moe.ru, ни с de.moe.en.\n"
                "Запустите tools/install_moe.py заново.")
        tmp = lang_dir / (SLOT + ".tmp")
        shutil.copy2(target, tmp)
        os.replace(tmp, active)
        return state

    # Legacy v0.1.0 layout: de.moe (active) + de.moe.en (other pack).
    if not en.exists():
        raise FileNotFoundError(
            f"пакеты не найдены в {lang_dir}\n"
            "Сначала установите их: python tools/install_moe.py")
    tmp = lang_dir / (SLOT + ".tmp")
    os.replace(active, tmp)
    os.replace(en, active)
    os.replace(tmp, en)
    # Sizes differ: ru.moe ~1.19 MB, en.moe ~0.93 MB.
    return "EN" if active.stat().st_size < en.stat().st_size else "RU"


def fl_running() -> bool:
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq FL64.exe"],
                         capture_output=True).stdout.decode("mbcs", "replace")
    return "FL64.exe" in out


def restart_fl(folder: Path) -> None:
    subprocess.run(["taskkill", "/IM", "FL64.exe", "/F"], capture_output=True)
    time.sleep(1.0)
    exe = folder / "FL64.exe"
    if exe.exists():
        subprocess.Popen([str(exe)], cwd=str(folder))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fl-folder", default=str(DEFAULT_FOLDER))
    ap.add_argument("--hotkey", default="ctrl+alt+shift+l")
    ap.add_argument("--switch-once", action="store_true")
    args = ap.parse_args()

    fl_folder = Path(args.fl_folder)
    lang_dir = fl_folder / "System" / "Languages"

    if args.switch_once:
        state = switch(lang_dir)
        log(f"switch-once -> {state}")
        print("state:", state)
        if fl_running():
            ans = message(
                f"Язык переключён на {state}. Перезапустить FL Studio,\n"
                "чтобы применить язык?\n\n"
                "Несохранённые изменения будут потеряны.")
            if ans == IDYES:
                restart_fl(fl_folder)
        return 0

    mods, key = parse_hotkey(args.hotkey)
    HOTKEY_ID = 0xB001
    if not ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, mods, key):
        text = (f"Не удалось занять горячую клавишу {args.hotkey.upper()}.\n"
                "Возможно, переключатель уже запущен или клавиша занята другой программой.")
        log(f"RegisterHotKey failed for {args.hotkey}")
        message(text, flags=MB_ICONERROR)
        raise SystemExit(text)

    log(f"listening on {args.hotkey.upper()} for {fl_folder}")
    print(f"FL Studio RU/EN switch is active. Hotkey: {args.hotkey.upper()}")
    print("Close this window to stop.")
    msg = wt.MSG()
    try:
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                try:
                    state = switch(lang_dir)
                except Exception as exc:  # noqa: BLE001
                    log(f"switch failed: {exc}")
                    message(f"Не удалось переключить язык:\n{exc}", flags=MB_ICONERROR)
                    continue
                log(f"hotkey -> {state}")
                print(f"switched to {state}")
                ans = message(
                    f"Язык переключён на {state}. Перезапустить FL Studio,\n"
                    "чтобы применить язык?\n\n"
                    "Несохранённые изменения будут потеряны.")
                if ans == IDYES:
                    restart_fl(fl_folder)
    except KeyboardInterrupt:
        pass
    finally:
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
