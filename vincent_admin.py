#!/usr/bin/env python3
"""V.I.N.C.E.N.T. Verwaltung: richtet den MCP-Server ein, startet und stoppt ihn.

Nur Standardbibliothek, damit sie auch läuft, bevor irgendein Paket installiert ist.
Aufruf: python3 vincent_admin.py  ->  http://localhost:8001
"""
import http.server
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from collections import deque

import tool_groups

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SERVER_SCRIPT = os.path.join(BASE_DIR, "VINCENT_MCP.py")
REQUIREMENTS = os.path.join(BASE_DIR, "requirements.txt")
TOOLS_PAGE = os.path.join(BASE_DIR, "tools.html")
DATA_DIR = os.environ.get("VINCENT_DATA_DIR") or BASE_DIR      # die Mac-App legt die Daten außerhalb ab
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
VENV_DIR = os.path.join(DATA_DIR, "venv")
VENV_PYTHON = os.path.join(VENV_DIR, "bin", "python")
ADMIN_PORT = int(os.environ.get("VINCENT_ADMIN_PORT", "8001"))
DEFAULT_MCP_PORT = 8000
DEFAULT_WORKSPACE = "~/VINCENT-Arbeitsordner"
MIN_PYTHON = (3, 10)
BROWSER_CACHE = os.path.expanduser(
    "~/Library/Caches/ms-playwright" if sys.platform == "darwin" else "~/.cache/ms-playwright")
CHECK_IMPORTS = "import mcp, uvicorn, starlette, chromadb, crawl4ai, playwright, bs4, ddgs, requests, httpx, pytrends, yt_dlp"

ACTIVITY_MARKER = "@@ACT-" + secrets.token_hex(8)   # so kann keine Tool-Ausgabe Einträge vortäuschen
lock = threading.RLock()
activity = {}                   # Nummer -> Tool-Aufruf, die letzten 60
activity_total = activity_failed = 0
log_lines = deque(maxlen=800)   # (Nummer, Text)
log_count = 0
server = None                   # laufender MCP-Server
server_port = None
server_settings = None          # Einstellungen beim Start, für den Hinweis "Neustart nötig"
task = None                     # laufende Einrichtung
task_name = ""
packages_ok = False


def note(text):
    global log_count
    with lock:
        log_count += 1
        log_lines.append((log_count, text.rstrip()[:2000]))


def record_activity(line):
    global activity_total, activity_failed
    try:
        event = json.loads(line[len(ACTIVITY_MARKER):])
        number = event["id"]
    except (ValueError, KeyError, TypeError):
        return
    with lock:
        if "tool" in event:
            activity[number] = dict(event, time=time.strftime("%H:%M:%S"), ok=None)
            activity_total += 1
            while len(activity) > 60:
                del activity[next(iter(activity))]
        elif number in activity:
            activity[number].update(event)
            activity_failed += not event.get("ok")


def read_output(proc):
    for line in proc.stdout:
        if line.startswith(ACTIVITY_MARKER):
            record_activity(line)
        else:
            note(line)


def check_packages():
    global packages_ok
    ok = False
    if os.path.exists(VENV_PYTHON):
        try:
            ok = subprocess.run([VENV_PYTHON, "-c", CHECK_IMPORTS], capture_output=True, timeout=180).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            pass
    packages_ok = ok


def browser_installed():
    try:
        return any(n.startswith("chromium-") for n in os.listdir(BROWSER_CACHE))
    except OSError:
        return False


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def port_in_use(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_process(cmd):
    """Eigene Prozessgruppe: so lassen sich auch Unterprozesse (Browser) sicher mit beenden."""
    proc = subprocess.Popen(cmd, cwd=DATA_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, start_new_session=True, text=True, errors="replace",
                            env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONUTF8="1",
                                     VINCENT_ACTIVITY=ACTIVITY_MARKER))
    threading.Thread(target=read_output, args=(proc,), daemon=True).start()
    return proc


def stop_process(proc):
    if proc is None:
        return
    for sig, wait in ((signal.SIGTERM, 8), (signal.SIGKILL, 3)):
        try:
            os.killpg(proc.pid, sig)     # auch wenn der Hauptprozess schon weg ist: Reste der Gruppe
        except (ProcessLookupError, PermissionError):
            break
        try:
            proc.wait(timeout=wait)
            if sig == signal.SIGTERM:
                time.sleep(0.5)
        except subprocess.TimeoutExpired:
            pass


