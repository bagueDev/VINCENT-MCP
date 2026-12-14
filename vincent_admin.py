#!/usr/bin/env python3
"""V.I.N.C.E.N.T. Verwaltung: richtet den MCP-Server ein, startet und stoppt ihn.

Nur Standardbibliothek, damit sie auch läuft, bevor irgendein Paket installiert ist.
Aufruf: python3 vincent_admin.py  ->  http://localhost:8001
"""
import http.server
import json
import os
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
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
VENV_DIR = os.path.join(BASE_DIR, "venv")
VENV_PYTHON = os.path.join(VENV_DIR, "bin", "python")
ADMIN_PORT = int(os.environ.get("VINCENT_ADMIN_PORT", "8001"))
DEFAULT_MCP_PORT = 8000
DEFAULT_WORKSPACE = "~/VINCENT-Arbeitsordner"
MIN_PYTHON = (3, 10)
BROWSER_CACHE = os.path.expanduser(
    "~/Library/Caches/ms-playwright" if sys.platform == "darwin" else "~/.cache/ms-playwright")
CHECK_IMPORTS = "import mcp, uvicorn, starlette, chromadb, crawl4ai, playwright, bs4, ddgs, requests, httpx, pytrends"

lock = threading.RLock()
log_lines = deque(maxlen=800)   # (Nummer, Text)
log_count = 0
server = None                   # laufender MCP-Server
server_port = None
task = None                     # laufende Einrichtung
task_name = ""
packages_ok = False


def note(text):
    global log_count
    with lock:
        log_count += 1
        log_lines.append((log_count, text.rstrip()[:2000]))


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
    proc = subprocess.Popen(cmd, cwd=BASE_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, start_new_session=True, text=True, errors="replace",
                            env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONUTF8="1"))
    threading.Thread(target=lambda: [note(line) for line in proc.stdout], daemon=True).start()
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
    commands = [] if os.path.exists(VENV_PYTHON) else [[sys.executable, "-m", "venv", VENV_DIR]]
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
    if os.path.commonpath([BASE_DIR, path]) in (BASE_DIR, path):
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


def start_server():
    global server, server_port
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
        try:
            server = start_process([VENV_PYTHON, "-B", SERVER_SCRIPT])
        except OSError as e:
            return "Start fehlgeschlagen: " + str(e)
        server_port = port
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
    return {"status": status, "packages": packages_ok, "browser": browser_installed(), "task": task_name,
            "port": port, "url": "http://127.0.0.1:%d/mcp" % port,
            "groups": [{"key": k, "name": n, "info": i, "count": len(t), "on": k not in tool_groups.disabled_groups(cfg)}
                       for k, n, i, t in tool_groups.GROUPS],
            "npx": tool_groups.npx_allowed(cfg),
            "workspace": cfg.get("allowed_base") or DEFAULT_WORKSPACE, "configured": bool(cfg.get("allowed_base")),
            "log": lines, "next": count}


