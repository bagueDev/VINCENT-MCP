"""Tool-Gruppen, die sich an- und abschalten lassen. Server und Verwaltung benutzen diese Liste.

Abgeschaltete Tools meldet der Server gar nicht erst an (config.json: "disabled_groups").
"""

# (Schlüssel, Name, Erklärung, Tools)
GROUPS = [
    ("files", "Dateien", "Lesen, Schreiben, Ändern und Löschen im Arbeitsordner, Diagramme",
     ["read_file", "write_file", "append_to_file", "patch_file", "list_directory", "search_files", "grep",
      "get_file_info", "create_directory", "delete_file", "scan_folder", "create_diagram"]),
    ("web", "Websuche und Scraping", "DuckDuckGo, Tavily, Seiten auslesen",
     ["web_scrape", "deep_scrape", "duckduckgo_search", "duckduckgo_images", "tavily_search", "tavily_news",
      "tavily_deep_search"]),
    ("browser", "Browser", "Seiten öffnen, klicken, tippen, Screenshots",
     ["browser_open", "browser_search_products", "structured_snapshot", "browser_click", "browser_type",
      "browser_navigate", "auto_click", "browser_screenshot", "browser_new_tab", "browser_switch_tab",
      "browser_close_tab", "browser_list_tabs", "browser_wait_for", "browser_wait_for_load"]),
    ("trends", "Trends und Infos", "YouTube, GitHub, Reddit, Wetter, Nachrichten und mehr",
     ["youtube_trending", "github_trending", "hackernews_trending", "google_trends", "reddit_trending",
      "weather", "imdb_search", "news_headlines"]),
    ("memory", "Gedächtnis und Skills", "Sich Dinge merken und gelernte Abläufe wiederverwenden",
     ["save_memory", "search_memory", "list_memory", "get_memory", "delete_memory", "purge_memory",
      "learn_skill", "list_skills", "use_skill", "delete_skill", "approve_skill", "reject_skill",
      "review_learned_patterns", "review_quarantine", "show_tool_usage"]),
    ("code", "Code und Projektanalyse", "Code untersuchen, Projekte durchsuchen; run_python nur unter Linux",
     ["run_python", "analyze_code", "analyze_project", "add_project_to_rag", "search_rag",
      "clear_project_rag"]),
    ("shell", "Befehle ausführen", "run_command: ls, cat, mkdir, ffmpeg",
     ["run_command"]),
]

DEFAULT_OFF = ["shell"]   # gilt, solange in config.json nichts anderes steht


def disabled_groups(cfg: dict) -> set:
    value = cfg.get("disabled_groups")
    return set(value) if isinstance(value, list) else set(DEFAULT_OFF)


def disabled_tools(cfg: dict) -> list:
    off = disabled_groups(cfg)
    return [name for key, _, _, tools in GROUPS if key in off for name in tools]


def npx_allowed(cfg: dict) -> bool:
    """npx lädt Code aus dem Netz und führt ihn aus: nur, wenn ausdrücklich eingeschaltet."""
    return cfg.get("allow_npx") is True