def run_task(name, commands, done=None):
    """Befehle nacheinander im Hintergrund ausführen; es läuft immer nur eine Einrichtung."""
    global task_name
    with lock:
        if task_name:
            return "Es läuft schon eine Einrichtung: " + task_name
        task_name = name

    def work():
        global task, task_name
        ok = True
        note("=== " + name + " ===")
        try:
            for cmd in commands:
                with lock:
                    task = start_process(cmd)
                if task.wait() != 0:
                    ok = False
                    break
        except OSError as e:
            ok = False
            note("Fehler: " + str(e))
        if done:
            done()
        note("=== " + name + (" fertig ===" if ok else " fehlgeschlagen – Einzelheiten stehen darüber ==="))
        with lock:
            task, task_name = None, ""

    threading.Thread(target=work, daemon=True).start()
    return None


def install_packages():
    if sys.version_info < MIN_PYTHON:
        return "Python %d.%d oder neuer wird gebraucht, gefunden: %s" % (*MIN_PYTHON, sys.version.split()[0])
    if server is not None and server.poll() is None:
        return "Bitte zuerst den Server stoppen."
    # --clear: ein halbes oder verwaistes venv (Python wurde verschoben) neu anlegen
    commands = [] if os.path.exists(VENV_PYTHON) else [[sys.executable, "-m", "venv", "--clear", VENV_DIR]]
    commands.append([VENV_PYTHON, "-m", "pip", "install", "--disable-pip-version-check",
                     "--progress-bar", "off", "-r", REQUIREMENTS])
    return run_task("Pakete installieren", commands, check_packages)


def install_browser():
    if not packages_ok:
        return "Bitte zuerst die Pakete installieren."
    return run_task("Browser installieren", [[VENV_PYTHON, "-m", "playwright", "install", "chromium"]])


def save_settings(data):
    try:
        port = int(data.get("port"))
    except (TypeError, ValueError):
        return "Der Port muss eine Zahl sein."
    if not 1024 <= port <= 65535 or port == ADMIN_PORT:
        return "Bitte einen Port zwischen 1024 und 65535 wählen (nicht %d)." % ADMIN_PORT
    raw = str(data.get("workspace") or "").strip()
    path = os.path.realpath(os.path.expanduser(raw))
    if not raw or not os.path.isabs(os.path.expanduser(raw)):
        return "Bitte den vollen Pfad des Arbeitsordners angeben (beginnt mit / oder ~)."
    home = os.path.realpath(os.path.expanduser("~"))
    if os.path.commonpath([home, path]) == path:
        return "Der Arbeitsordner darf nicht dein Benutzerordner oder ein Ordner darüber sein."
    for own in (BASE_DIR, DATA_DIR):
        if os.path.commonpath([own, path]) in (own, path):
            return "Der Arbeitsordner darf nicht den Ordner des Servers enthalten oder darin liegen."
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        return "Speichern fehlgeschlagen: " + str(e)
    return update_config({"mcp_port": port, "allowed_base": path})     # der Server versteht kein "~"


def save_tools(data):
    groups = data.get("groups")
    keys = [g[0] for g in tool_groups.GROUPS]
    if not isinstance(groups, dict) or set(groups) != set(keys) or not all(isinstance(v, bool) for v in groups.values()):
        return "Ungültige Auswahl."
    return update_config({"disabled_groups": [k for k in keys if not groups[k]], "allow_npx": data.get("npx") is True})


def update_config(changes):
    try:
        cfg = load_config()
        cfg.update(changes)
        tmp = CONFIG_PATH + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # kann API-Schlüssel enthalten
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CONFIG_PATH)
    except OSError as e:
        return "Speichern fehlgeschlagen: " + str(e)
    note("Einstellungen gespeichert." + (" Sie gelten nach einem Neustart des Servers."
                                         if server is not None and server.poll() is None else ""))
    return None


def active_settings(cfg):
    return (cfg.get("mcp_port", DEFAULT_MCP_PORT), cfg.get("allowed_base"),
            sorted(tool_groups.disabled_groups(cfg)), tool_groups.npx_allowed(cfg))


