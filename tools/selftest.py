"""Headless self-test: two instances, both directions, discovery, auth.

    python tools/selftest.py
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from fasttransfer.client import Peer, PeerError  # noqa: E402
from fasttransfer.discovery import Discovery  # noqa: E402
from fasttransfer.server import TransferServer  # noqa: E402

FAILED: list[str] = []


def check(label: str, condition: bool, extra: str = ""):
    print(("PASS  " if condition else "FAIL  ") + label + (f"  ({extra})" if extra else ""))
    if not condition:
        FAILED.append(label)


def free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("no free port")


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="fts-selftest-"))
    a_dir = root / "a"
    b_dir = root / "b"
    a_dir.mkdir()
    b_dir.mkdir()

    events: list[dict] = []
    port_a = free_port(19000)
    port_b = free_port(19060)
    a = TransferServer(a_dir, "AAAAAA", "Device A", events.append, port=port_a)
    b = TransferServer(b_dir, "BBBBBB", "Device B", events.append, port=port_b)
    a.start()
    b.start()

    peer_b = Peer("127.0.0.1", b.port, "BBBBBB")

    check("ping identifies device", peer_b.ping().get("device") == "Device B")

    # A -> B
    payload = os.urandom(3 * 1024 * 1024 + 12345)
    src = root / "payload.bin"
    src.write_bytes(payload)
    seen = []
    peer_b.upload(src, progress=lambda done, total: seen.append(done))
    check("upload arrives intact", (b_dir / "payload.bin").read_bytes() == payload)
    check("upload progress reported", bool(seen) and seen[-1] == len(payload), f"{len(seen)} callbacks")

    # duplicate name is deduplicated
    peer_b.upload(src)
    check("duplicate name kept, not overwritten", (b_dir / "payload (1).bin").exists())

    # B -> A (download from B's share)
    listing = peer_b.list_files()
    check("list files sees shared files", len(listing) == 2, str([f["name"] for f in listing]))
    dest = peer_b.download("payload.bin", a_dir)
    check("download arrives intact", dest.read_bytes() == payload, str(dest))

    # auth
    bad = Peer("127.0.0.1", b.port, "WRONG1")
    try:
        bad.ping()
        check("wrong access code rejected", False)
    except PeerError as exc:
        check("wrong access code rejected", "access" in str(exc).lower(), str(exc))

    # delete
    peer_b.delete("payload (1).bin")
    check("delete removes file", not (b_dir / "payload (1).bin").exists())

    # mobile page
    with urllib.request.urlopen(f"http://127.0.0.1:{b.port}/?k=BBBBBB", timeout=5) as response:
        page = response.read().decode("utf-8")
    check("mobile page served", "FastTransfer" in page and "BBBBBB" in page)
    check("mobile page uses a label file picker", 'for="file"' in page and 'class="sr"' in page)
    check("mobile page uploads with POST", 'xhr.open("POST"' in page)
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{b.port}/?k=nope", timeout=5)
        no_code = ""
    except urllib.error.HTTPError as exc:
        no_code = exc.read().decode("utf-8")
    check("mobile page hides without code", "not valid" in no_code.lower())

    # phone-style POST upload (the mobile page uses POST for compatibility)
    request = urllib.request.Request(
        f"http://127.0.0.1:{b.port}/upload?k=BBBBBB&name=phone.txt",
        data=b"hello from a phone",
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        posted = json.loads(response.read())
    check(
        "POST upload works (phone style)",
        bool(posted.get("ok")) and (b_dir / "phone.txt").read_bytes() == b"hello from a phone",
        str(posted),
    )

    # server events
    kinds = {(e.get("dir"), e.get("phase")) for e in events}
    check("server emitted receive events", ("in", "done") in kinds)
    check("server emitted send events", ("out", "done") in kinds)

    # discovery between two instances
    last_a: dict = {"items": []}
    last_b: dict = {"items": []}
    d_a = Discovery("Device A", a.port, "AAAAAA", lambda items: last_a.update(items=items))
    d_b = Discovery("Device B", b.port, "BBBBBB", lambda items: last_b.update(items=items))
    d_a.start()
    d_b.start()
    time.sleep(4.0)
    d_a.stop()
    d_b.stop()
    def own(items, port):
        return [p for p in items if p["port"] == port]

    check(
        "discovery: A sees B once",
        len(own(last_a["items"], b.port)) == 1,
        str(last_a["items"]),
    )
    check(
        "discovery: B sees A once",
        len(own(last_b["items"], a.port)) == 1,
        str(last_b["items"]),
    )

    # cancelled upload leaves no partial file
    big = root / "cancel.bin"
    big.write_bytes(os.urandom(6 * 1024 * 1024))
    cancel = threading.Event()
    result = {}

    def run_cancel():
        try:
            peer_b.upload(big, cancel=cancel)
            result["ok"] = True
        except Exception as exc:  # noqa: BLE001
            result["err"] = exc

    cancel.set()
    thread = threading.Thread(target=run_cancel)
    thread.start()
    thread.join(15)
    check("cancel aborts upload", "err" in result, repr(result))
    for _ in range(20):
        if not (b_dir / "cancel.bin").exists():
            break
        time.sleep(0.15)
    check("cancel leaves no partial file", not (b_dir / "cancel.bin").exists())

    a.stop()
    b.stop()
    shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILED:
        print(f"{len(FAILED)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
