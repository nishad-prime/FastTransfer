"""Network helpers: find this machine's LAN addresses and broadcast targets."""

from __future__ import annotations

import socket


def primary_ipv4() -> str:
    """Best-effort address of the interface that reaches the LAN/Internet."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # No packets are sent; connect() just picks a route/interface.
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        sock.close()

    if not ip or ip.startswith("127."):
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                candidate = info[4][0]
                if candidate and not candidate.startswith("127."):
                    return candidate
        except OSError:
            pass
    return ip or "127.0.0.1"


def local_ipv4s() -> list[str]:
    """All usable IPv4 addresses, most likely LAN address first."""
    found: list[str] = []
    primary = primary_ipv4()
    if primary and not primary.startswith("127."):
        found.append(primary)
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return found or [primary]


def broadcast_targets(ips: list[str]) -> set[str]:
    """Limited broadcast plus a /24 directed broadcast for each local address."""
    targets = {"255.255.255.255"}
    for ip in ips:
        if ip.startswith("127."):
            continue
        parts = ip.split(".")
        if len(parts) == 4:
            targets.add(".".join(parts[:3] + ["255"]))
    return targets