def start_server():
    global server, server_port, server_settings, activity_total, activity_failed
    with lock:
        if server is not None and server.poll() is None:
            return "Der Server läuft schon."
        if task_name:
            return "Bitte warten, bis die Einrichtung fertig ist."
        if not packages_ok:
            return "Bitte zuerst die Pakete installieren."
        cfg = load_config()
        workspace = cfg.get("allowed_base")
        if not isinstance(workspace, str) or not os.path.isdir(workspace):
            return "Bitte zuerst einen Arbeitsordner speichern."
        port = cfg.get("mcp_port", DEFAULT_MCP_PORT)
        if port_in_use(port):
            return "Port %d ist belegt. Läuft der Server schon in einem Terminal?" % port
        stop_process(server)
        note("=== Server starten ===")
        activity.clear()
        activity_total = activity_failed = 0
        try:
            server = start_process([VENV_PYTHON, "-B", SERVER_SCRIPT])
        except OSError as e:
            return "Start fehlgeschlagen: " + str(e)
        server_port = port
        server_settings = active_settings(cfg)
    return None


def stop_server():
    global server
    with lock:
        if server is None:
            return None
        stop_process(server)
        server = None
        note("=== Server gestoppt ===")
    return None


def state(since):
    cfg = load_config()
    port = cfg.get("mcp_port", DEFAULT_MCP_PORT)
    proc = server
    alive = proc is not None and proc.poll() is None
    if alive:
        status = "running" if port_in_use(server_port) else "starting"
        port = server_port
    elif port_in_use(port):
        status = "external"
    else:
        status = "crashed" if proc is not None else "stopped"
    with lock:
        lines = [t for n, t in log_lines if n > since]
        count = log_count
        # offene Aufrufe eines beendeten Servers kommen nie zurück
        calls = [dict(a, ok=False, message="Server beendet") if a["ok"] is None and not alive else dict(a)
                 for a in reversed(activity.values())]
        totals = [activity_total, activity_failed]
    return {"activity": calls, "totals": totals, "restart": alive and active_settings(cfg) != server_settings, "status": status, "packages": packages_ok, "browser": browser_installed(), "task": task_name,
            "port": port, "url": "http://127.0.0.1:%d/mcp" % port,
            "groups": [{"key": k, "name": n, "info": i, "tools": t, "on": k not in tool_groups.disabled_groups(cfg)}
                       for k, n, i, t in tool_groups.GROUPS],
            "npx": tool_groups.npx_allowed(cfg),
            "workspace": cfg.get("allowed_base") or DEFAULT_WORKSPACE, "configured": bool(cfg.get("allowed_base")),
            "log": lines, "next": count}


