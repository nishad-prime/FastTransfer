"""HTTP transfer server: serves the phone page, uploads and downloads.

Wire protocol (deliberately tiny, no dependencies):
    GET    /                  mobile web UI (needs ?k=<access code>)
    GET    /api/list?k=       JSON list of shared files
    GET    /api/info?k=       JSON device info
    GET    /ping?k=           JSON liveness/identity check
    PUT    /upload?k=&name=   raw request body is written to the shared folder
    GET    /download?k=&name= streams a shared file
    DELETE /file?k=&name=     deletes a shared file
"""

from __future__ import annotations

import html
import json
import mimetypes
import threading
import uuid
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import config
from .files import sanitize_filename, unique_path
from .mobile import MOBILE_HTML

CHUNK = 256 * 1024


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Never silently share a port with another instance.
    allow_reuse_address = False
    request_queue_size = 16


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FastTransfer/" + config.VERSION
    sys_version = ""

    # -- plumbing ---------------------------------------------------------
    @property
    def ctx(self) -> TransferServer:
        return self.server.ctx  # type: ignore[attr-defined]

    def log_message(self, fmt, *args):  # noqa: A003 - silence default logging
        pass

    def _route(self):
        parsed = urlparse(self.path)
        return parsed.path, parse_qs(parsed.query)

    def _authorized(self, query) -> bool:
        supplied = query.get("k", [""])[0]
        if not supplied:
            return False
        try:
            return compare_digest(supplied.encode("utf-8", "replace"), self.ctx.key.encode("utf-8"))
        except (TypeError, UnicodeError):
            return False

    def _send_bytes(self, body: bytes, status: int = 200, ctype: str = "text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            self.close_connection = True

    def _json(self, obj, status: int = 200):
        self._send_bytes(json.dumps(obj).encode("utf-8"), status, "application/json; charset=utf-8")

    def _text(self, text: str, status: int = 200):
        self._send_bytes(text.encode("utf-8"), status, "text/html; charset=utf-8")

    def _not_found(self):
        self._json({"ok": False, "error": "not found"}, 404)

    def _forbidden(self):
        self._json({"ok": False, "error": "bad access code"}, 403)

    def _denied(self, method: str, path: str):
        self.ctx.note(method, path, self._client_ip(), 403)
        self._forbidden()

    def _client_ip(self) -> str:
        try:
            return self.client_address[0]
        except (TypeError, IndexError):
            return "?"

    # -- GET --------------------------------------------------------------
    def do_GET(self):
        path, query = self._route()
        self.ctx.note("GET", path, self._client_ip())
        if path == "/favicon.ico":
            self._send_bytes(b"", 204)
            return
        if path == "/":
            if not self._authorized(query):
                self._text(NEED_CODE_HTML, 403)
                return
            key = query["k"][0]
            page = (
                MOBILE_HTML.replace("__KEY_JSON__", json.dumps(key))
                .replace("__NAME_JSON__", json.dumps(self.ctx.device_name))
                .replace("__NAME_HTML__", html.escape(self.ctx.device_name))
                .replace("__VERSION__", config.VERSION)
            )
            self._text(page)
            return
        if not self._authorized(query):
            self._denied("GET", path)
            return
        if path == "/ping":
            self._json({"ok": True, "device": self.ctx.device_name, "version": config.VERSION})
        elif path == "/api/info":
            self._json(
                {
                    "ok": True,
                    "device": self.ctx.device_name,
                    "version": config.VERSION,
                    "port": self.ctx.port,
                }
            )
        elif path == "/api/list":
            self._json({"ok": True, "device": self.ctx.device_name, "files": self.ctx.list_files()})
        elif path == "/download":
            self._download(query)
        else:
            self._not_found()

    # -- PUT / DELETE -----------------------------------------------------
    def do_PUT(self):
        self._receive("PUT")

    def do_POST(self):
        self._receive("POST")

    def _receive(self, method: str):
        path, query = self._route()
        self.ctx.note(method, path, self._client_ip())
        if path != "/upload":
            self._not_found()
            return
        if not self._authorized(query):
            self._denied(method, path)
            return
        self._upload(query)

    def do_DELETE(self):
        path, query = self._route()
        self.ctx.note("DELETE", path, self._client_ip())
        if not self._authorized(query):
            self._denied("DELETE", path)
            return
        if path != "/file":
            self._not_found()
            return
        name = sanitize_filename(query.get("name", [""])[0])
        target = self.ctx.shared / name
        try:
            if not target.is_file():
                self._not_found()
                return
            target.unlink()
        except OSError as exc:
            self._json({"ok": False, "error": str(exc)}, 500)
            return
        self.ctx.log(f"deleted {name}")
        self._json({"ok": True})

    # -- transfers --------------------------------------------------------
    def _upload(self, query):
        try:
            length = int(self.headers.get("Content-Length", ""))
            if length < 0:
                raise ValueError
        except (TypeError, ValueError):
            self._json({"ok": False, "error": "Content-Length required"}, 411)
            return

        requested = sanitize_filename(query.get("name", [""])[0])
        dest = unique_path(self.ctx.shared, requested)
        transfer_id = "srv-" + uuid.uuid4().hex[:10]
        self.ctx.register(transfer_id)
        self.ctx.emit("in", "start", transfer_id, name=dest.name, size=length, source=self.client_address[0])

        received = 0
        failure = None
        cancelled = False
        try:
            with open(dest, "wb") as handle:
                while received < length:
                    if self.ctx.is_cancelled(transfer_id):
                        cancelled = True
                        raise ConnectionAbortedError("cancelled")
                    chunk = self.rfile.read(min(CHUNK, length - received))
                    if not chunk:
                        raise ConnectionResetError("connection closed before the file finished")
                    handle.write(chunk)
                    received += len(chunk)
                    self.ctx.emit("in", "progress", transfer_id, done=received)
        except ConnectionAbortedError:
            cancelled = True
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            failure = str(exc) or exc.__class__.__name__
        finally:
            self.ctx.release(transfer_id)

        if failure or cancelled:
            try:
                dest.unlink()
            except OSError:
                pass
            self.close_connection = True
            if cancelled:
                self.ctx.emit("in", "cancelled", transfer_id)
                try:
                    self._json({"ok": False, "error": "cancelled"}, 499)
                except OSError:
                    pass
            else:
                self.ctx.emit("in", "error", transfer_id, error=failure)
                try:
                    self._json({"ok": False, "error": failure}, 400)
                except OSError:
                    pass
            return

        self.ctx.emit("in", "done", transfer_id, name=dest.name, path=str(dest), done=received)
        self.ctx.log(f"received {dest.name} ({received} bytes) from {self.client_address[0]}")
        self._json({"ok": True, "name": dest.name, "size": received})

    def _download(self, query):
        name = sanitize_filename(query.get("name", [""])[0])
        target = self.ctx.shared / name
        try:
            if not target.is_file():
                self._not_found()
                return
            size = target.stat().st_size
        except OSError:
            self._not_found()
            return

        transfer_id = "srv-" + uuid.uuid4().hex[:10]
        self.ctx.register(transfer_id)
        self.ctx.emit("out", "start", transfer_id, name=name, size=size, target=self.client_address[0])

        self.send_response(200)
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        ascii_name = name.encode("ascii", "replace").decode("ascii").replace('"', "'")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header(
            "Content-Disposition",
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
        )
        self.end_headers()

        sent = 0
        cancelled = False
        try:
            with open(target, "rb") as handle:
                while True:
                    if self.ctx.is_cancelled(transfer_id):
                        cancelled = True
                        break
                    chunk = handle.read(CHUNK)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    sent += len(chunk)
                    self.ctx.emit("out", "progress", transfer_id, done=sent)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            cancelled = True
        except OSError:
            cancelled = True
        finally:
            self.ctx.release(transfer_id)

        if cancelled or sent < size:
            self.close_connection = True
            self.ctx.emit("out", "cancelled" if cancelled else "error", transfer_id)
        else:
            self.ctx.emit("out", "done", transfer_id, done=sent)
            self.ctx.log(f"sent {name} ({size} bytes) to {self.client_address[0]}")


NEED_CODE_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FastTransfer</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0f17;color:#e8eefc;
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:24px;text-align:center}
.card{max-width:420px;background:#131a26;border:1px solid #243044;border-radius:18px;padding:28px}
h1{font-size:20px;margin:0 0 8px}p{color:#8794a8;margin:0}
b{color:#e8eefc}
</style></head><body><div class="card">
<h1>FastTransfer</h1>
<p>This link is <b>not valid</b> — the access code is missing or has changed.<br><br>
Scan the QR code shown in the FastTransfer window on the computer again to get a fresh link.</p>
</div></body></html>"""


class TransferServer:
    """Owns the HTTP server plus the shared folder."""

    def __init__(self, shared_dir, key: str, device_name: str, emit, port: int = config.DEFAULT_PORT, host: str = "0.0.0.0"):
        self.shared = Path(shared_dir)
        self.key = key
        self.device_name = device_name
        self.emit_cb = emit
        self.requested_port = port
        self.host = host
        self.port: int | None = None
        self._httpd: _Server | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cancels: dict[str, threading.Event] = {}

    # -- events -----------------------------------------------------------
    def emit(self, direction: str, phase: str, transfer_id: str, **extra):
        try:
            self.emit_cb(
                {"t": "transfer", "dir": direction, "phase": phase, "id": transfer_id, **extra}
            )
        except Exception:  # noqa: BLE001 - never let UI callbacks kill a transfer
            pass

    def note(self, method: str, path: str, client: str, status: int | None = None):
        """Record an HTTP request (used by the UI to show who is connected)."""
        suffix = f" -> {status}" if status is not None else ""
        config.log(f"{method} {path}{suffix} from {client}")
        try:
            self.emit_cb(
                {"t": "http", "method": method, "path": path, "client": client, "status": status}
            )
        except Exception:  # noqa: BLE001
            pass

    def log(self, message: str):
        config.log(message)

    # -- cancellation -----------------------------------------------------
    def register(self, transfer_id: str):
        with self._lock:
            self._cancels[transfer_id] = threading.Event()

    def release(self, transfer_id: str):
        with self._lock:
            self._cancels.pop(transfer_id, None)

    def is_cancelled(self, transfer_id: str) -> bool:
        with self._lock:
            event = self._cancels.get(transfer_id)
        return bool(event and event.is_set())

    def cancel(self, transfer_id: str):
        with self._lock:
            event = self._cancels.get(transfer_id)
        if event is not None:
            event.set()

    # -- file list --------------------------------------------------------
    def list_files(self):
        items = []
        try:
            entries = list(self.shared.iterdir())
        except OSError:
            return items
        for entry in entries:
            try:
                if not entry.is_file() or entry.name.startswith(".") or entry.suffix == ".part":
                    continue
                stat = entry.stat()
            except OSError:
                continue
            items.append({"name": entry.name, "size": stat.st_size, "mtime": stat.st_mtime})
        items.sort(key=lambda item: item["mtime"], reverse=True)
        return items

    # -- lifecycle --------------------------------------------------------
    def start(self) -> int:
        last_error: Exception | None = None
        for port in range(self.requested_port, self.requested_port + 40):
            try:
                httpd = _Server((self.host, port), _Handler)
            except OSError as exc:
                last_error = exc
                continue
            httpd.ctx = self  # type: ignore[attr-defined]
            self._httpd = httpd
            self.port = port
            self._thread = threading.Thread(
                target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True
            )
            self._thread.start()
            self.log(f"server listening on {self.host}:{port}")
            return port
        raise RuntimeError(f"Could not open a port for transfers: {last_error}")

    def stop(self):
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except OSError:
                pass