PAGE = r"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V.I.N.C.E.N.T. Verwaltung</title>
<style>
:root{--bg:#0a0a0f;--panel:#111118;--line:#1e1e2e;--text:#e8e8f0;--dim:#6b6b88;--accent:#ff6b35;--ok:#00e5a0}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font:14px/1.5 Menlo,Consolas,monospace;padding:40px 16px}
main{max-width:640px;margin:0 auto}
h1{font:700 28px system-ui,sans-serif;color:var(--accent)}
.sub{color:var(--dim);letter-spacing:2px;font-size:12px;margin-bottom:28px}
section{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px;margin-bottom:14px}
h2{font-size:12px;letter-spacing:2px;color:var(--dim);margin-bottom:14px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px}
.row .grow{flex:1;min-width:200px}
label{display:block;color:var(--dim);font-size:11px;letter-spacing:1px;margin:10px 0 4px}
input{width:100%;background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);font:inherit;padding:10px}
button{background:#1a1a26;border:1px solid var(--line);border-radius:8px;color:var(--text);font:inherit;font-weight:700;padding:10px 18px;cursor:pointer}
button.go{background:var(--ok);color:#06120d;border-color:var(--ok)}
button.stop{background:var(--accent);color:#140802;border-color:var(--accent)}
button:disabled{opacity:.35;cursor:default}
.dot{width:10px;height:10px;border-radius:50%;background:var(--dim);display:inline-block}
.dot.running{background:var(--ok)}.dot.starting{background:#f5c542}.dot.crashed,.dot.external{background:var(--accent)}
.ok{color:var(--ok)}.miss{color:var(--accent)}.hint{color:var(--dim);font-size:12px;margin-top:10px}
#msg{color:var(--accent);min-height:21px;margin-bottom:8px}
.tool{display:flex;gap:12px;align-items:flex-start;padding:8px 0;cursor:pointer;color:var(--text);font-size:14px;letter-spacing:0;margin:0}
.tool input{width:16px;height:16px;flex:none;margin-top:2px;accent-color:var(--ok)}
.tool small{display:block;color:var(--dim);font-size:11px}
.tool.sub-tool{margin-left:28px}
pre{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:12px;height:260px;overflow:auto;font-size:11px;white-space:pre-wrap;word-break:break-all}
</style></head><body><main>
<h1>V.I.N.C.E.N.T.</h1>
<div class="sub">MCP SERVER · VERWALTUNG</div>
<div id="msg"></div>

<section><h2>SERVER</h2>
  <div class="row" style="margin-top:0"><span class="dot" id="dot"></span><span class="grow" id="statusText">…</span></div>
  <div class="row"><button class="go" id="btnStart">▶ Starten</button><button class="stop" id="btnStop">■ Stoppen</button></div>
  <label>ADRESSE FÜR DIE MCP-EINSTELLUNG DEINES PROGRAMMS</label>
  <div class="row" style="margin-top:0"><input class="grow" id="url" readonly><button id="btnCopy">Kopieren</button></div>
</section>

<section><h2>EINRICHTUNG</h2>
  <div class="row" style="margin-top:0"><span class="grow">Pakete: <b id="pkg">…</b></span><button id="btnInstall">Installieren</button></div>
  <div class="row"><span class="grow">Browser (für Browser- und Scraping-Tools): <b id="brw">…</b></span><button id="btnBrowser">Installieren</button></div>
  <div class="hint">Braucht Internet. Pakete: rund 1 GB, Browser: rund 500 MB.</div>
</section>

<section><h2>EINSTELLUNGEN</h2>
  <label for="workspace" style="margin-top:0">ARBEITSORDNER (hier dürfen die Datei-Tools lesen, schreiben und löschen)</label>
  <input id="workspace">
  <label for="port">PORT</label>
  <input id="port" type="number">
  <div class="row"><button id="btnSave">Speichern</button></div>
  <div class="hint">Wähle einen Ordner, in dem nichts Wichtiges liegt. Den Programmordner des Servers können die Datei-Tools nur lesen.</div>
</section>

<section><h2>TOOLS</h2>
  <div id="tools"></div>
  <div class="hint">Abgeschaltete Tools bekommt das Modell gar nicht angeboten. Änderungen gelten nach einem Neustart des Servers.</div>
</section>

<section><h2>LOG</h2><pre id="log"></pre></section>
</main>
<script>
const $ = id => document.getElementById(id);
let next = 0, filled = false, toolsShown = '';
const STATUS = {stopped:'Gestoppt', starting:'Startet…', running:'Läuft', crashed:'Unerwartet beendet – siehe Log',
                external:'Port belegt: Ein anderer Server läuft bereits'};
async function post(path, body) {
  $('msg').textContent = '';
  try {
    const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body || {})});
    const d = await r.json();
    if (!d.ok) $('msg').textContent = d.error;
    return d.ok;
  } catch (e) { $('msg').textContent = 'Die Verwaltung antwortet nicht.'; return false; }
}
function toolRow(id, name, info, on) {
  const label = document.createElement('label'), box = document.createElement('input'), text = document.createElement('span'), small = document.createElement('small');
  label.className = 'tool'; box.type = 'checkbox'; box.id = id; box.checked = on;
  text.textContent = name; small.textContent = info; text.appendChild(small);
  label.append(box, text);
  box.onchange = saveTools;
  return label;
}
function renderTools(d) {
  const key = JSON.stringify([d.groups, d.npx]);
  if (key === toolsShown) return;
  toolsShown = key;
  $('tools').replaceChildren(...d.groups.map(g => toolRow('g_' + g.key, g.name + ' (' + g.count + ')', g.info, g.on)));
  const npx = toolRow('npx', 'auch npx erlauben (hyperframes, skills)', 'Lädt Code aus dem Netz und führt ihn aus. Keine Ordnersperre gilt dafür.', d.npx);
  npx.classList.add('sub-tool');
  $('tools').appendChild(npx);
  $('npx').disabled = !d.groups.find(g => g.key === 'shell').on;
}
async function saveTools() {
  const groups = {};
  document.querySelectorAll('#tools input[id^="g_"]').forEach(b => groups[b.id.slice(2)] = b.checked);
  const ok = await post('/api/tools', {groups, npx: $('npx').checked});
  if (!ok) toolsShown = '';
  update();
}
async function refresh() {
  let d;
  try { d = await (await fetch('/api/state?since=' + next)).json(); }
  catch (e) { $('statusText').textContent = 'Verwaltung beendet'; $('dot').className = 'dot'; return; }
  const busy = !!d.task, up = d.status === 'running' || d.status === 'starting';
  $('dot').className = 'dot ' + d.status;
  $('statusText').textContent = busy ? d.task + '…' : STATUS[d.status];
  $('url').value = d.url;
  $('pkg').textContent = d.packages ? 'installiert' : 'fehlen'; $('pkg').className = d.packages ? 'ok' : 'miss';
  $('brw').textContent = d.browser ? 'installiert' : 'fehlt'; $('brw').className = d.browser ? 'ok' : 'miss';
  $('btnStart').disabled = busy || up || !d.packages || !d.configured || d.status === 'external';
  $('btnStop').disabled = !up;
  $('btnInstall').disabled = busy || up;
  $('btnBrowser').disabled = busy || !d.packages;
  renderTools(d);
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
$('btnCopy').onclick = () => { $('url').select(); navigator.clipboard.writeText($('url').value); };
update();
setInterval(update, 1500);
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


def main():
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
