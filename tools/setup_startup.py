"""Start the RU/EN hotkey listener automatically at Windows login.

Creates a shortcut in the user's Startup folder that launches ``toggle.py``
with ``pythonw.exe`` (no console window).  Works from the repository or from
an extracted release archive (``setup_startup.py`` next to ``toggle.py``).

Examples::

    python tools/setup_startup.py --start   # create shortcut and run now
    python tools/setup_startup.py --remove  # remove the shortcut only
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOGGLE = HERE / "toggle.py"
LNK_NAME = "FL Studio RU-EN Toggle.lnk"


def pythonw() -> Path:
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return candidate if candidate.exists() else Path(sys.executable)


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise SystemExit("APPDATA is not set")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def shortcut_path() -> Path:
    return startup_dir() / LNK_NAME


def create_shortcut() -> int:
    if not TOGGLE.exists():
        print(f"toggle.py not found next to this script: {TOGGLE}", file=sys.stderr)
        return 2
    lnk = shortcut_path()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    ps = r"""
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut($env:FLRU_LNK)
$lnk.TargetPath = $env:FLRU_PYTHONW
$lnk.Arguments = '"' + $env:FLRU_SCRIPT + '"'
$lnk.WorkingDirectory = $env:FLRU_WORKDIR
$lnk.WindowStyle = 7
$lnk.Description = 'FL Studio RU/EN hotkey switcher (Ctrl+Alt+Shift+L)'
$lnk.Save()
"""
    env = os.environ.copy()
    env.update({
        "FLRU_LNK": str(lnk),
        "FLRU_PYTHONW": str(pythonw()),
        "FLRU_SCRIPT": str(TOGGLE),
        "FLRU_WORKDIR": str(HERE),
    })
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(f"failed to create shortcut: {r.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"startup shortcut: {lnk}")
    return 0


def listener_running() -> bool:
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { "
        "$_.Name -in @('pythonw.exe','python.exe') -and $_.CommandLine -like '*toggle.py*' } "
        "| Select-Object -First 1 -ExpandProperty ProcessId"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return bool(r.stdout.strip())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", action="store_true",
                    help="also launch the listener in the background now")
    ap.add_argument("--remove", action="store_true",
                    help="remove the Startup shortcut and exit")
    args = ap.parse_args()

    if args.remove:
        lnk = shortcut_path()
        if lnk.exists():
            lnk.unlink()
            print(f"removed: {lnk}")
        else:
            print(f"not found: {lnk}")
        return 0

    rc = create_shortcut()
    if rc:
        return rc
    if not args.start:
        print("listener will start at next login; run with --start to launch it now")
        return 0

    if listener_running():
        print("listener is already running")
        return 0

    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(pythonw()), str(TOGGLE)], cwd=str(HERE), creationflags=flags)
    time.sleep(1.5)
    print("listener started in background (hotkey Ctrl+Alt+Shift+L)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
