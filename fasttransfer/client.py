"""Client side of the transfer protocol, used to talk to another instance."""

from __future__ import annotations

import http.client
import json
import os
import socket
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

from . import config
from .files import sanitize_filename, unique_path

CHUNK = 256 * 1024


class PeerError(Exception):
    """Raised when the remote device refuses or fails a request."""


class TransferCancelled(Exception):
    """Raised when the local user cancels a transfer."""


class Peer:
    """A reachable FastTransfer instance."""

    def __init__(self, host: str, port: int, key: str, name: str | None = None):
        self.host = host
        self.port = int(port)
        self.key = key
        self.name = name or host
        self.discovered = False
        self.manual = False
        self.last_seen = 0.0

    # -- identity ---------------------------------------------------------
    @property
    def addr(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def link(self) -> str:
        return f"{self.base_url}/?k={self.key}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Peer({self.addr}, name={self.name!r})"

    # -- plumbing ---------------------------------------------------------
    def _connection(self, timeout: float) -> http.client.HTTPConnection:
        return http.client.HTTPConnection(self.host, self.port, timeout=timeout)

    def _url(self, path: str, **params) -> str:
        params["k"] = self.key
        return f"{path}?{urlencode(params)}"

    def _request_json(self, method: str, path: str, timeout: float = 10.0, **params):
        conn = self._connection(timeout)
        try:
            conn.request(method, self._url(path, **params))
            response = conn.getresponse()
            body = response.read()
        except (OSError, http.client.HTTPException) as exc:
            raise PeerError(_friendly(exc)) from exc
        finally:
            conn.close()
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except ValueError:
            payload = {}
        if response.status != 200:
            message = payload.get("error") if isinstance(payload, dict) else None
            raise PeerError(message or f"device returned HTTP {response.status}")
        return payload

    # -- API --------------------------------------------------------------
    def ping(self, timeout: float = 4.0) -> dict:
        payload = self._request_json("GET", "/ping", timeout)
        if isinstance(payload.get("device"), str) and payload["device"].strip():
            self.name = payload["device"].strip()
        return payload

    def list_files(self, timeout: float = 10.0) -> list[dict]:
        payload = self._request_json("GET", "/api/list", timeout)
        files = payload.get("files")
        return files if isinstance(files, list) else []

    def delete(self, name: str) -> None:
        self._request_json("DELETE", "/file", 10.0, name=name)

    def upload(self, path: Path, progress=None, cancel=None) -> dict:
        path = Path(path)
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise PeerError(f"cannot read {path.name}: {exc}") from exc

        conn = self._connection(60)
        try:
            try:
                conn.putrequest("PUT", self._url("/upload", name=path.name), skip_accept_encoding=True)
                conn.putheader("Content-Type", "application/octet-stream")
                conn.putheader("Content-Length", str(size))
                conn.endheaders()
            except (OSError, http.client.HTTPException) as exc:
                raise PeerError(_friendly(exc)) from exc

            sent = 0
            try:
                with open(path, "rb") as handle:
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise TransferCancelled()
                        chunk = handle.read(CHUNK)
                        if not chunk:
                            break
                        conn.send(chunk)
                        sent += len(chunk)
                        if progress is not None:
                            progress(sent, size)
            except TransferCancelled:
                raise
            except (OSError, http.client.HTTPException) as exc:
                raise PeerError(_friendly(exc)) from exc

            try:
                response = conn.getresponse()
                body = response.read()
            except (OSError, http.client.HTTPException) as exc:
                raise PeerError(_friendly(exc)) from exc
        finally:
            conn.close()

        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except ValueError:
            payload = {}
        if response.status != 200:
            message = payload.get("error") if isinstance(payload, dict) else None
            raise PeerError(message or f"device returned HTTP {response.status}")
        return payload

    def download(self, name: str, dest_dir: Path, progress=None, cancel=None) -> Path:
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = unique_path(dest_dir, sanitize_filename(name))
        partial = target.with_name(target.name + ".part")

        conn = self._connection(60)
        try:
            try:
                conn.request("GET", self._url("/download", name=name))
                response = conn.getresponse()
            except (OSError, http.client.HTTPException) as exc:
                raise PeerError(_friendly(exc)) from exc

            if response.status != 200:
                try:
                    body = response.read()
                except OSError:
                    body = b""
                try:
                    payload = json.loads(body.decode("utf-8")) if body else {}
                except ValueError:
                    payload = {}
                message = payload.get("error") if isinstance(payload, dict) else None
                raise PeerError(message or f"device returned HTTP {response.status}")

            total = int(response.getheader("Content-Length") or 0)
            received = 0
            try:
                with open(partial, "wb") as handle:
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise TransferCancelled()
                        try:
                            chunk = response.read(CHUNK)
                        except (OSError, http.client.HTTPException) as exc:
                            raise PeerError(_friendly(exc)) from exc
                        if not chunk:
                            break
                        handle.write(chunk)
                        received += len(chunk)
                        if progress is not None:
                            progress(received, total)
            except TransferCancelled:
                raise
            except OSError as exc:
                raise PeerError(_friendly(exc)) from exc
        finally:
            conn.close()

        if total and received != total:
            try:
                partial.unlink()
            except OSError:
                pass
            raise PeerError("download was incomplete")

        os.replace(partial, target)
        return target


def _friendly(exc: Exception) -> str:
    if isinstance(exc, socket.timeout):
        return "timed out - is the other device still online?"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused - FastTransfer may not be running there"
    if isinstance(exc, socket.gaierror):
        return "could not resolve that address"
    text = str(exc).strip()
    return text or exc.__class__.__name__


def parse_link(text: str) -> Peer:
    """Accept a full QR link, a bare host:port, or http://ip:port/?k=CODE."""
    text = (text or "").strip().strip('"').strip("'")
    if not text:
        raise ValueError("Enter a link or scan a QR code first.")
    if "://" not in text:
        text = "http://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// links are supported.")
    host = parsed.hostname
    if not host:
        raise ValueError("That link has no address in it.")
    try:
        port = parsed.port or config.DEFAULT_PORT
    except ValueError as exc:
        raise ValueError("That link has an invalid port.") from exc
    key = (parse_qs(parsed.query).get("k") or [""])[0].strip()
    if not key:
        raise ValueError("That link has no access code (the ?k= part).")
    return Peer(host, port, key)
