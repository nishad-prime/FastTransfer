"""The tkinter desktop application."""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from uuid import uuid4

from PIL import Image, ImageTk

from . import config, net
from .camera import CameraReader, camera_available
from .client import Peer, TransferCancelled, parse_link
from .discovery import Discovery
from .files import human_size, human_speed
from .qr import make_qr_image
from .server import TransferServer

BG = "#0b0f17"
PANEL = "#131a26"
PANEL2 = "#1a2331"
LINE = "#243044"
TEXT = "#e8eefc"
MUTED = "#8794a8"
ACCENT = "#3d8bfd"
ACCENT_DARK = "#2f6fd0"
GREEN = "#3ddc84"
RED = "#ff6b6b"

FONT = "Segoe UI"
MONO = "Consolas"


class FastTransferApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.cfg = config.load_config()
        # Keep the access code across launches so a scanned link or bookmark
        # keeps working after a restart. It is generated once and saved.
        self.key = self.cfg.get("key") or config.new_key()
        self.cfg["key"] = self.key
        config.save_config(self.cfg)
        self.shared = Path(self.cfg["shared_dir"])
        try:
            self.shared.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.shared = config.DEFAULT_SHARED
            self.shared.mkdir(parents=True, exist_ok=True)

        self.queue: queue.Queue = queue.Queue()
        self.peers: dict[str, Peer] = {}
        self.active: Peer | None = None
        self.transfers: dict[str, dict] = {}
        self.cancels: dict[str, threading.Event] = {}
        self.host_ips = net.local_ipv4s()
        self.addr_index = 0
        self.link = ""
        self._qr_photo = None
        self._closing = False
        self._clients: dict[str, float] = {}
        self._conn_text = ""

        self.title("FastTransfer")
        self.geometry("1100x730")
        self.minsize(1060, 680)
        self.configure(bg=BG)
        self._set_icon()
        self._configure_style()

        self.server = TransferServer(
            self.shared,
            self.key,
            self.cfg["device_name"],
            self.queue.put,
            port=int(self.cfg["port"]),
        )
        try:
            self.port = self.server.start()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("FastTransfer", f"Could not start the transfer server.\n\n{exc}")
            self.destroy()
            raise SystemExit(1) from exc

        self._build()
        self._update_link()
        self._render_peers()

        self.discovery = Discovery(
            self.cfg["device_name"],
            self.port,
            self.key,
            lambda items: self.queue.put({"t": "discovery", "peers": items}),
            log=config.log,
        )
        self.discovery.start()

        self._say(f"Ready · sharing {self.shared}")
        if not self.cfg.get("welcome_shown"):
            self.cfg["welcome_shown"] = True
            config.save_config(self.cfg)
            self.after(400, self._welcome)
        self.bind("<F5>", lambda _e: self.discovery.announce_now())
        self.bind("<Control-o>", lambda _e: self.send_files())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._drain)

    # ------------------------------------------------------------------ UI
    def _set_icon(self):
        try:
            if config.ICON_ICO.exists():
                self.iconbitmap(str(config.ICON_ICO))
        except tk.TclError:
            pass
        try:
            if config.ICON_PNG.exists():
                image = Image.open(config.ICON_PNG).resize((64, 64))
                self._icon_photo = ImageTk.PhotoImage(image)
                self.iconphoto(True, self._icon_photo)
        except Exception:  # noqa: BLE001
            pass

    def _configure_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=BG, foreground=TEXT, font=(FONT, 10), borderwidth=0)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=TEXT)
        style.configure("Card.TLabel", background=PANEL, foreground=TEXT)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED)
        style.configure("CardMuted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Title.TLabel", background=BG, foreground=TEXT, font=(FONT, 21, "bold"))
        style.configure("Device.TLabel", background=BG, foreground=TEXT, font=(FONT, 12, "bold"))
        style.configure("H2.TLabel", background=PANEL, foreground=TEXT, font=(FONT, 12, "bold"))
        style.configure("Section.TLabel", background=PANEL, foreground=MUTED, font=(FONT, 8, "bold"))
        style.configure("ConnOn.TLabel", background=BG, foreground=GREEN, font=(FONT, 9))
        style.configure("ConnOff.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))

        style.configure("TButton", background=PANEL2, foreground=TEXT, padding=(12, 7), borderwidth=0)
        style.map(
            "TButton",
            background=[("pressed", "#2b3a52"), ("active", "#243044"), ("disabled", "#161d29")],
            foreground=[("disabled", "#5c6980")],
        )
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", padding=(14, 9))
        style.map(
            "Accent.TButton",
            background=[("pressed", ACCENT_DARK), ("active", "#4a92ff"), ("disabled", "#2a3648")],
            foreground=[("disabled", MUTED)],
        )
        style.configure("Small.TButton", padding=(8, 4), font=(FONT, 9))

        style.configure(
            "TEntry",
            fieldbackground=PANEL2,
            foreground=TEXT,
            insertcolor=TEXT,
            bordercolor=LINE,
            lightcolor=PANEL2,
            darkcolor=PANEL2,
            padding=6,
        )
        style.map("TEntry", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", MUTED)])

        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            borderwidth=0,
            rowheight=27,
            font=(FONT, 9),
        )
        style.configure(
            "Treeview.Heading",
            background=PANEL2,
            foreground=MUTED,
            relief="flat",
            padding=(8, 6),
            font=(FONT, 9, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", PANEL2)], foreground=[("active", TEXT)])
        style.map("Treeview", background=[("selected", "#1f3a63")], foreground=[("selected", TEXT)])

        style.configure(
            "Transfer.Horizontal.TProgressbar",
            troughcolor=PANEL2,
            background=ACCENT,
            bordercolor=PANEL2,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=6,
        )
        style.configure(
            "Vertical.TScrollbar",
            background=PANEL2,
            troughcolor=PANEL,
            bordercolor=PANEL,
            arrowcolor=MUTED,
            gripcount=0,
        )
        style.map("Vertical.TScrollbar", background=[("active", LINE)])
        style.configure("TSeparator", background=LINE)

    def _build(self):
        outer = ttk.Frame(self, padding=(20, 16, 20, 12))
        outer.pack(fill="both", expand=True)
        self._build_header(outer).pack(fill="x")

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(18, 0))
        body.columnconfigure(0, minsize=386)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_qr_card(body).grid(row=0, column=0, sticky="nsew", padx=(0, 16))

        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self._build_peers_card(right).grid(row=0, column=0, sticky="ew")
        self._build_transfers_card(right).grid(row=1, column=0, sticky="nsew", pady=(16, 0))

        status = ttk.Frame(outer)
        status.pack(fill="x", pady=(12, 0))
        self.status_var = tk.StringVar(value="Starting…")
        ttk.Label(status, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")
        ttk.Label(status, text="Local network only · no accounts · no cloud", style="Muted.TLabel").pack(
            side="right"
        )

    def _build_header(self, parent) -> ttk.Frame:
        header = ttk.Frame(parent)
        header.columnconfigure(0, weight=1)

        title_box = ttk.Frame(header)
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(title_box, text="FastTransfer", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="Two-way file transfer over your local network",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(1, 0))

        info = ttk.Frame(header)
        info.grid(row=0, column=1, sticky="e")
        ttk.Label(info, text=self.cfg["device_name"], style="Device.TLabel").pack(anchor="e")

        addr_row = ttk.Frame(info)
        addr_row.pack(anchor="e", pady=(3, 0))
        self.addr_var = tk.StringVar()
        ttk.Label(addr_row, textvariable=self.addr_var, style="Muted.TLabel").pack(side="left")
        ttk.Button(
            addr_row, text="Change IP", style="Small.TButton", command=self._cycle_address
        ).pack(side="left", padx=(6, 0))

        self.conn_var = tk.StringVar(value="No device connected")
        self.conn_label = ttk.Label(info, textvariable=self.conn_var, style="ConnOff.TLabel")
        self.conn_label.pack(anchor="e", pady=(5, 0))
        return header

    def _build_qr_card(self, parent) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)

        ttk.Label(card, text="Scan to connect", style="H2.TLabel").pack(anchor="w")
        ttk.Label(
            card,
            text="Point a phone camera here, or scan it from another\nFastTransfer device, to open a two-way channel.",
            style="CardMuted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(3, 14))

        holder = tk.Frame(card, bg="#ffffff", padx=9, pady=9, highlightthickness=0, bd=0)
        holder.pack()
        self.qr_label = tk.Label(holder, bg="#ffffff", bd=0)
        self.qr_label.pack()

        link_row = ttk.Frame(card, style="Card.TFrame")
        link_row.pack(fill="x", pady=(16, 0))
        self.link_var = tk.StringVar()
        ttk.Entry(link_row, textvariable=self.link_var, state="readonly", font=(MONO, 9)).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(link_row, text="Copy", width=6, command=self._copy_link).pack(side="left", padx=(8, 0))

        ttk.Button(card, text="Scan QR code", style="Accent.TButton", command=self.open_scan).pack(
            fill="x", pady=(12, 0)
        )

        actions = ttk.Frame(card, style="Card.TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(
            actions, text="Can't connect?", style="Small.TButton", command=self.open_help
        ).pack(side="left")
        ttk.Button(
            actions, text="New access code", style="Small.TButton", command=self._rotate_key
        ).pack(side="right")

        ttk.Separator(card, orient="horizontal").pack(fill="x", pady=16)
        ttk.Label(card, text="SHARED FOLDER", style="Section.TLabel").pack(anchor="w")
        folder_row = ttk.Frame(card, style="Card.TFrame")
        folder_row.pack(fill="x", pady=(6, 0))
        self.folder_var = tk.StringVar(value=str(self.shared))
        ttk.Label(
            folder_row,
            textvariable=self.folder_var,
            style="CardMuted.TLabel",
            wraplength=252,
            justify="left",
        ).pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text="Open", command=self._open_folder).pack(side="left", padx=(8, 0))
        ttk.Label(
            card,
            text="Files here can be downloaded by connected devices.",
            style="CardMuted.TLabel",
            wraplength=320,
            justify="left",
        ).pack(anchor="w", pady=(8, 0))
        return card

    def _build_peers_card(self, parent) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x")

        ttk.Label(head, text="Nearby devices", style="H2.TLabel").pack(side="left")
        self.peer_count = ttk.Label(head, text="", style="CardMuted.TLabel")
        self.peer_count.pack(side="left", padx=(8, 0))
        ttk.Button(head, text="Add link", command=lambda: self.open_scan(False)).pack(side="right")
        ttk.Button(head, text="Connect", command=self._connect_selected).pack(
            side="right", padx=(0, 8)
        )

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, pady=(10, 0))
        columns = ("device", "address", "status")
        self.peer_tree = ttk.Treeview(wrap, columns=columns, show="headings", height=4, selectmode="browse")
        self.peer_tree.heading("device", text="Device", anchor="w")
        self.peer_tree.heading("address", text="Address", anchor="w")
        self.peer_tree.heading("status", text="Status", anchor="w")
        self.peer_tree.column("device", width=240, minwidth=140, stretch=True, anchor="w")
        self.peer_tree.column("address", width=150, minwidth=110, stretch=False, anchor="w")
        self.peer_tree.column("status", width=120, minwidth=90, stretch=False, anchor="w")
        self.peer_tree.tag_configure("on", foreground=GREEN)
        self.peer_tree.tag_configure("off", foreground=TEXT)
        self.peer_tree.tag_configure("empty", foreground=MUTED)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.peer_tree.yview)
        self.peer_tree.configure(yscrollcommand=scroll.set)
        self.peer_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.peer_tree.bind("<Double-1>", lambda _e: self._connect_selected())
        self.peer_tree.bind("<Return>", lambda _e: self._connect_selected())
        return card

    def _build_transfers_card(self, parent) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=16)
        head = ttk.Frame(card, style="Card.TFrame")
        head.pack(fill="x")

        ttk.Label(head, text="Transfers", style="H2.TLabel").pack(side="left")
        ttk.Button(head, text="Send files…", style="Accent.TButton", command=self.send_files).pack(
            side="right"
        )
        ttk.Button(head, text="Browse files", command=self._browse_peer).pack(side="right", padx=(0, 8))
        ttk.Button(head, text="Cancel", command=self._cancel_selected).pack(side="right", padx=(0, 8))

        wrap = ttk.Frame(card, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, pady=(10, 0))
        columns = ("name", "dir", "size", "progress", "speed", "status")
        self.transfer_tree = ttk.Treeview(
            wrap, columns=columns, show="headings", selectmode="extended", height=6
        )
        headings = {
            "name": ("File", 176, True, "w"),
            "dir": ("Direction", 82, False, "w"),
            "size": ("Size", 64, False, "e"),
            "progress": ("Progress", 66, False, "e"),
            "speed": ("Speed", 78, False, "e"),
            "status": ("Status", 90, False, "w"),
        }
        for key, (label, width, stretch, anchor) in headings.items():
            self.transfer_tree.heading(key, text=label, anchor=anchor)
            self.transfer_tree.column(key, width=width, minwidth=54, stretch=stretch, anchor=anchor)
        self.transfer_tree.tag_configure("ok", foreground="#9fe8bf")
        self.transfer_tree.tag_configure("err", foreground=RED)
        self.transfer_tree.tag_configure("cancel", foreground=MUTED)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.transfer_tree.yview)
        self.transfer_tree.configure(yscrollcommand=scroll.set)
        self.transfer_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        bottom = ttk.Frame(card, style="Card.TFrame")
        bottom.pack(fill="x", pady=(10, 0))
        self.overall = ttk.Progressbar(
            bottom, style="Transfer.Horizontal.TProgressbar", mode="determinate", maximum=100
        )
        self.overall.pack(side="left", fill="x", expand=True)
        ttk.Button(bottom, text="Clear finished", style="Small.TButton", command=self._clear_finished).pack(
            side="left", padx=(10, 0)
        )
        ttk.Button(bottom, text="Open folder", style="Small.TButton", command=self._open_folder).pack(
            side="left", padx=(6, 0)
        )
        return card

    # ------------------------------------------------------------ helpers
    def _welcome(self):
        messagebox.showinfo(
            "Welcome to FastTransfer",
            "Everything stays on your local network — no accounts, no cloud.\n\n"
            "• Phone: scan the QR code with the camera, then upload or download files.\n"
            "• Another PC: run FastTransfer there too. It appears under Nearby devices, "
            "or scan its QR code.\n\n"
            "If Windows Firewall asks about network access, choose Allow "
            "(Private networks) — otherwise other devices cannot connect.",
            parent=self,
        )

    def _say(self, message: str):
        try:
            self.status_var.set(message)
        except Exception:  # noqa: BLE001
            pass
        config.log(message)

    def _update_link(self):
        ip = self.host_ips[self.addr_index % len(self.host_ips)]
        self.link = f"http://{ip}:{self.port}/?k={self.key}"
        self.link_var.set(self.link)
        self.addr_var.set(f"{ip}:{self.port}   ·   code {self.key}")
        image = make_qr_image(self.link, 238)
        self._qr_photo = ImageTk.PhotoImage(image)
        self.qr_label.configure(image=self._qr_photo)

    def _cycle_address(self):
        if len(self.host_ips) <= 1:
            self._say("This PC only has one usable network address.")
            return
        self.addr_index = (self.addr_index + 1) % len(self.host_ips)
        self._update_link()
        self._say(f"QR link now uses {self.host_ips[self.addr_index]}")

    def _copy_link(self):
        self.clipboard_clear()
        self.clipboard_append(self.link)
        self._say("Link copied to clipboard")

    def _rotate_key(self):
        if not messagebox.askyesno(
            "New access code",
            "Generate a new access code?\n\n"
            "QR codes and links you already shared will stop working until you scan again.",
            parent=self,
        ):
            return
        self.key = config.new_key()
        self.cfg["key"] = self.key
        config.save_config(self.cfg)
        self.server.key = self.key
        self.discovery.key = self.key
        self._update_link()
        self._say("New access code generated — scan the QR code again on other devices")

    def open_help(self):
        HelpDialog(self)

    def _open_folder(self):
        try:
            os.startfile(str(self.shared))  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("FastTransfer", f"Could not open the folder:\n{exc}")

    # ----------------------------------------------------------- scanning
    def open_scan(self, start_camera: bool = True):
        ScanDialog(self, start_camera=start_camera)

    def connect_from_link(self, text: str):
        try:
            peer = parse_link(text)
        except ValueError as exc:
            messagebox.showerror("Invalid link", str(exc))
            return
        self._register_peer(peer, manual=True)
        self._connect(peer)

    def _register_peer(self, peer: Peer, manual: bool = False):
        existing = self.peers.get(peer.addr)
        if existing is not None:
            if existing.name and existing.name != existing.host:
                peer.name = existing.name
            peer.discovered = existing.discovered
        if manual:
            peer.manual = True
        self.peers[peer.addr] = peer
        self._render_peers()

    # -------------------------------------------------------------- peers
    def _render_peers(self):
        selection = self.peer_tree.selection()
        keep = selection[0] if selection else None
        for iid in self.peer_tree.get_children():
            self.peer_tree.delete(iid)

        peers = sorted(self.peers.values(), key=lambda item: (item.name or "").lower())
        for peer in peers:
            connected = self.active is not None and self.active.addr == peer.addr
            status = "● Connected" if connected else "Available"
            self.peer_tree.insert(
                "",
                "end",
                iid=peer.addr,
                values=(peer.name or "Unknown device", peer.addr, status),
                tags=("on" if connected else "off",),
            )
        if not peers:
            self.peer_tree.insert(
                "",
                "end",
                iid="__empty__",
                values=("No devices found yet", "scan a code or add a link", ""),
                tags=("empty",),
            )
            self.peer_count.configure(text="")
        else:
            self.peer_count.configure(text=f"{len(peers)} found")

        if keep and self.peer_tree.exists(keep):
            self.peer_tree.selection_set(keep)

    def _connect_selected(self):
        selection = self.peer_tree.selection()
        if not selection or selection[0] == "__empty__":
            self._say("Select a device in the list first.")
            return
        peer = self.peers.get(selection[0])
        if peer is not None:
            self._connect(peer)

    def _connect(self, peer: Peer):
        self._say(f"Connecting to {peer.name}…")

        def work():
            try:
                info = peer.ping()
                self.queue.put({"t": "connected", "peer": peer, "info": info})
            except Exception as exc:  # noqa: BLE001
                self.queue.put({"t": "connect_failed", "peer": peer, "error": str(exc)})

        threading.Thread(target=work, daemon=True).start()

    def _target_peer(self) -> Peer | None:
        if self.active is not None:
            return self.active
        selection = self.peer_tree.selection()
        if selection and selection[0] != "__empty__":
            return self.peers.get(selection[0])
        return None

    # ---------------------------------------------------------- transfers
    def _begin_transfer(self, tid: str, name: str, direction: str, size: int):
        self.transfers[tid] = {
            "name": name,
            "dir": direction,
            "size": int(size or 0),
            "done": 0,
            "speed": 0.0,
            "status": "active",
            "last_t": time.time(),
            "last_done": 0,
        }
        self.transfer_tree.insert("", "end", iid=tid, values=self._row_values(tid))
        self.transfer_tree.see(tid)

    def _row_values(self, tid: str):
        row = self.transfers[tid]
        size = row["size"] or 0
        if row["status"] == "done":
            percent = 100
        elif size:
            percent = min(100, int(row["done"] * 100 / size))
        else:
            percent = 0
        direction = "↑ Sending" if row["dir"] == "out" else "↓ Receiving"
        status = {
            "active": "In progress",
            "done": "Complete",
            "error": "Failed",
            "cancelled": "Cancelled",
        }.get(row["status"], row["status"])
        speed = human_speed(row["speed"]) if row["status"] == "active" else "—"
        return (row["name"], direction, human_size(size), f"{percent}%", speed, status)

    def _refresh_row(self, tid: str, tag: str | None = None):
        if not self.transfer_tree.exists(tid):
            return
        tags = (tag,) if tag else ()
        self.transfer_tree.item(tid, values=self._row_values(tid), tags=tags)

    def send_files(self):
        peer = self._target_peer()
        if peer is None:
            messagebox.showinfo(
                "FastTransfer",
                "Connect to a device first.\n\nScan its QR code, or pick a device from "
                "Nearby devices and press Connect.",
            )
            return
        if self.active is None:
            self.active = peer
            self.conn_var.set(f"● Connected to {peer.name}")
            self.conn_label.configure(style="ConnOn.TLabel")
            self._render_peers()

        paths = filedialog.askopenfilenames(title="Choose files to send")
        for raw in paths:
            self._upload_file(peer, Path(raw))

    def _upload_file(self, peer: Peer, path: Path):
        try:
            size = path.stat().st_size
        except OSError as exc:
            messagebox.showerror("FastTransfer", f"Cannot read {path.name}:\n{exc}")
            return

        tid = "cli-" + uuid4().hex[:10]
        self._begin_transfer(tid, path.name, "out", size)
        cancel = threading.Event()
        self.cancels[tid] = cancel
        self._say(f"Sending {path.name} to {peer.name}…")

        def progress(done, total):
            self.queue.put(
                {"t": "transfer", "dir": "out", "phase": "progress", "id": tid, "done": done}
            )

        def work():
            try:
                result = peer.upload(path, progress=progress, cancel=cancel)
                final_name = (result or {}).get("name") or path.name
                self.queue.put(
                    {
                        "t": "transfer",
                        "dir": "out",
                        "phase": "done",
                        "id": tid,
                        "name": final_name,
                        "done": size,
                    }
                )
            except TransferCancelled:
                self.queue.put({"t": "transfer", "dir": "out", "phase": "cancelled", "id": tid})
            except Exception as exc:  # noqa: BLE001
                self.queue.put(
                    {"t": "transfer", "dir": "out", "phase": "error", "id": tid, "error": str(exc)}
                )
            finally:
                self.cancels.pop(tid, None)

        threading.Thread(target=work, daemon=True).start()

    def download_from_peer(self, peer: Peer, name: str):
        tid = "cli-" + uuid4().hex[:10]
        self._begin_transfer(tid, name, "in", 0)
        cancel = threading.Event()
        self.cancels[tid] = cancel
        self._say(f"Downloading {name} from {peer.name}…")

        def progress(done, total):
            self.queue.put(
                {
                    "t": "transfer",
                    "dir": "in",
                    "phase": "progress",
                    "id": tid,
                    "done": done,
                    "size": total,
                }
            )

        def work():
            try:
                dest = peer.download(name, self.shared, progress=progress, cancel=cancel)
                self.queue.put(
                    {
                        "t": "transfer",
                        "dir": "in",
                        "phase": "done",
                        "id": tid,
                        "name": dest.name,
                        "done": dest.stat().st_size,
                    }
                )
            except TransferCancelled:
                self.queue.put({"t": "transfer", "dir": "in", "phase": "cancelled", "id": tid})
            except Exception as exc:  # noqa: BLE001
                self.queue.put(
                    {"t": "transfer", "dir": "in", "phase": "error", "id": tid, "error": str(exc)}
                )
            finally:
                self.cancels.pop(tid, None)

        threading.Thread(target=work, daemon=True).start()

    def _browse_peer(self):
        peer = self._target_peer()
        if peer is None:
            messagebox.showinfo("FastTransfer", "Select or connect to a device first.")
            return
        BrowseDialog(self, peer)

    def _cancel_selected(self):
        selection = self.transfer_tree.selection()
        if not selection:
            self._say("Select a transfer to cancel.")
            return
        for tid in selection:
            row = self.transfers.get(tid)
            if row is None or row["status"] != "active":
                continue
            event = self.cancels.get(tid)
            if event is not None:
                event.set()
            else:
                self.server.cancel(tid)
            self._say(f"Cancelling {row['name']}…")

    def _clear_finished(self):
        for tid, row in list(self.transfers.items()):
            if row["status"] != "active":
                self.transfer_tree.delete(tid)
                del self.transfers[tid]

    # ------------------------------------------------------------- events
    def _drain(self):
        if self._closing:
            return
        try:
            while True:
                event = self.queue.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        self._tick()
        self.after(100, self._drain)

    def _handle_event(self, event: dict):
        kind = event.get("t")
        if kind == "transfer":
            self._on_transfer(event)
        elif kind == "discovery":
            self._on_discovery(event.get("peers") or [])
        elif kind == "connected":
            self._on_connected(event["peer"], event.get("info") or {})
        elif kind == "http":
            self._on_http(event)
        elif kind == "connect_failed":
            peer = event["peer"]
            self._say(f"Could not connect to {peer.name}: {event.get('error')}")
            messagebox.showerror(
                "Connection failed",
                f"Could not reach {peer.name} ({peer.addr}).\n\n{event.get('error')}\n\n"
                "Make sure FastTransfer is running on the other device and both are on the same network.",
            )

    def _on_connected(self, peer: Peer, info: dict):
        name = info.get("device") or peer.name
        peer.name = name
        self.active = peer
        if peer.addr not in self.peers:
            self.peers[peer.addr] = peer
        self._refresh_conn()
        self._render_peers()
        self._say(f"Connected to {name} ({peer.addr}) — ready to send or browse files")

    def _on_http(self, event: dict):
        """A browser (usually a phone) asked this PC for something."""
        client = str(event.get("client") or "")
        if not client or client.startswith("127.") or client in self.host_ips:
            return
        first = client not in self._clients
        self._clients[client] = time.time()
        if first:
            self._say(f"Web page opened from {client} — uploads land in {self.shared}")

    def _on_discovery(self, items: list[dict]):
        seen = set()
        for item in items:
            try:
                host = item["host"]
                port = int(item["port"])
                key = item["key"]
            except (KeyError, TypeError, ValueError):
                continue
            addr = f"{host}:{port}"
            seen.add(addr)
            peer = self.peers.get(addr)
            if peer is None:
                peer = Peer(host, port, key, name=item.get("name"))
                self.peers[addr] = peer
            else:
                peer.key = key
                if item.get("name"):
                    peer.name = item["name"]
            peer.discovered = True
            peer.last_seen = time.time()

        for addr, peer in list(self.peers.items()):
            if addr in seen:
                continue
            peer.discovered = False
            if peer.manual:
                continue
            if self.active is not None and self.active.addr == addr:
                continue
            del self.peers[addr]

        self._render_peers()

    def _on_transfer(self, event: dict):
        tid = event.get("id")
        if not tid:
            return
        direction = event.get("dir", "in")
        phase = event.get("phase")

        if phase == "start":
            name = event.get("name") or "file"
            size = int(event.get("size") or 0)
            self._begin_transfer(tid, name, direction, size)
            if direction == "in":
                self._say(f"Receiving {name}…")
            else:
                self._say(f"Sending {name}…")
            return

        row = self.transfers.get(tid)
        if row is None:
            return

        if phase == "progress":
            row["done"] = int(event.get("done") or 0)
            if event.get("size"):
                row["size"] = int(event["size"])
        elif phase == "done":
            final = event.get("name")
            if final:
                row["name"] = final
            row["done"] = int(event.get("done") or row["size"] or row["done"])
            row["size"] = row["size"] or row["done"]
            row["status"] = "done"
            row["speed"] = 0.0
            self._refresh_row(tid, tag="ok")
            if direction == "in":
                self._say(f"Received {row['name']} → {self.shared}")
            else:
                self._say(f"Sent {row['name']}")
        elif phase == "error":
            row["status"] = "error"
            self._refresh_row(tid, tag="err")
            self._say(f"{row['name']} failed: {event.get('error') or 'unknown error'}")
        elif phase == "cancelled":
            row["status"] = "cancelled"
            self._refresh_row(tid, tag="cancel")
            self._say(f"Cancelled {row['name']}")

    def _tick(self):
        now = time.time()
        active = None
        for tid, row in list(self.transfers.items()):
            if row["status"] != "active":
                continue
            active = row
            if now - row["last_t"] >= 0.35:
                elapsed = max(0.001, now - row["last_t"])
                row["speed"] = max(0.0, (row["done"] - row["last_done"]) / elapsed)
                row["last_t"] = now
                row["last_done"] = row["done"]
                self._refresh_row(tid)
        if active is not None and active["size"]:
            self.overall.configure(value=min(100, active["done"] * 100 / active["size"]))
        else:
            self.overall.configure(value=0)
        self._refresh_conn()

    def _refresh_conn(self):
        now = time.time()
        if self.active is not None:
            text, style = f"● Connected to {self.active.name}", "ConnOn.TLabel"
        else:
            recent = [(seen, ip) for ip, seen in self._clients.items() if now - seen < 15]
            if recent:
                ip = max(recent)[1]
                text, style = f"● Web page open · {ip}", "ConnOn.TLabel"
            else:
                text, style = "No device connected", "ConnOff.TLabel"
        if text != self._conn_text:
            self._conn_text = text
            self.conn_var.set(text)
            self.conn_label.configure(style=style)

    # -------------------------------------------------------------- close
    def _on_close(self):
        self._closing = True
        try:
            self.discovery.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.server.stop()
        except Exception:  # noqa: BLE001
            pass
        self.cfg["shared_dir"] = str(self.shared)
        config.save_config(self.cfg)
        self.destroy()


