"""Filename hygiene and formatting helpers shared by the server and GUI."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

_ILLEGAL = '<>:"/\\|?*'
_MAX_NAME = 160


def sanitize_filename(raw: str) -> str:
    """Turn arbitrary client input into a safe, plain file name."""
    name = unquote(raw or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch >= " " and ch not in _ILLEGAL)
    name = name.strip().strip(".").strip()
    if not name:
        name = "file"
    if len(name) > _MAX_NAME:
        stem, dot, ext = name.rpartition(".")
        if dot and 0 < len(ext) <= 12:
            name = stem[: _MAX_NAME - len(ext) - 1] + "." + ext
        else:
            name = name[:_MAX_NAME]
    return name


def unique_path(folder: Path, name: str) -> Path:
    """Return a non-existing path in *folder*, adding ' (1)' style suffixes."""
    folder = Path(folder)
    candidate = folder / name
    if not candidate.exists():
        return candidate
    stem, ext = candidate.stem, candidate.suffix
    index = 1
    while True:
        candidate = folder / f"{stem} ({index}){ext}"
        if not candidate.exists():
            return candidate
        index += 1


def human_size(num: float) -> str:
    num = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(num)} B"
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} TB"


def human_speed(bytes_per_second: float) -> str:
    if bytes_per_second <= 0:
        return "—"
    return human_size(bytes_per_second) + "/s"
