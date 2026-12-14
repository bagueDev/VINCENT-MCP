# 🤖 V.I.N.C.E.N.T. Tool Suite

Alle 64 Tools des V.I.N.C.E.N.T. MCP Servers, sortiert wie die Gruppen in der Verwaltung.

## 📁 Dateien

- **read_file** — Liest den Inhalt einer lokalen Datei.
- **write_file** — Schreibt Inhalt in eine Datei oder erstellt eine neue.
- **append_to_file** — Fügt Inhalt am Ende einer Datei an.
- **patch_file** — Ersetzt einen Zeilenbereich in einer Datei.
- **list_directory** — Listet den Inhalt eines Verzeichnisses auf.
- **search_files** — Durchsucht Dateien nach einem generischen Pattern (grep-like).
- **grep** — Durchsucht Dateien nach einem Pattern mit Regex-Unterstützung.
- **get_file_info** — Gibt Informationen über eine Datei zurück (Größe, Datum etc.).
- **create_directory** — Erstellt ein neues Verzeichnis.
- **delete_file** — Löscht eine Datei oder ein leeres Verzeichnis.
- **scan_folder** — Scannt einen Ordner rekursiv nach Dateien mit bestimmten Erweiterungen.
- **create_diagram** — Generiert Mermaid-Diagramme (Architecture, Flowchart, etc.).

## 🔍 Websuche und Scraping

- **web_scrape** — Scrapt eine Seite und gibt sauberes Markdown zurück.
- **deep_scrape** — Crawlt rekursiv, um alle Seiten einer Website zu durchsuchen.
- **duckduckgo_search** — Allgemeine Websuche mit DuckDuckGo.
- **duckduckgo_images** — Bildsuche mit DuckDuckGo.
- **tavily_search** — Websuche mit Tavily (API-Schlüssel nötig).
- **tavily_news** — Aktuelle Nachrichten über Tavily (API-Schlüssel nötig).
- **tavily_deep_search** — Tiefe Websuche mit Tavily (API-Schlüssel nötig).

## 🌐 Browser

- **browser_open** — Öffnet eine URL im Browser.
- **browser_search_products** — Sucht Produkte auf Amazon.
- **structured_snapshot** — Holt eine strukturierte Liste aller interaktiven Elemente auf einer Seite.
- **browser_click** — Klickt auf ein Element mittels CSS-Selektor.
- **browser_type** — Gibt Text in ein Eingabefeld ein.
- **browser_navigate** — Navigiert zwischen Seiten (vor/zurück/URL).
- **auto_click** — Klickt auf Text mit Selbstheilungs-Fallback.
- **browser_screenshot** — Macht einen Screenshot der aktuellen Ansicht.
- **browser_new_tab** — Öffnet einen neuen Tab (optional mit URL).
- **browser_switch_tab** — Wechselt zu einem Tab anhand seines Index.
- **browser_close_tab** — Schließt einen Tab.
- **browser_list_tabs** — Listet alle offenen Tabs auf.
- **browser_wait_for** — Wartet auf das Erscheinen eines Elements (CSS-Selektor).
- **browser_wait_for_load** — Wartet, bis eine Seite vollständig geladen ist.

## 📈 Trends und Infos

- **youtube_trending** — Sucht nach aktuellen Trending YouTube-Videos.
- **github_trending** — Holt Trending-Repositories von GitHub.
- **hackernews_trending** — Holt Trending-Artikel von Hacker News.
- **google_trends** — Holt Google Trends für spezifische Keywords.
- **reddit_trending** — Sucht Reddit-Seiten per Websuche, nicht die aktuelle Rangliste.
- **weather** — Holt Wetterdaten für einen bestimmten Ort.
- **imdb_search** — Sucht Filme auf IMDB.
- **news_headlines** — Holt aktuelle Nachrichten zu einem Topic.

## 🧠 Gedächtnis und Skills

- **save_memory** — Speichert eine Information dauerhaft im Langzeitgedächtnis.
- **search_memory** — Sucht in gespeicherten Erinnerungen (ohne Projektdateien, dafür search_rag).
- **list_memory** — Listet Erinnerungen mit IDs; Projektdateien nur als Anzahl.
- **get_memory** — Liefert eine einzelne Erinnerung vollständig anhand ihrer ID.
- **delete_memory** — Löscht einen spezifischen Erinnerungseintrag.
- **purge_memory** — Löscht gezielt Erinnerungen oder Quarantäne-Einträge.
- **learn_skill** — Trainiert V.I.N.C.E.N.T. manuell auf einen Tool-Aufruf.
- **list_skills** — Listet alle selbstgelernten Skills auf.
- **use_skill** — Führt einen Skill bei exaktem Keyword oder exakter ID aus, sonst nennt es ähnliche.
- **delete_skill** — Löscht einen gelernten Skill unwiderruflich.
- **approve_skill** — Bestätigt einen Skill-Vorschlag und macht daraus einen Skill.
- **reject_skill** — Verwirft einen Skill-Vorschlag.
- **review_learned_patterns** — Zeigt Skill-Vorschläge, die auf Bestätigung warten.
- **review_quarantine** — Listet Erinnerungen in Quarantäne (Ablauf nach 30 Tagen).
- **show_tool_usage** — Zeigt Statistiken zur Tool-Nutzung.

## 🔬 Code und Projektanalyse

- **run_python** — Reine Berechnungen in einer Sandbox, ohne Netz und Dateien. Nur unter Linux mit bubblewrap.
- **analyze_code** — Findet Refactoring-Kandidaten in einer Python-Datei (statische Analyse, führt nichts aus).
- **analyze_project** — Analysiert die Struktur und Abhängigkeiten eines Projekts.
- **add_project_to_rag** — Lädt ein Projekt in den RAG-Index für semantische Suche.
- **search_rag** — Durchsucht die geladenen Projektdateien (semantische Suche).
- **clear_project_rag** — Löscht den Projekt-RAG-Index.

## ⚙️ Befehle ausführen

- **run_command** — Führt erlaubte Befehle ohne Shell aus: ls, cat, mkdir, ffmpeg. npx nur, wenn eingeschaltet. Anfangs abgeschaltet.

## ℹ️ Immer dabei

- **vincent_status** — Gibt den aktuellen Betriebszustand von V.I.N.C.E.N.T. zurück.
