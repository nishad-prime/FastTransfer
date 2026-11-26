# FastTransfer

Direct, two-way file transfer between devices that share the same router — no cloud,
no accounts, no internet round-trip. One side shows a QR code, the other scans it, and
both can send files in either direction.

```
┌───────────────────────────┐            ┌───────────────────────────┐
│  FastTransfer (this PC)   │            │  Phone / another PC       │
│  ┌─────────────────────┐  │            │                           │
│  │   ██▀▀█ ▄▀ █▀▀██    │  │   scan     │  http://192.168.1.5:8765  │
│  │   █▄▄█▀ ▀▄▀ █▄▄█    │──┼───────────▶│  upload · download · list │
│  └─────────────────────┘  │            │                           │
│  shared folder ⇄ transfers│◀──────────▶│  same Wi-Fi / LAN only    │
└───────────────────────────┘            └───────────────────────────┘
```

## Features

- **QR code connection** – the code contains a link with a short access code, so
  opening it is enough to start transferring.
- **Phone support** – scan with the phone camera; a small web app opens with upload
  (including drag & drop), file list, downloads and delete.
- **PC ↔ PC** – other FastTransfer instances appear automatically under *Nearby
  devices* (UDP broadcast), or connect by scanning/pasting their link.
- **Both directions** – each instance runs a small HTTP server and a client, so
  either side can push files or pull them from the other's shared folder.
- **Progress, speed and cancel** for every transfer, incoming or outgoing.
- **Webcam QR scanning** on the desktop (optional, via OpenCV + pyzbar).
- **No dependencies beyond Python** for the protocol itself; only `qrcode` and
  `Pillow` are needed for the QR image.

## Install

