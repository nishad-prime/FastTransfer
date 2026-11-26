"""Application paths, defaults and small config helpers."""

from __future__ import annotations

import json
import os
import platform
import secrets
import socket
import time
from pathlib import Path

APP_NAME = "FastTransfer"
VERSION = "1.0.0"

# Fixed UDP port used for "who is on this network" beacons.
DISCOVERY_PORT = 8766
# First TCP port tried for the transfer server; nearby ports are used if busy.
DEFAULT_PORT = 8765

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICON_ICO = ASSETS / "fasttransfer.ico"
ICON_PNG = ASSETS / "fasttransfer.png"

def _config_dir() -> Path:
    """Windows: %APPDATA%; macOS: Application Support; Linux: ~/.config."""
    if os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / APP_NAME
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path.home() / ".config" / APP_NAME


CONFIG_DIR = _config_dir()
CONFIG_PATH = CONFIG_DIR / "config.json"
LOG_PATH = CONFIG_DIR / "fasttransfer.log"

DEFAULT_SHARED = Path.home() / "FastTransfer"

KEY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I/O/0/1


def default_device_name() -> str:
    name = (socket.gethostname() or "").split(".")[0].strip()
    return name[:32] or "My PC"


def new_key(length: int = 6) -> str:
    return "".join(secrets.choice(KEY_ALPHABET) for _ in range(length))


def load_config() -> dict:
    cfg = {
        "device_name": default_device_name(),
        "shared_dir": str(DEFAULT_SHARED),
        "port": DEFAULT_PORT,
        "key": "",
        "welcome_shown": False,
    }
    try:
        data = json.loads(CONFIG_PATH.read_text("utf-8"))
    except (OSError, ValueError):
        return cfg
    if isinstance(data, dict):
        for key, default in cfg.items():
            value = data.get(key)
            if isinstance(value, type(default)):
                cfg[key] = value
    return cfg


def save_config(cfg: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), "utf-8")
    except OSError:
        pass


def log(message: str) -> None:
    """Append a line to the rolling log file (never raises)."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 1_000_000:
            try:
                LOG_PATH.replace(LOG_PATH.with_suffix(".old.log"))
            except OSError:
                pass
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"{stamp}  {message}\n")
    except OSError:
        pass
