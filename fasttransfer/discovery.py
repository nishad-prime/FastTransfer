"""UDP broadcast discovery: find other FastTransfer instances on the LAN."""

from __future__ import annotations

import json
import socket
import threading
import time

from . import config, net

BEACON_INTERVAL = 2.5
PEER_TIMEOUT = 11.0
MAGIC = "FastTransfer"


class Discovery:
    """Sends a small beacon and listens for the same from other devices."""

    def __init__(self, device_name: str, port: int, key: str, on_peers, log=None):
        self.device_name = device_name
        self.port = port
        self.key = key
        self.on_peers = on_peers
        self.log = log or (lambda _msg: None)

        self._peers: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._last_signature = ""
        self._ips = net.local_ipv4s()
        self._targets = net.broadcast_targets(self._ips)
        self._listen_sock: socket.socket | None = None
        self._send_sock: socket.socket | None = None
        self._threads: list[threading.Thread] = []

    # -- lifecycle --------------------------------------------------------
    def start(self):
        try:
            self._listen_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._listen_sock.bind(("", config.DISCOVERY_PORT))
            self._listen_sock.settimeout(1.0)
        except OSError as exc:
            self.log(f"discovery listener unavailable: {exc}")
            self._listen_sock = None

        try:
            self._send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except OSError as exc:
            self.log(f"discovery sender unavailable: {exc}")
            self._send_sock = None

        if self._listen_sock is not None:
            self._threads.append(threading.Thread(target=self._listen_loop, daemon=True))
        if self._send_sock is not None:
            self._threads.append(threading.Thread(target=self._beacon_loop, daemon=True))
        for thread in self._threads:
            thread.start()
        if self._threads:
            self.log(f"discovery on udp/{config.DISCOVERY_PORT} via {', '.join(self._ips)}")

    def stop(self):
        self._stop.set()
        self._wake.set()
        for sock in (self._listen_sock, self._send_sock):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def announce_now(self):
        self._wake.set()

    # -- beacon -----------------------------------------------------------
    def _payload(self) -> bytes:
        return json.dumps(
            {
                "app": MAGIC,
                "v": 1,
                "name": self.device_name,
                "port": self.port,
                "key": self.key,
                "ip": self._ips[0] if self._ips else "",
                "ts": time.time(),
            },
            separators=(",", ":"),
        ).encode("utf-8")

    def _beacon_loop(self):
        sock = self._send_sock
        assert sock is not None
        while not self._stop.is_set():
            payload = self._payload()
            for target in self._targets:
                try:
                    sock.sendto(payload, (target, config.DISCOVERY_PORT))
                except OSError:
                    pass
            self._wake.wait(BEACON_INTERVAL)
            self._wake.clear()

    # -- listener ---------------------------------------------------------
    def _listen_loop(self):
        sock = self._listen_sock
        assert sock is not None
        while not self._stop.is_set():
            try:
                data, address = sock.recvfrom(4096)
            except TimeoutError:
                self._prune()
                continue
            except OSError:
                break
            try:
                packet = json.loads(data.decode("utf-8", "replace"))
            except ValueError:
                continue
            if not isinstance(packet, dict) or packet.get("app") != MAGIC:
                continue
            key = packet.get("key")
            if not isinstance(key, str) or not key or key == self.key:
                continue
            try:
                port = int(packet.get("port"))
            except (TypeError, ValueError):
                continue
            if not (0 < port < 65536):
                continue
            host = address[0]
            if not host or host.startswith("127."):
                continue
            name = str(packet.get("name") or host)[:64]
            advertised = packet.get("ip")
            with self._lock:
                entry = self._peers.get(key)
                if entry is None:
                    entry = {
                        "name": name,
                        "key": key,
                        "port": port,
                        "advertised": "",
                        "hosts": {},
                        "seen": 0.0,
                    }
                    self._peers[key] = entry
                entry["name"] = name
                entry["port"] = port
                entry["seen"] = time.time()
                entry["hosts"][host] = time.time()
                if isinstance(advertised, str) and advertised:
                    entry["advertised"] = advertised
            self._notify()
            self._prune()

    def _prune(self):
        cutoff = time.time() - PEER_TIMEOUT
        changed = False
        with self._lock:
            for key in list(self._peers):
                entry = self._peers[key]
                if entry["seen"] < cutoff:
                    del self._peers[key]
                    changed = True
                    continue
                stale = [host for host, seen in entry["hosts"].items() if seen < cutoff]
                for host in stale:
                    del entry["hosts"][host]
                if not entry["hosts"]:
                    del self._peers[key]
                    changed = True
        if changed:
            self._notify()

    def _notify(self):
        with self._lock:
            items = []
            for entry in self._peers.values():
                hosts = entry["hosts"]
                if not hosts:
                    continue
                advertised = entry["advertised"]
                # A device with several adapters (VPN, Hyper-V) can beacon from
                # each of them.  Prefer the address the device calls its own,
                # so we do not offer an unreachable virtual adapter.
                host = advertised if advertised in hosts else max(hosts, key=hosts.get)
                items.append(
                    {
                        "name": entry["name"],
                        "host": host,
                        "port": entry["port"],
                        "key": entry["key"],
                    }
                )
        items.sort(key=lambda item: item["name"].lower())
        signature = json.dumps(items, sort_keys=True)
        if signature == self._last_signature:
            return
        self._last_signature = signature
        try:
            self.on_peers(items)
        except Exception:  # noqa: BLE001 - UI callback must not kill the thread
            pass
