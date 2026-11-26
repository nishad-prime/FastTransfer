"""The mobile web page served at "/" (embedded so the app stays self-contained)."""

MOBILE_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0b0f17">
<title>FastTransfer · __NAME_HTML__</title>
<style>
:root{
  --bg:#0b0f17; --card:#131a26; --card2:#1a2331; --line:#243044;
  --text:#e8eefc; --muted:#8794a8; --accent:#3d8bfd; --green:#3ddc84; --red:#ff6b6b;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0}
body{
  min-height:100vh;color:var(--text);padding:calc(18px + env(safe-area-inset-top)) 16px calc(36px + env(safe-area-inset-bottom));
  background:radial-gradient(900px 520px at 88% -12%,#17263f 0%,#0b0f17 58%) fixed;
  font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
}
.wrap{max-width:640px;margin:0 auto}
header{display:flex;align-items:center;gap:14px;margin:4px 2px 20px}
.mark{
  width:48px;height:48px;border-radius:14px;display:grid;place-items:center;flex:none;
  background:linear-gradient(145deg,#4f9bff,#2b62d9);box-shadow:0 8px 24px rgba(61,139,253,.35);
  font-size:24px;color:#fff;font-weight:700
}
h1{font-size:19px;margin:0;letter-spacing:.2px}
.sub{margin:1px 0 0;color:var(--muted);font-size:13px;display:flex;align-items:center;gap:7px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 0 4px rgba(61,220,132,.12);flex:none}
.dot.off{background:var(--red);box-shadow:0 0 0 4px rgba(255,107,107,.12)}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:16px;box-shadow:0 18px 40px rgba(0,0,0,.25)}
h2{font-size:14px;margin:0;font-weight:600;letter-spacing:.2px}
.hint{color:var(--muted);font-size:12.5px;margin:6px 0 0}
button,.btn{
  font:inherit;font-weight:600;border:0;border-radius:12px;padding:12px 16px;cursor:pointer;
  background:var(--card2);color:var(--text);transition:transform .08s ease,background .15s ease
}
button:active,.btn:active{transform:scale(.98)}
.primary{background:linear-gradient(145deg,#4f9bff,#2f6fd0);color:#fff;box-shadow:0 8px 20px rgba(61,139,253,.28);width:100%}
.pick{display:block;text-align:center;-webkit-user-select:none;user-select:none}
.drop{
  display:block;margin-top:14px;border:1.5px dashed #2c3a52;border-radius:14px;padding:22px 16px;
  text-align:center;color:var(--muted);font-size:13px;transition:border-color .15s,background .15s;
  cursor:pointer
}
.drop.over{border-color:var(--accent);background:rgba(61,139,253,.07)}
.drop b{color:var(--text);font-weight:600}
/* Keeps the file input in the page (some in-app browsers ignore clicks on
   display:none inputs) while hiding it visually. */
.sr{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;
  clip:rect(0,0,0,0);white-space:nowrap;border:0;opacity:0}
.notice{
  border:1px solid rgba(255,107,107,.45);background:rgba(255,107,107,.08);border-radius:14px;
  padding:14px 16px;margin-bottom:16px;font-size:13px
}
.notice b{display:block;color:#ffb3b3;margin-bottom:4px}
.notice p{margin:0;color:var(--muted)}
.notice a{color:#9cc4ff}
#queue{margin-top:12px;display:flex;flex-direction:column;gap:10px}
.up{background:var(--card2);border-radius:12px;padding:11px 13px}
.up .top{display:flex;justify-content:space-between;gap:10px;font-size:13px}
.up .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.up .st{color:var(--muted);flex:none;font-variant-numeric:tabular-nums}
.bar{height:6px;border-radius:99px;background:#0e1521;margin-top:9px;overflow:hidden}
.bar > i{display:block;height:100%;width:0;border-radius:99px;background:linear-gradient(90deg,#3d8bfd,#63b3ff);transition:width .15s linear}
.bar.done > i{background:var(--green)}
.bar.err > i{background:var(--red)}
.rowhead{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}
.ghost{background:transparent;border:1px solid var(--line);padding:8px 12px;font-size:13px;color:var(--muted)}
ul.files{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:8px}
ul.files li{display:flex;align-items:center;gap:12px;background:var(--card2);border-radius:13px;padding:11px 13px}
.fi{min-width:0;flex:1}
.fi .nm{display:block;font-size:13.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fi .meta{display:block;color:var(--muted);font-size:11.5px;margin-top:2px}
.dl{flex:none;text-decoration:none;color:#0b0f17;background:var(--green);font-weight:700;font-size:12.5px;padding:8px 13px;border-radius:10px}
.del{flex:none;background:transparent;color:var(--muted);padding:8px;font-size:16px;line-height:1;border-radius:8px}
.del:active{color:var(--red)}
.empty{color:var(--muted);font-size:13px;text-align:center;padding:18px 0 8px}
footer{color:#5c6980;font-size:11.5px;text-align:center;margin-top:22px}
.badge{font-size:11px;color:var(--muted);background:var(--card2);border:1px solid var(--line);padding:3px 9px;border-radius:99px}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="mark">⇅</div>
    <div>
      <h1>FastTransfer</h1>
      <p class="sub"><span class="dot" id="dot"></span><span id="who">__NAME_HTML__</span></p>
    </div>
    <span class="badge" id="count" style="margin-left:auto"></span>
  </header>

  <div class="notice" id="offline" hidden>
    <b id="offline-title">Can't reach this computer</b>
    <p id="offline-text">Check that the phone is on the same Wi-Fi and that FastTransfer is still open on the computer.</p>
    <button class="ghost" id="retry" style="margin-top:10px">Try again</button>
  </div>

  <section class="card">
    <h2>Send files to this computer</h2>
    <p class="hint">They land in the shared folder on __NAME_HTML__.</p>
    <label class="primary pick" id="pick" for="file" style="margin-top:14px">Choose files</label>
    <label class="drop" id="drop" for="file">or <b>drop files here</b> · photos, videos, documents</label>
    <input type="file" id="file" multiple class="sr" aria-label="Choose files to send">
    <div id="queue"></div>
  </section>

  <section class="card">
    <div class="rowhead">
      <h2>Shared files</h2>
      <button class="ghost" id="refresh">Refresh</button>
    </div>
    <ul class="files" id="files"></ul>
    <div class="empty" id="empty" hidden>Nothing shared yet.</div>
  </section>

  <footer>FastTransfer __VERSION__ · direct transfer over your local network</footer>
</div>

<script>
"use strict";
const KEY = __KEY_JSON__;
const DEVICE = __NAME_JSON__;

const $ = (sel) => document.querySelector(sel);
const enc = encodeURIComponent;
const api = (path) => path + (path.includes("?") ? "&" : "?") + "k=" + enc(KEY);

function fmt(n) {
  n = Number(n) || 0;
  if (n < 1024) return n + " B";
  if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
  if (n < 1073741824) return (n / 1048576).toFixed(1) + " MB";
  return (n / 1073741824).toFixed(2) + " GB";
}
function when(ts) {
  const d = new Date(ts * 1000);
  const now = new Date();
  if (d.toDateString() === now.toDateString())
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}
function setOnline(online, title, text) {
  $("#dot").classList.toggle("off", !online);
  $("#who").textContent = online ? DEVICE : DEVICE + " · offline";
  const box = $("#offline");
  if (online) {
    box.hidden = true;
    return;
  }
  if (title) $("#offline-title").textContent = title;
  if (text) $("#offline-text").textContent = text;
  box.hidden = false;
}

let files = [];
let busy = 0;

async function refresh() {
  try {
    const res = await fetch(api("/api/list"), { cache: "no-store" });
    if (res.status === 403) {
      setOnline(false, "This link has expired",
        "The access code changed. Scan the QR code on the computer again to get a fresh link.");
      return;
    }
    if (!res.ok) throw new Error("HTTP " + res.status);
    const data = await res.json();
    files = Array.isArray(data.files) ? data.files : [];
    setOnline(true);
    renderFiles();
  } catch (err) {
    setOnline(false, "Can't reach this computer",
      "Check that the phone is on the same Wi-Fi as the computer and that FastTransfer is still open. " +
      "Guest Wi-Fi networks often block device-to-device traffic.");
  }
}

function renderFiles() {
  const list = $("#files");
  $("#empty").hidden = files.length > 0;
  $("#count").textContent = files.length ? files.length + (files.length === 1 ? " file" : " files") : "";
  list.innerHTML = "";
  for (const f of files) {
    const li = document.createElement("li");
    const info = document.createElement("div");
    info.className = "fi";
    const nm = document.createElement("span");
    nm.className = "nm";
    nm.textContent = f.name;
    nm.title = f.name;
    const meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = fmt(f.size) + " · " + when(f.mtime);
    info.append(nm, meta);

    const link = document.createElement("a");
    link.className = "dl";
    link.textContent = "Download";
    link.href = api("/download") + "&name=" + enc(f.name);
    link.setAttribute("download", f.name);

    const del = document.createElement("button");
    del.className = "del";
    del.textContent = "✕";
    del.title = "Delete from shared folder";
    del.dataset.name = f.name;

    li.append(info, link, del);
    list.appendChild(li);
  }
}

function addUploadRow(name, size) {
  const row = document.createElement("div");
  row.className = "up";
  row.innerHTML =
    '<div class="top"><span class="nm"></span><span class="st">0%</span></div>' +
    '<div class="bar"><i></i></div>';
  row.querySelector(".nm").textContent = name;
  row.querySelector(".nm").title = name;
  const bar = row.querySelector(".bar");
  const fill = row.querySelector(".bar > i");
  const st = row.querySelector(".st");
  $("#queue").appendChild(row);
  return { row, bar, fill, st, size };
}

function upload(file) {
  const ui = addUploadRow(file.name, file.size);
  busy++;
  const xhr = new XMLHttpRequest();
  xhr.open("POST", api("/upload?name=" + enc(file.name)));
  xhr.upload.onprogress = (e) => {
    if (!e.lengthComputable) return;
    const pct = Math.min(100, Math.round((e.loaded / e.total) * 100));
    ui.fill.style.width = pct + "%";
    ui.st.textContent = pct + "% · " + fmt(e.loaded);
  };
  xhr.onload = () => {
    busy--;
    if (xhr.status === 200) {
      ui.bar.classList.add("done");
      ui.fill.style.width = "100%";
      ui.st.textContent = "Done";
      setOnline(true);
      setTimeout(() => ui.row.remove(), 4000);
      refresh();
    } else {
      let msg = "Error " + xhr.status;
      try { msg = JSON.parse(xhr.responseText).error || msg; } catch (e) {}
      if (xhr.status === 403) msg = "Link expired — scan the QR code again";
      ui.bar.classList.add("err");
      ui.st.textContent = msg;
      ui.row.querySelector(".nm").title = msg;
    }
  };
  xhr.onerror = () => {
    busy--;
    ui.bar.classList.add("err");
    ui.st.textContent = "Connection lost";
    setOnline(false, "Upload interrupted",
      "The connection to the computer dropped. Check that both devices are on the same Wi-Fi " +
      "and that FastTransfer is still open, then try again.");
  };
  xhr.ontimeout = xhr.onerror;
  xhr.send(file);
}

function handleFiles(list) {
  if (!list || !list.length) return;
  for (const file of list) upload(file);
}

$("#file").addEventListener("change", (e) => {
  handleFiles(e.target.files);
  e.target.value = "";
});
$("#refresh").addEventListener("click", refresh);
$("#retry").addEventListener("click", refresh);

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !busy) refresh();
});

const drop = $("#drop");
["dragenter", "dragover"].forEach((name) =>
  drop.addEventListener(name, (e) => { e.preventDefault(); drop.classList.add("over"); })
);
["dragleave", "drop"].forEach((name) =>
  drop.addEventListener(name, (e) => { e.preventDefault(); drop.classList.remove("over"); })
);
drop.addEventListener("drop", (e) => handleFiles(e.dataTransfer.files));

$("#files").addEventListener("click", async (e) => {
  const btn = e.target.closest(".del");
  if (!btn) return;
  const name = btn.dataset.name;
  if (!confirm("Delete \"" + name + "\" from the shared folder?")) return;
  try {
    const res = await fetch(api("/file") + "&name=" + enc(name), { method: "DELETE" });
    if (!res.ok) throw new Error("HTTP " + res.status);
    refresh();
  } catch (err) {
    alert("Could not delete: " + err.message);
  }
});

refresh();
setInterval(() => { if (!busy) refresh(); }, 6000);
</script>
</body>
</html>
"""