class HelpDialog(tk.Toplevel):
    """Troubleshooting: why a phone or another PC cannot reach this app."""

    def __init__(self, app: FastTransferApp):
        super().__init__(app)
        self.app = app
        self.title("Can't connect?")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app)
        self.geometry("620x600")
        self.update_idletasks()
        try:
            x = app.winfo_rootx() + (app.winfo_width() - 620) // 2
            y = app.winfo_rooty() + (app.winfo_height() - 600) // 2
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass

        wrap = ttk.Frame(self, padding=20)
        wrap.pack(fill="both", expand=True)

        ttk.Label(wrap, text="Can't connect?", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            wrap,
            text=(
                "Both devices must be on the same Wi-Fi/router, and FastTransfer must stay open "
                "on this PC. Guest Wi-Fi networks usually block device-to-device traffic."
            ),
            style="Muted.TLabel",
            wraplength=560,
            justify="left",
        ).pack(anchor="w", pady=(4, 14))

        ttk.Label(wrap, text="THE LINK TO OPEN", style="Section.TLabel").pack(anchor="w")
        link_row = ttk.Frame(wrap)
        link_row.pack(fill="x", pady=(6, 0))
        self.link_var = tk.StringVar(value=app.link)
        ttk.Entry(link_row, textvariable=self.link_var, state="readonly", font=(MONO, 9)).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(link_row, text="Copy", width=6, command=self._copy).pack(side="left", padx=(8, 0))

        btns = ttk.Frame(wrap)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="Open on this PC", command=lambda: webbrowser.open(app.link)).pack(
            side="left"
        )
        self.test_btn = ttk.Button(btns, text="Test the server", command=self._test)
        self.test_btn.pack(side="left", padx=(8, 0))

        self.test_var = tk.StringVar(value="")
        ttk.Label(
            wrap, textvariable=self.test_var, style="Muted.TLabel", wraplength=560, justify="left"
        ).pack(anchor="w", pady=(10, 0))

        ttk.Separator(wrap, orient="horizontal").pack(fill="x", pady=16)

        ttk.Label(wrap, text="IF THE PHONE SHOWS “SITE CAN'T BE REACHED”", style="Section.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            wrap,
            text=(
                "1. Phone and PC on the same Wi-Fi (not a guest network).\n"
                "2. Windows Firewall allows FastTransfer. Use the button below, or choose Allow "
                "when Windows asks.\n"
                "3. If the code opened inside a QR-scanner app, tap its menu and choose "
                "“Open in browser”.\n"
                f"4. This PC's addresses: {', '.join(app.host_ips)}\n"
                "   If the link shows the wrong one, close this dialog and press “Change IP”."
            ),
            style="Muted.TLabel",
            wraplength=560,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        fw = ttk.Frame(wrap)
        fw.pack(fill="x", pady=(14, 0))
        ttk.Button(fw, text="Windows Firewall settings", command=self._open_firewall).pack(side="left")
        ttk.Button(
            fw, text="Allow FastTransfer (admin)…", style="Accent.TButton", command=self._allow_firewall
        ).pack(side="left", padx=(8, 0))

        bottom = ttk.Frame(wrap)
        bottom.pack(fill="x", side="bottom", pady=(16, 0))
        ttk.Button(bottom, text="Open log", command=self._open_log).pack(side="left")
        ttk.Button(bottom, text="Close", command=self.destroy).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.app.link)
        self.test_var.set("Link copied to the clipboard.")

    def _test(self):
        self.test_btn.configure(state="disabled")
        self.test_var.set("Checking this PC's own web server…")
        threading.Thread(target=self._run_test, daemon=True).start()

    def _run_test(self):
        url = self.app.link
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                resp.read(2048)
                code = resp.status
            msg = (
                f"✓ This PC answers on {url.split('/?')[0]} (HTTP {code}).\n"
                "The server and link are fine. If the phone still cannot open it, the devices "
                "are not reaching each other — check the Wi-Fi network and the firewall."
            )
        except (urllib.error.URLError, OSError, ValueError) as exc:
            msg = (
                f"✗ This PC could not open its own link:\n{exc}\n"
                "Close this dialog and press “Change IP” to try another network address."
            )
        self.after(0, lambda: self._show_test(msg))

    def _show_test(self, message: str):
        try:
            self.test_var.set(message)
            self.test_btn.configure(state="normal")
        except tk.TclError:
            pass

    def _open_firewall(self):
        try:
            subprocess.Popen(["control.exe", "firewall.cpl"])
        except OSError as exc:
            messagebox.showerror("FastTransfer", f"Could not open firewall settings:\n{exc}", parent=self)

    def _allow_firewall(self):
        script = config.ROOT / "firewall.ps1"
        if not script.exists():
            messagebox.showerror(
                "FastTransfer", f"firewall.ps1 was not found in\n{config.ROOT}", parent=self
            )
            return
        params = f'-NoProfile -ExecutionPolicy Bypass -File "{script}"'
        try:
            import ctypes

            rc = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", "powershell.exe", params, str(config.ROOT), 1
            )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("FastTransfer", f"Could not start PowerShell:\n{exc}", parent=self)
            return
        if rc <= 32:
            messagebox.showinfo(
                "FastTransfer",
                "The administrator prompt was cancelled, so no firewall rule was added.",
                parent=self,
            )
        else:
            self.app._say("Firewall rule installer started — approve the administrator prompt")

    def _open_log(self):
        try:
            if config.LOG_PATH.exists():
                os.startfile(str(config.LOG_PATH))  # type: ignore[attr-defined]
            else:
                self.test_var.set("No log yet — nothing has gone wrong so far.")
        except OSError as exc:
            messagebox.showerror("FastTransfer", f"Could not open the log:\n{exc}", parent=self)