Pick your system. Everything comes from the [latest release](https://github.com/nishad-prime/FastTransfer/releases/latest) — no repository checkout needed.

### Windows — one command

Open **PowerShell** and paste:

```powershell
$url="https://github.com/nishad-prime/FastTransfer/releases/latest/download/FastTransfer-windows.zip"; $zip="$env:TEMP\FastTransfer.zip"; iwr $url -OutFile $zip; Expand-Archive $zip "$env:LOCALAPPDATA\FastTransfer" -Force; powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\FastTransfer\FastTransfer\install.ps1"
```

It downloads the release, extracts it to `%LOCALAPPDATA%\FastTransfer`, installs
`qrcode` + `Pillow`, and creates **Start Menu → FastTransfer** and **Desktop →
FastTransfer**. Launch it from the Start Menu.

Requires Python 3.10+ on PATH ([python.org](https://www.python.org/downloads/windows/) —
tick *Add Python to PATH*). If Windows Firewall asks, allow the app (see below).

No shortcuts wanted? Run `python main.py` from the extracted folder instead.

### Linux

```bash
sudo apt install python3-tk                       # Debian/Ubuntu; Fedora: sudo dnf install python3-tkinter
curl -fL https://github.com/nishad-prime/FastTransfer/releases/latest/download/FastTransfer-macos-linux.tar.gz | tar xz
cd FastTransfer
python3 -m pip install --user -r requirements.txt
python3 main.py
```

If you use `ufw`, allow the LAN ports: `sudo ufw allow 8765/tcp && sudo ufw allow 8766/udp`.

### macOS

Install Python 3 from [python.org](https://www.python.org/downloads/macos/) (its
installer includes tkinter), then:

```bash
curl -fL https://github.com/nishad-prime/FastTransfer/releases/latest/download/FastTransfer-macos-linux.tar.gz | tar xz
cd FastTransfer
python3 -m pip install --user -r requirements.txt
python3 main.py
```

### From source (developers)

```bash
git clone https://github.com/nishad-prime/FastTransfer.git
cd FastTransfer
python -m pip install -r requirements.txt
python main.py
```

On Windows, run `powershell -ExecutionPolicy Bypass -File .\install.ps1` afterwards
to create the shortcuts.

| Release asset | Platform |
| --- | --- |
| `FastTransfer-windows.zip` | Windows 10/11 |
| `FastTransfer-macos-linux.tar.gz` | Linux and macOS |

## Using it

### From a phone

1. Open FastTransfer on the PC.
2. Scan the QR code with the phone camera (iOS/Android) and tap the link.
3. The page shows the PC's shared files. Tap **Choose files** (or the dashed area) to
   upload, or **Download** on any listed file.
4. If the link opened inside your scanner app's built-in browser, use its menu to
   **Open in browser** — some in-app browsers block file uploads.

The phone and PC must be on the same Wi-Fi/router. Guest Wi-Fi networks that block
device-to-device traffic will not work.

**Can't connect?** Press **Can't connect?** under the QR code. It tests the link from
the PC itself, opens the Windows Firewall settings, and can add the firewall rules
(as administrator). While a phone has the page open, the top-right indicator shows
its address; the log records every request.

### From another PC

1. Run FastTransfer on both PCs.
2. The other PC appears in **Nearby devices** within a few seconds (or press `F5`
   to re-announce).
3. Select it and press **Connect**.
4. Use **Send files…** to push files to it, or **Browse files** to download from it.
5. Alternatively press **Scan QR code** (webcam) or **Add link** and paste the link
   shown under the other PC's QR code.

### Sharing and receiving

Everything is stored in one shared folder:

```
Windows:  C:\Users\<you>\FastTransfer
Linux/macOS: ~/FastTransfer
```

- Files you drop in there can be downloaded by connected devices.
- Files received from other devices land there too.
- **Open folder** opens it in Explorer.
- The folder location is saved in the config file and can be changed there.

## Windows Firewall

The first time FastTransfer listens for connections, Windows may ask whether to allow
it. Choose **Allow**. Tick **Private networks**, and also **Public networks** if your
Wi-Fi is classified as Public (check with **Can't connect?** → **Windows Firewall
settings**) — otherwise other devices cannot reach this PC.

To add the rules up front (run an elevated PowerShell), or press **Allow FastTransfer
(admin)** in the **Can't connect?** dialog. The script covers `python.exe` and
`pythonw.exe` on both Private and Public profiles, plus the discovery port:

```powershell
powershell -ExecutionPolicy Bypass -File .\firewall.ps1
```

## Where things live

| Item | Windows | Linux / macOS |
| --- | --- | --- |
| Shared folder | `%USERPROFILE%\FastTransfer` | `~/FastTransfer` |
| Settings | `%APPDATA%\FastTransfer\config.json` | `~/.config/FastTransfer/config.json` |
| Log | `%APPDATA%\FastTransfer\fasttransfer.log` | `~/.config/FastTransfer/fasttransfer.log` |

`config.json` stores the device name, shared folder, preferred port, access code and
whether the welcome note was shown. The access code stays the same across restarts, so
a link you scanned earlier keeps working. Press **New access code** if you want to
invalidate old links.

## Troubleshooting

**The other PC never appears.** Both devices must be on the same subnet. Windows
Firewall must allow the app (see above). Some routers enable "AP isolation" for guest
networks, which blocks all device-to-device traffic. As a fallback, use **Add link**
with the link from the other PC.

**The phone cannot open the page.** Check that the address in the link matches the
PC's LAN address. On machines with VPN/Hyper-V adapters, press **Change IP** next to
the address to cycle through the available interfaces, then scan again. If Windows
classified your Wi-Fi as a *Public* network, allow the app on Public networks too —
`firewall.ps1` adds rules for both profiles. Also make sure the phone is not on a
guest network.

**The page opens but uploads do nothing.** Open the link in the normal Chrome/Safari
app rather than the QR scanner's built-in browser, and use the **Choose files** label
(not a long press on the link). If the page says the link expired, scan the QR code
again — someone pressed **New access code**.

**A transfer fails immediately.** The other device may have closed FastTransfer, or
the access code may have been rotated with **New access code**. Reconnect by scanning
again or picking the device from the list.

**Port already in use.** The app automatically tries the next ports (8765 → 8804).
The QR code and link always show the actual port.

**Camera scanning is unavailable.** Install the optional packages (Linux also needs
the zbar library):

```powershell
python -m pip install opencv-python pyzbar
```

```bash
sudo apt install libzbar0        # Debian/Ubuntu; macOS: brew install zbar
python3 -m pip install --user opencv-python pyzbar
```

## How it works (developer notes)

```
main.py                  entry point used by the shortcut
fasttransfer/
  ui.py                  tkinter window, transfers table, dialogs
  server.py              HTTP server: phone page, upload, download, delete
  client.py              HTTP client used to talk to another instance
  discovery.py           UDP broadcast beacons (port 8766)
  mobile.py              the phone web page (embedded HTML/CSS/JS)
  qr.py                  QR rendering
  camera.py              optional webcam QR reader
  files.py               filename sanitising, dedupe, size formatting
  config.py, net.py      paths/settings and LAN address helpers
tools/
  make_icon.py           draws assets/fasttransfer.ico + .png
  selftest.py            headless protocol test (two instances)
  uitest.py              drives the real window: connect, send, download
install.ps1              Start Menu + Desktop shortcuts
firewall.ps1             optional firewall rules
uninstall.ps1            removes the shortcuts
```

Protocol (all requests need `?k=<access code>`):

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | phone web app |
| `GET` | `/api/list` | JSON file list |
| `GET` | `/ping` | identity check |
| `POST`, `PUT` | `/upload?name=` | raw body written to the shared folder (the phone page uses POST) |
| `GET` | `/download?name=` | stream a file |
| `DELETE` | `/file?name=` | delete a file |

Uploads and downloads stream in 256 KB chunks, so large files do not sit in memory.
Partial uploads are removed if the connection drops or the receiver cancels.

Run the checks:

```powershell
python tools/selftest.py
python tools/uitest.py
```

## Security note

This is a convenience tool for trusted local networks. The access code in the link
keeps casual visitors out, but there is no encryption: anyone on the same network who
obtains the link can transfer files. Do not expose the port to the internet.

## Uninstall

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Linux/macOS: delete the extracted `FastTransfer` folder.

That removes the app/shortcuts only; the shared folder and settings stay where they are.