PAGE = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V.I.N.C.E.N.T. Verwaltung</title>
<style>
:root{--bg:#0a0a0f;--panel:#111118;--card:#16161f;--line:#24243a;--text:#e8e8f0;--dim:#77779a;--accent:#ff6b35;--ok:#00e5a0;--warn:#f5c542}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font:13px/1.5 Menlo,Consolas,monospace;padding:20px}
main{max-width:1500px;margin:0 auto}
header{display:flex;gap:18px;align-items:center;flex-wrap:wrap;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px 20px}
h1{font:700 24px system-ui,sans-serif;color:var(--accent)}
.sub{color:var(--dim);letter-spacing:2px;font-size:10px}
.pill{display:flex;gap:8px;align-items:center;border:1px solid var(--line);border-radius:99px;padding:6px 14px}
.dot{width:10px;height:10px;border-radius:50%;background:var(--dim)}
.dot.running{background:var(--ok);box-shadow:0 0 8px var(--ok)}.dot.starting{background:var(--warn)}.dot.crashed,.dot.external{background:var(--accent)}
.address{display:flex;gap:8px;flex:1;min-width:300px}
input{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);font:inherit;padding:8px 10px}
button{background:#1c1c2a;border:1px solid var(--line);border-radius:8px;color:var(--text);font:inherit;font-weight:700;padding:8px 14px;cursor:pointer;white-space:nowrap}
button.go{background:var(--ok);color:#06120d;border-color:var(--ok)}
button.stop{background:var(--accent);color:#140802;border-color:var(--accent)}
button:disabled{opacity:.35;cursor:default}
#msg{color:var(--accent);min-height:20px;margin:6px 4px}
#restart{color:var(--warn)}
a.help{display:inline-block;margin-left:10px;letter-spacing:0;color:var(--text);text-decoration:none;border:1px solid var(--line);background:#1c1c2a;border-radius:8px;padding:3px 10px;font-weight:700}
a.help:hover{border-color:var(--ok)}
.board{display:grid;grid-template-columns:minmax(260px,.9fr) minmax(0,1.9fr) minmax(280px,1.1fr);gap:14px;align-items:start}
#calls{max-height:640px;overflow:auto}
.call summary{font-weight:400;padding:8px 10px;gap:7px}.call .body{font-size:11px;word-break:break-all;color:var(--dim)}
.call b{font-weight:700}.call .time{color:var(--dim);font-size:10px}
.call.run{border-left:3px solid var(--warn)}.call.ok{border-left:3px solid var(--ok)}.call.fail{border-left:3px solid var(--accent)}
.call .err{color:var(--accent)}
.column{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:12px;min-width:0}
.column>h2{display:flex;justify-content:space-between;font-size:11px;letter-spacing:2px;color:var(--dim);margin:2px 4px 10px}
.lanes{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
.lane{min-height:220px}.lane.over{border-color:var(--ok);border-style:dashed}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:10px}
summary{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:11px 12px;cursor:pointer;list-style:none;font-weight:700}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸";color:var(--dim)}details[open]>summary::before{content:"▾"}
summary .grow{flex:1}
.body{padding:0 12px 12px}
.card[draggable=true]{cursor:grab}.card.on{border-left:3px solid var(--ok)}.card.off{border-left:3px solid var(--dim)}
.badge{font-size:10px;font-weight:400;border:1px solid var(--line);border-radius:99px;padding:1px 8px;color:var(--dim)}
.badge.ok{color:var(--ok);border-color:#0d5c47}.badge.miss{color:var(--accent);border-color:#6b341f}.badge.warn{color:var(--warn);border-color:#66551f}
.info{color:var(--dim);font-size:11px;margin-bottom:8px}
.chips{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px}
.chips span{font-size:10px;background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:2px 6px}
.row{display:flex;gap:10px;align-items:center;margin-top:8px}.row .grow{flex:1}
label{display:block;color:var(--dim);font-size:10px;letter-spacing:1px;margin:8px 0 4px}
.npx{display:flex;gap:8px;font-size:11px;letter-spacing:0;color:var(--text);margin:0 0 10px}
.npx input{width:auto;accent-color:var(--ok)}
pre{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:12px;height:240px;overflow:auto;font-size:11px;white-space:pre-wrap;word-break:break-all}
#secLog{margin-top:14px;background:var(--panel)}
@media(max-width:1250px){.board{grid-template-columns:minmax(260px,1fr) minmax(0,2fr)}#activity{grid-column:1/-1}}
@media(max-width:900px){.board,.lanes{grid-template-columns:1fr}}
</style></head><body><main>
<header>
  <div><h1>V.I.N.C.E.N.T.</h1><div class="sub">MCP SERVER · VERWALTUNG</div></div>
  <div class="pill"><span class="dot" id="dot"></span><span id="statusText">…</span></div>
  <button class="go" id="btnStart">▶ Starten</button><button class="stop" id="btnStop">■ Stoppen</button>
  <div class="address"><input id="url" readonly aria-label="MCP-Adresse"><button id="btnCopy">Adresse kopieren</button></div>
</header>
<div id="msg"></div>

<div class="board">
  <div class="column">
    <h2><span>GRUNDLAGEN</span></h2>
    <details data-key="setup" open><summary><span class="grow">Einrichtung</span><span class="badge" id="sumSetup">…</span></summary><div class="body">
      <div class="row"><span class="grow">Pakete <span class="badge" id="pkg">…</span></span><button id="btnInstall">Installieren</button></div>
      <div class="row"><span class="grow">Browser <span class="badge" id="brw">…</span></span><button id="btnBrowser">Installieren</button></div>
      <div class="info" style="margin:10px 0 0">Braucht Internet. Pakete rund 1 GB, Browser rund 500 MB.</div>
    </div></details>
    <details data-key="settings" open><summary><span class="grow">Ordner und Port</span><span class="badge" id="sumSettings">…</span></summary><div class="body">
      <label for="workspace">ARBEITSORDNER</label><input id="workspace"><div class="row" id="pickRow" hidden><button id="btnPick">Ordner wählen…</button></div>
      <label for="port">PORT</label><input id="port" type="number">
      <div class="row"><button id="btnSave">Speichern</button></div>
      <div class="info" style="margin:10px 0 0">Hier dürfen die Datei-Tools lesen, schreiben und löschen. Wähle einen Ordner, in dem nichts Wichtiges liegt. Den Programmordner des Servers können sie nur lesen.</div>
    </div></details>
  </div>

  <div class="column">
    <h2><span>TOOLS · <span id="toolCount">…</span> <a class="help" href="/tools" target="_blank" rel="noopener">Alle Tools erklärt ↗</a></span><span id="restart" hidden>Neustart nötig, damit Änderungen gelten</span></h2>
    <div class="lanes">
      <div class="column lane" id="laneOn" data-on="1"><h2><span>✅ AKTIV</span><span id="countOn"></span></h2></div>
      <div class="column lane" id="laneOff" data-on=""><h2><span>⏸ AUS</span><span id="countOff"></span></h2></div>
    </div>
    <div class="info" style="margin:10px 4px 0">Karte aufklappen zeigt die Tools. Verschieben per Knopf oder mit der Maus. Ausgeschaltete Tools bekommt das Modell gar nicht angeboten.</div>
  </div>

  <div class="column" id="activity">
    <h2><span>⚡ AKTIVITÄT</span><span id="totals"></span></h2>
    <div id="calls"></div>
    <div class="info" id="noCalls" style="margin:0 4px">Noch keine Aufrufe. Sobald ein Modell ein Tool benutzt, erscheint es hier.</div>
  </div>
</div>

<details data-key="log" id="secLog" open><summary><span class="grow">Log</span><span class="badge" id="sumLog">…</span></summary><div class="body"><pre id="log"></pre></div></details>
</main>
<script>
const $ = id => document.getElementById(id);
let next = 0, filled = false, toolsShown = '', tools = null, callsShown = '';
const openCalls = new Set();
const STATUS = {stopped:'Gestoppt', starting:'Startet…', running:'Läuft', crashed:'Unerwartet beendet – siehe Log',
                external:'Port belegt: Ein anderer Server läuft bereits'};

// Aufgeklappte Karten merken
function remember(d) {
  const key = 'open:' + d.dataset.key, saved = localStorage.getItem(key);
  if (saved !== null) d.open = saved === '1';
  d.addEventListener('toggle', () => localStorage.setItem(key, d.open ? '1' : '0'));
}
document.querySelectorAll('details[data-key]').forEach(remember);

async function post(path, body) {
  $('msg').textContent = '';
  try {
    const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body || {})});
    const d = await r.json();
    if (!d.ok) $('msg').textContent = d.error;
    return d.ok;
  } catch (e) { $('msg').textContent = 'Die Verwaltung antwortet nicht.'; return false; }
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function badge(id, text, kind) { $(id).textContent = text; $(id).className = 'badge ' + kind; }

async function saveTools(key, on, npx) {
  const groups = {};
  tools.groups.forEach(g => groups[g.key] = g.key === key ? on : g.on);
  await post('/api/tools', {groups, npx: npx === undefined ? tools.npx : npx});
  toolsShown = '';
  update();
}
function card(g, d) {
  const box = el('details', 'card ' + (g.on ? 'on' : 'off'));
  box.dataset.key = 'g_' + g.key;
  box.draggable = true;
  box.addEventListener('dragstart', e => e.dataTransfer.setData('text/plain', g.key));
  const head = el('summary');
  head.append(el('span', 'grow', g.name), el('span', 'badge', g.tools.length + (g.tools.length === 1 ? ' Tool' : ' Tools')));
  if (g.key === 'browser' && !d.browser) head.append(el('span', 'badge miss', 'Browser fehlt'));
  if (g.key === 'shell' && g.on && d.npx) head.append(el('span', 'badge warn', 'npx an'));
  const body = el('div', 'body'), chips = el('div', 'chips');
  g.tools.forEach(t => chips.append(el('span', '', t)));
  body.append(el('div', 'info', g.info), chips);
  if (g.key === 'shell') {
    const label = el('label', 'npx'), check = el('input');
    check.type = 'checkbox'; check.checked = d.npx; check.disabled = !g.on;
    check.onchange = () => saveTools(null, null, check.checked);
    label.append(check, el('span', '', 'auch npx erlauben: lädt Code aus dem Netz und führt ihn aus, ohne Ordnersperre'));
    body.append(label);
  }
  const move = el('button', '', g.on ? 'Ausschalten →' : '← Einschalten');
  move.onclick = () => saveTools(g.key, !g.on);
  body.append(move);
  box.append(head, body);
  remember(box);
  return box;
}
function renderTools(d) {
  tools = d;
  const key = JSON.stringify([d.groups, d.npx, d.browser]);
  if (key === toolsShown) return;
  toolsShown = key;
  document.querySelectorAll('.card').forEach(c => c.remove());
  d.groups.forEach(g => $(g.on ? 'laneOn' : 'laneOff').append(card(g, d)));
  const count = on => d.groups.filter(g => g.on === on).reduce((n, g) => n + g.tools.length, 0);
  $('countOn').textContent = count(true); $('countOff').textContent = count(false);
  $('toolCount').textContent = count(true) + ' von ' + (count(true) + count(false)) + ' aktiv';
}
document.querySelectorAll('.lane').forEach(lane => {
  lane.addEventListener('dragover', e => { e.preventDefault(); lane.classList.add('over'); });
  lane.addEventListener('dragleave', e => { if (!lane.contains(e.relatedTarget)) lane.classList.remove('over'); });
  lane.addEventListener('drop', e => {
    e.preventDefault(); lane.classList.remove('over');
    const g = tools && tools.groups.find(g => g.key === e.dataTransfer.getData('text/plain'));
    if (g && g.on !== !!lane.dataset.on) saveTools(g.key, !g.on);
  });
});

function renderCalls(d) {
  $('totals').textContent = d.totals[0] ? d.totals[0] + ' Aufrufe' + (d.totals[1] ? ' · ' + d.totals[1] + ' Fehler' : '') : '';
  const key = JSON.stringify(d.activity);
  if (key === callsShown) return;
  callsShown = key;
  $('noCalls').hidden = d.activity.length > 0;
  $('calls').replaceChildren(...d.activity.map(a => {
    const state = a.ok === null ? 'run' : a.ok ? 'ok' : 'fail';
    const box = el('details', 'call ' + state), head = el('summary'), body = el('div', 'body');
    box.open = openCalls.has(a.id);
    box.addEventListener('toggle', () => box.open ? openCalls.add(a.id) : openCalls.delete(a.id));
    const took = a.ok === null ? 'läuft…' : a.ms === undefined ? '' : a.ms < 1000 ? a.ms + ' ms' : (a.ms / 1000).toFixed(1) + ' s';
    head.append(el('b', 'grow', a.tool), el('span', 'badge ' + {run:'warn', ok:'ok', fail:'miss'}[state], took || 'Fehler'), el('span', 'time', a.time));
    body.append(el('div', '', a.detail || '(ohne Angaben)'));
    if (a.message) body.append(el('div', 'err', a.message));
    box.append(head, body);
    return box;
  }));
}
async function refresh() {
  let d;
  try { d = await (await fetch('/api/state?since=' + next)).json(); }
  catch (e) { $('statusText').textContent = 'Verwaltung beendet'; $('dot').className = 'dot'; return; }
  const busy = !!d.task, up = d.status === 'running' || d.status === 'starting';
  $('dot').className = 'dot ' + d.status;
  $('statusText').textContent = busy ? d.task + '…' : STATUS[d.status];
  $('url').value = d.url;
  badge('pkg', d.packages ? 'installiert' : 'fehlen', d.packages ? 'ok' : 'miss');
  badge('brw', d.browser ? 'installiert' : 'fehlt', d.browser ? 'ok' : 'miss');
  if (busy) badge('sumSetup', 'läuft…', 'warn');
  else badge('sumSetup', d.packages && d.browser ? 'bereit' : 'unvollständig', d.packages && d.browser ? 'ok' : 'miss');
  badge('sumSettings', d.configured ? 'Port ' + d.port : 'bitte speichern', d.configured ? 'ok' : 'miss');
  badge('sumLog', d.status === 'crashed' ? 'Fehler' : 'Server: ' + STATUS[d.status].split(':')[0], d.status === 'crashed' ? 'miss' : '');
  if (d.status === 'crashed') $('secLog').open = true;
  $('restart').hidden = !d.restart;
  $('btnStart').disabled = busy || up || !d.packages || !d.configured || d.status === 'external';
  $('btnStop').disabled = !up;
  $('btnInstall').disabled = busy || up;
  $('btnBrowser').disabled = busy || !d.packages;
  renderTools(d);
  renderCalls(d);
  if (!filled) { $('workspace').value = d.workspace; $('port').value = d.port; filled = true; }
  if (d.log.length) {
    const log = $('log'), bottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
    log.textContent += d.log.join('\n') + '\n';
    if (log.textContent.length > 200000) log.textContent = log.textContent.slice(-150000);
    if (bottom) log.scrollTop = log.scrollHeight;
  }
  next = d.next;
}
let chain = Promise.resolve();   // Abfragen nacheinander, sonst erscheinen Log-Zeilen doppelt
function update() { chain = chain.then(refresh); return chain; }
async function act(path, body) { await post(path, body); update(); }
$('btnStart').onclick = () => act('/api/start');
$('btnStop').onclick = () => act('/api/stop');
$('btnInstall').onclick = () => act('/api/install');
$('btnBrowser').onclick = () => act('/api/browser');
$('btnSave').onclick = async () => {
  if (await post('/api/settings', {workspace: $('workspace').value, port: $('port').value})) filled = false;
  update();
};
// Nur in der Mac-App: der Ordner-Dialog des Systems
const picker = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.pickFolder;
if (picker) { $('pickRow').hidden = false; $('btnPick').onclick = () => picker.postMessage(''); }
function nativeFolderPicked(path) { $('workspace').value = path; }
$('btnCopy').onclick = () => { $('url').select(); navigator.clipboard.writeText($('url').value); };
update();
setInterval(update, 1000);
</script></body></html>
"""

ACTIONS = {"/api/start": lambda d: start_server(), "/api/stop": lambda d: stop_server(),
           "/api/install": lambda d: install_packages(), "/api/browser": lambda d: install_browser(),
           "/api/settings": save_settings, "/api/tools": save_tools}


class Handler(http.server.BaseHTTPRequestHandler):
    hosts = ("localhost:%d" % ADMIN_PORT, "127.0.0.1:%d" % ADMIN_PORT)

    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        # fremder Hostname (DNS-Rebinding) bekommt nichts zu sehen
        if self.headers.get("Host") not in self.hosts:
            return self.reply(403, {"ok": False, "error": "Zugriff verweigert"})
        path, _, query = self.path.partition("?")
        if path == "/":
            return self.reply(200, PAGE, "text/html")
        if path == "/tools":
            try:
                with open(TOOLS_PAGE, encoding="utf-8") as f:
                    return self.reply(200, f.read(), "text/html")
            except OSError:
                return self.reply(404, {"ok": False, "error": "tools.html fehlt"})
        if path == "/api/state":
            since = query.partition("since=")[2]
            return self.reply(200, state(int(since) if since.isdigit() else 0))
        self.reply(404, {"ok": False, "error": "Nicht gefunden"})

    def do_POST(self):
        # nur die eigene Seite darf etwas auslösen, keine andere Webseite im Browser
        origins = tuple("http://" + h for h in self.hosts)
        if (self.headers.get("Host") not in self.hosts or self.headers.get("Origin") not in origins
                or not self.headers.get("Content-Type", "").startswith("application/json")):
            return self.reply(403, {"ok": False, "error": "Zugriff verweigert"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}") if 0 <= length <= 65536 else None
        except ValueError:
            data = None
        action = ACTIONS.get(self.path)
        if action is None or not isinstance(data, dict):
            return self.reply(400, {"ok": False, "error": "Ungültige Anfrage"})
        error = action(data)
        self.reply(200, {"ok": not error, "error": error})


def watch_parent(pid):
    """Mac-App: stirbt das Fenster ohne Abschied, trotzdem alles beenden."""
    while os.getppid() == pid:
        time.sleep(1)
    os.kill(os.getpid(), signal.SIGTERM)


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    url = "http://localhost:%d" % ADMIN_PORT
    try:
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", ADMIN_PORT), Handler)
    except OSError:
        sys.exit("Port %d ist belegt – läuft die Verwaltung schon? (%s)" % (ADMIN_PORT, url))

    def interrupt(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    threading.Thread(target=check_packages, daemon=True).start()
    parent = os.environ.get("VINCENT_PARENT_PID", "")
    if parent.isdigit():
        threading.Thread(target=watch_parent, args=(int(parent),), daemon=True).start()
    print("V.I.N.C.E.N.T. Verwaltung  ->  %s\nCtrl+C beendet sie und den MCP-Server." % url)
    if not os.environ.get("VINCENT_NO_BROWSER"):
        threading.Timer(0.8, webbrowser.open, (url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        print("\nBeende…")
        stop_process(task)
        stop_server()
        httpd.server_close()


if __name__ == "__main__":
    main()
