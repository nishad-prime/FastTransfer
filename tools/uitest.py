"""Drives the real tkinter window without a human: connect, send, download.

    python tools/uitest.py

A window flashes briefly; no input is needed.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import fasttransfer.ui as ui  # noqa: E402
from fasttransfer import config  # noqa: E402
from fasttransfer.server import TransferServer  # noqa: E402

FAILED: list[str] = []


def check(label: str, ok: bool, extra: str = ""):
    print(("PASS  " if ok else "FAIL  ") + label + (f"  ({extra})" if extra else ""))
    if not ok:
        FAILED.append(label)


def wait(app, predicate, timeout: float = 8.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if predicate():
            return True
        time.sleep(0.02)
    app.update()
    return predicate()


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="fts-uitest-"))
    app_dir = root / "app"
    peer_dir = root / "peer"
    app_dir.mkdir()
    peer_dir.mkdir()

    peer_server = TransferServer(peer_dir, "PEER01", "Peer PC", lambda _e: None, port=19300)
    peer_server.start()

    original = config.load_config
    original_save = config.save_config
    config.load_config = lambda: {  # type: ignore[assignment]
        "device_name": "Test PC",
        "shared_dir": str(app_dir),
        "port": 19310,
        "welcome_shown": True,
    }
    config.save_config = lambda _cfg: None  # type: ignore[assignment]

    app = None
    try:
        app = ui.FastTransferApp()
        app.withdraw()
        check("window builds", app.winfo_exists() == 1)
        check("QR image rendered", bool(app.qr_label.cget("image")))
        check("link matches server", f":{app.port}/?k={app.key}" in app.link, app.link)

        app.connect_from_link(f"http://127.0.0.1:{peer_server.port}/?k=PEER01")
        check("connect completes", wait(app, lambda: app.active is not None), str(app.active))
        if app.active is not None:
            check("peer name learned", app.active.name == "Peer PC", app.active.name)
        check(
            "peer list marks connection",
            any(
                app.peer_tree.item(iid, "values")[2] == "● Connected"
                for iid in app.peer_tree.get_children()
            ),
        )

        outgoing = app_dir / "outgoing.txt"
        outgoing.write_text("hello from the GUI", encoding="utf-8")
        app._upload_file(app.active, outgoing)

        def upload_done():
            rows = [r for r in app.transfers.values() if r["name"] == "outgoing.txt"]
            return bool(rows) and rows[0]["status"] == "done"

        check("GUI send finishes", wait(app, upload_done), str(app.transfers))
        check(
            "file landed on peer",
            (peer_dir / "outgoing.txt").read_text(encoding="utf-8") == "hello from the GUI",
        )
        check(
            "transfer row says Complete",
            any(
                app.transfer_tree.item(tid, "values")[5] == "Complete"
                for tid in app.transfer_tree.get_children()
            ),
        )

        (peer_dir / "incoming.txt").write_text("hello from the peer", encoding="utf-8")
        app.download_from_peer(app.active, "incoming.txt")

        def download_done():
            rows = [r for r in app.transfers.values() if r["name"] == "incoming.txt"]
            return bool(rows) and rows[0]["status"] == "done"

        check("GUI download finishes", wait(app, download_done), str(app.transfers))
        check(
            "downloaded file in shared folder",
            (app_dir / "incoming.txt").read_text(encoding="utf-8") == "hello from the peer",
        )

        app._clear_finished()
        check("clear finished empties table", len(app.transfer_tree.get_children()) == 0)

        dialog = ui.ScanDialog(app, start_camera=False)
        check("paste-link dialog builds", dialog.winfo_exists() == 1)
        dialog._close()

        browse = ui.BrowseDialog(app, app.active)
        listed = wait(
            app,
            lambda: bool(browse.tree.get_children()) or "not sharing" in browse.status.cget("text"),
        )
        check("browse dialog lists peer files", listed and len(browse.tree.get_children()) >= 1)
        browse.destroy()

        app.active = None  # no PC peer: the phone connection indicator should show
        app.queue.put({"t": "http", "method": "GET", "path": "/api/list", "client": "192.168.0.117"})
        check(
            "browser client shown as connected",
            wait(app, lambda: "192.168.0.117" in app.conn_var.get()),
            app.conn_var.get(),
        )

        help_dialog = ui.HelpDialog(app)
        check("help dialog builds", help_dialog.winfo_exists() == 1)
        help_dialog.destroy()
    finally:
        if app is not None:
            try:
                app._on_close()
            except Exception:  # noqa: BLE001
                pass
        peer_server.stop()
        config.load_config = original  # type: ignore[assignment]
        config.save_config = original_save  # type: ignore[assignment]
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILED:
        print(f"{len(FAILED)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
