<p align="center"><img src="app/icon-1024.png" width="160" alt="V.I.N.C.E.N.T. App-Icon"></p>

# V.I.N.C.E.N.T. MCP Server

Werkzeuge für lokale Sprachmodelle über das [Model Context Protocol](https://modelcontextprotocol.io): Dateien, Web-Suche, Browser, Gedächtnis, Trends und mehr. Für macOS und Linux.

![Verwaltung: Status, Tool-Gruppen als Kanban-Tafel und Live-Aktivität](screenshots/verwaltung.png)

Stammt aus [V.I.N.CENT](https://github.com/bagueDev/V.I.N.CENT), dort lief der Server zusammen mit dem Linux-Launcher. Hier ist er eigenständig.

> **Vorsicht:** Ein Modell mit diesen Tools kann Dateien ändern und löschen und auf das Internet zugreifen. Gib unter `allowed_base` nur einen Ordner frei, in dem nichts Wichtiges liegt.

Alle Tools: [TOOLS.md](TOOLS.md), als formatierte Seite auch in `tools.html` (nach dem Klonen im Browser öffnen). Getestet ist diese Fassung bisher nur auf dem Mac (Apple Silicon).

**Du hattest den Server aus V.I.N.CENT?** Kopiere `config.json` und den Ordner `.chroma` (Gedächtnis und Skills) hierher.

## Als Mac-App (Apple Silicon)

Eigenes Fenster statt Terminal und Browser, Python ist eingebaut.

**[Download: VINCENT-1.0.0.dmg](https://github.com/bagueDev/VINCENT-MCP/releases/latest)** öffnen und die App in den Programme-Ordner ziehen.

Oder selbst bauen (braucht die Command Line Tools):

```bash
./app/build_app.sh
```

Die DMG liegt danach in `dist/`.

- **Erster Start:** Die App ist nicht von Apple notarisiert. macOS blockiert sie zunächst; freigeben unter Systemeinstellungen → Datenschutz & Sicherheit → „Dennoch öffnen“.
- **Einrichtung:** Pakete (rund 1 GB) und Tool-Browser (rund 500 MB) in der App per Knopf laden.
- **Daten:** Einstellungen, Gedächtnis, Skills und Pakete liegen in `~/Library/Application Support/VINCENT`. Die Datei-Tools kommen dort nicht hin.
- **Beenden:** Fenster schließen stoppt auch den MCP-Server.

## Start mit Oberfläche

```bash
python3 vincent_admin.py
```

Die Verwaltung öffnet sich im Browser (`http://localhost:8001`) und braucht nur Python 3.10 oder neuer. Dort:

1. **Pakete installieren** (einmalig, rund 1 GB). Für Browser- und Scraping-Tools zusätzlich **Browser installieren** (rund 500 MB).
2. **Arbeitsordner** speichern.
3. Unter **Tools** an- und abschalten, was das Modell benutzen darf. „Befehle ausführen“ ist anfangs aus, `npx` muss zusätzlich erlaubt werden.
4. **Starten** und die angezeigte Adresse in deinem Programm als MCP-Server eintragen.

Ctrl+C im Terminal beendet Verwaltung und Server.

## Start ohne Oberfläche

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/playwright install chromium    # nur für Browser- und Scraping-Tools
cp config.example.json config.json        # Arbeitsordner eintragen (voller Pfad)
./venv/bin/python VINCENT_MCP.py
```

Der Server läuft dann auf `http://127.0.0.1:8000/mcp` und ist nur vom eigenen Rechner erreichbar.

Ohne Oberfläche steuern `"disabled_groups"` und `"allow_npx"` in `config.json` die Tools (Namen der Gruppen in `tool_groups.py`).

Den Programmordner des Servers können die Tools lesen, aber nicht beschreiben. Das ist ein Schutz gegen Fehler des Modells, keine vollständige Sandbox: `run_command` erlaubt auf Wunsch `npx skills`, und das führt Code aus dem Netz aus, den keine Pfadprüfung einschränkt.

## Unterschiede auf dem Mac

- `run_python` ist abgeschaltet: Die Sandbox braucht bubblewrap, das es nur unter Linux gibt.
