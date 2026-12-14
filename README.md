# V.I.N.C.E.N.T. MCP Server

Werkzeuge für lokale Sprachmodelle über das [Model Context Protocol](https://modelcontextprotocol.io): Dateien, Web-Suche, Browser, Gedächtnis, Trends und mehr. Für macOS und Linux.

Stammt aus [V.I.N.CENT](https://github.com/bagueDev/V.I.N.CENT), dort lief der Server zusammen mit dem Linux-Launcher. Hier ist er eigenständig.

> **Vorsicht:** Ein Modell mit diesen Tools kann Dateien ändern und löschen und auf das Internet zugreifen. Gib unter `allowed_base` nur einen Ordner frei, in dem nichts Wichtiges liegt.

## Start

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/playwright install chromium    # nur für Browser- und Scraping-Tools
cp config.example.json config.json        # Arbeitsordner eintragen (voller Pfad)
./venv/bin/python VINCENT_MCP.py
```

Der Server läuft dann auf `http://127.0.0.1:8000/mcp` und ist nur vom eigenen Rechner erreichbar.

## Unterschiede auf dem Mac

- `run_python` ist abgeschaltet: Die Sandbox braucht bubblewrap, das es nur unter Linux gibt.