class ScanDialog(tk.Toplevel):
    """Webcam QR scanner plus a paste-the-link fallback."""

    def __init__(self, app: FastTransferApp, start_camera: bool = True):
        super().__init__(app)
        self.app = app
        self.reader: CameraReader | None = None
        self._photo = None
        self._submitted = False

        available, reason = camera_available() if start_camera else (False, "")
        self.camera_mode = bool(start_camera and available)

        self.title("Scan QR code" if start_camera else "Add device by link")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app)

        if self.camera_mode:
            height = 730
        elif start_camera:
            height = 540
        else:
            height = 300
        self.geometry(f"560x{height}")
        self.update_idletasks()
        try:
            x = app.winfo_rootx() + (app.winfo_width() - 560) // 2
            y = app.winfo_rooty() + (app.winfo_height() - height) // 2
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass

        wrap = ttk.Frame(self, padding=20)
        wrap.pack(fill="both", expand=True)

        if start_camera:
            heading = "Scan the other device's code"
            subtitle = "Open FastTransfer on the other computer and scan the QR code shown there."
        else:
            heading = "Connect by link"
            subtitle = "Paste the link shown under the QR code on the other device."
        ttk.Label(wrap, text=heading, style="Title.TLabel").pack(anchor="w")
        ttk.Label(wrap, text=subtitle, style="Muted.TLabel", wraplength=500, justify="left").pack(
            anchor="w", pady=(4, 12)
        )

        if start_camera:
            box_height = 360 if available else 150
            preview = tk.Frame(wrap, bg="#05080e", width=480, height=box_height)
            preview.pack_propagate(False)
            preview.pack()
            self.preview = tk.Label(
                preview, bg="#05080e", fg=MUTED, text="", bd=0, wraplength=440, justify="center"
            )
            self.preview.pack(fill="both", expand=True)
            if not available:
                self.preview.configure(
                    text="Camera scanning unavailable\n\nUse the paste box below instead.",
                    font=(FONT, 11),
                )

            self.cam_status = tk.Label(
                wrap, bg=BG, fg=MUTED, text="", anchor="w", justify="left", wraplength=500
            )
            self.cam_status.pack(fill="x", pady=(8, 0))
            if not available:
                self.cam_status.configure(text=reason, fg="#e0b341")

            ttk.Separator(wrap, orient="horizontal").pack(fill="x", pady=14)
            ttk.Label(wrap, text="Or paste the link", style="H2.TLabel").pack(anchor="w")
            ttk.Label(
                wrap,
                text="Copy the link shown under the QR code on the other device.",
                style="Muted.TLabel",
            ).pack(anchor="w", pady=(3, 8))

        row = ttk.Frame(wrap)
        row.pack(fill="x")
        self.link_var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.link_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self._submit(self.link_var.get()))
        ttk.Button(
            row, text="Connect", style="Accent.TButton", command=lambda: self._submit(self.link_var.get())
        ).pack(side="left", padx=(8, 0))

        self.hint = tk.Label(wrap, bg=BG, fg=MUTED, text="", anchor="w", wraplength=500, justify="left")
        self.hint.pack(fill="x", pady=(10, 0))

        self.protocol("WM_DELETE_WINDOW", self._close)
        self.grab_set()

        if self.camera_mode:
            self.cam_status.configure(text="Looking for a QR code…")
            self.reader = CameraReader()
            self.reader.start()
            self.after(40, self._poll)
        elif start_camera:
            self.hint.configure(text="Tip: install opencv-python and pyzbar to scan with a webcam.")
        else:
            entry.focus_set()

    def _poll(self):
        if not self.winfo_exists() or self.reader is None:
            return
        frame, code, error = self.reader.snapshot()
        if error:
            self.cam_status.configure(text=error, fg="#e0b341")
            self.reader.stop()
            self.reader = None
            self.preview.configure(text="Camera stopped\n\nUse the paste box below.", font=(FONT, 11))
            return
        if code and not self._submitted:
            self.reader.stop()
            self.reader = None
            self._submitted = True
            self._submit(code)
            return
        if frame is not None:
            image = frame.resize((480, 360))
            self._photo = ImageTk.PhotoImage(image)
            self.preview.configure(image=self._photo, text="")
        self.after(40, self._poll)

    def _submit(self, text: str):
        text = (text or "").strip()
        if not text:
            self.hint.configure(text="Scan a code or paste a link first.", fg="#e0b341")
            return
        try:
            peer = parse_link(text)
        except ValueError as exc:
            self.hint.configure(text=str(exc), fg=RED)
            return
        self._close()
        self.app.connect_from_link(peer.link())

    def _close(self):
        if self.reader is not None:
            self.reader.stop()
            self.reader = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class BrowseDialog(tk.Toplevel):
    """Lists the files shared by a peer and downloads them into our folder."""

    def __init__(self, app: FastTransferApp, peer: Peer):
        super().__init__(app)
        self.app = app
        self.peer = peer
        self.q: queue.Queue = queue.Queue()
        self.files: list[dict] = []

        self.title(f"Files on {peer.name}")
        self.configure(bg=BG)
        self.geometry("620x520")
        self.transient(app)
        self.grab_set()

        wrap = ttk.Frame(self, padding=18)
        wrap.pack(fill="both", expand=True)

        head = ttk.Frame(wrap)
        head.pack(fill="x")
        ttk.Label(head, text=f"Shared by {peer.name}", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text=peer.addr, style="Muted.TLabel").pack(side="left", padx=(10, 0))

        body = ttk.Frame(wrap)
        body.pack(fill="both", expand=True, pady=(14, 0))
        columns = ("name", "size", "modified")
        self.tree = ttk.Treeview(body, columns=columns, show="headings", selectmode="extended")
        self.tree.heading("name", text="File", anchor="w")
        self.tree.heading("size", text="Size", anchor="e")
        self.tree.heading("modified", text="Modified", anchor="w")
        self.tree.column("name", width=330, stretch=True, anchor="w")
        self.tree.column("size", width=90, stretch=False, anchor="e")
        self.tree.column("modified", width=130, stretch=False, anchor="w")
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        foot = ttk.Frame(wrap)
        foot.pack(fill="x", pady=(14, 0))
        self.status = tk.Label(foot, bg=BG, fg=MUTED, text="Loading…", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(foot, text="Close", command=self.destroy).pack(side="right")
        ttk.Button(foot, text="Download selected", style="Accent.TButton", command=self._download_selected).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(foot, text="Refresh", command=self._load).pack(side="right", padx=(0, 8))

        self._load()
        self.after(100, self._poll)

    def _load(self):
        self.status.configure(text="Loading…", fg=MUTED)

        def work():
            try:
                self.q.put(("ok", self.peer.list_files()))
            except Exception as exc:  # noqa: BLE001
                self.q.put(("err", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        if not self.winfo_exists():
            return
        try:
            kind, payload = self.q.get_nowait()
        except queue.Empty:
            self.after(100, self._poll)
            return
        if kind == "ok":
            self.files = payload
            for iid in self.tree.get_children():
                self.tree.delete(iid)
            for index, item in enumerate(payload):
                size = human_size(item.get("size", 0))
                stamp = time.strftime("%b %d, %H:%M", time.localtime(item.get("mtime", 0)))
                self.tree.insert("", "end", iid=str(index), values=(item.get("name", "?"), size, stamp))
            self.status.configure(
                text=f"{len(payload)} file(s) available" if payload else "The other device is not sharing any files yet.",
                fg=MUTED,
            )
        else:
            self.status.configure(text=f"Could not load files: {payload}", fg=RED)
        self.after(100, self._poll)

    def _download_selected(self):
        selection = self.tree.selection()
        if not selection:
            self.status.configure(text="Select one or more files first.", fg="#e0b341")
            return
        names = []
        for iid in selection:
            try:
                names.append(self.files[int(iid)]["name"])
            except (ValueError, IndexError, KeyError):
                continue
        for name in names:
            self.app.download_from_peer(self.peer, name)
        if names:
            self.status.configure(text=f"Downloading {len(names)} file(s) — watch the main window.", fg=GREEN)


def main():
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass

    try:
        app = FastTransferApp()
        app.mainloop()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        import traceback

        detail = traceback.format_exc()
        config.log("CRASH\n" + detail)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "FastTransfer crashed",
                f"{exc}\n\nDetails were written to:\n{config.LOG_PATH}",
            )
            root.destroy()
        except Exception:  # noqa: BLE001
            pass
        raise
