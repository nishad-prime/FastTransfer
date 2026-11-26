"""FastTransfer entry point (also used by the Start Menu shortcut)."""

from __future__ import annotations

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

try:
    from fasttransfer.ui import main  # noqa: E402
except ModuleNotFoundError as exc:
    # Launched through pythonw.exe there is no console, so use a native dialog.
    message = (
        f"FastTransfer is missing a Python package: {exc.name}\n\n"
        "Open a terminal in this folder and run:\n"
        "    python -m pip install -r requirements.txt\n\n"
        "or run install.ps1 again."
    )
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "FastTransfer", 0x10)
    except Exception:  # noqa: BLE001
        print(message)
    raise SystemExit(1) from exc

if __name__ == "__main__":
    main()
