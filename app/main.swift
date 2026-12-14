// Mac-Fenster für die V.I.N.C.E.N.T.-Verwaltung.
// Startet die Verwaltung (vincent_admin.py) als Unterprozess, zeigt ihre Oberfläche in einer
// WebView und sorgt dafür, dass beim Schließen wirklich alles beendet wird.
import AppKit
import WebKit

let fm = FileManager.default
let resources = Bundle.main.resourceURL!
// VINCENT_DATA_DIR lässt sich zum Testen von außen setzen
let dataDir = ProcessInfo.processInfo.environment["VINCENT_DATA_DIR"].map { URL(fileURLWithPath: $0) }
    ?? fm.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("VINCENT")
let logURL = dataDir.appendingPathComponent("app.log")

/// Freien Port wählen: 8001, falls frei (gleiche Adresse = gemerkte Ansicht), sonst irgendeinen.
func freePort() -> UInt16 {
    for wanted: UInt16 in [8001, 0] {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        defer { close(fd) }
        var yes: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, socklen_t(MemoryLayout<Int32>.size))
        var addr = sockaddr_in()
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = wanted.bigEndian
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let ok = withUnsafeMutablePointer(to: &addr) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { p in
                bind(fd, p, len) == 0 && getsockname(fd, p, &len) == 0
            }
        }
        if ok { return UInt16(bigEndian: addr.sin_port) }
    }
    return 8001
}

struct State: Decodable { let status: String; let task: String }

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate,
                         WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    let port = freePort()
    var base: URL { URL(string: "http://localhost:\(port)/")! }
    var window: NSWindow!
    var web: WKWebView!
    let admin = Process()
    var activity: NSObjectProtocol?
    var quitting = false

    func applicationDidFinishLaunching(_ note: Notification) {
        buildMenu()
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "pickFolder")
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.underPageBackgroundColor = NSColor(red: 0.04, green: 0.04, blue: 0.06, alpha: 1)

        let screen = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1280, height: 900)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: min(1280, screen.width), height: min(900, screen.height - 30)),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "V.I.N.C.E.N.T."
        window.appearance = NSAppearance(named: .darkAqua)
        window.contentView = web
        window.minSize = NSSize(width: min(1100, screen.width), height: 600)   // drei Spalten
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        startAdmin()
        waitForAdmin(tries: 200)
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.updateSleepLock() }
    }

    // MARK: Verwaltung als Unterprozess

    /// Das venv verweist auf das Python, mit dem es angelegt wurde. Die App kann verschoben werden,
    /// deshalb zeigt es auf einen Verweis im Datenordner, der bei jedem Start neu gesetzt wird.
    func linkPython() throws -> URL {
        let link = dataDir.appendingPathComponent("python")
        try fm.createDirectory(at: dataDir, withIntermediateDirectories: true)
        if (try? fm.destinationOfSymbolicLink(atPath: link.path)) != nil { try fm.removeItem(at: link) }
        try fm.createSymbolicLink(at: link, withDestinationURL: resources.appendingPathComponent("python"))
        return link
    }

    func startAdmin() {
        do {
            let python = try linkPython()
            fm.createFile(atPath: logURL.path, contents: nil)
            admin.executableURL = python.appendingPathComponent("bin/python3")
            // -B: keine .pyc ins App-Bündel schreiben (würde die Signatur brechen)
            admin.arguments = ["-B", "-s", "-u", resources.appendingPathComponent("vincent/vincent_admin.py").path]
            var env = ProcessInfo.processInfo.environment
            env["VINCENT_DATA_DIR"] = dataDir.path
            env["VINCENT_ADMIN_PORT"] = String(port)
            env["VINCENT_PARENT_PID"] = String(ProcessInfo.processInfo.processIdentifier)
            env["VINCENT_NO_BROWSER"] = "1"
            env["PYTHONUTF8"] = "1"
            // gilt auch für alle Unterprozesse: nichts ins App-Bündel schreiben, sonst bricht die Signatur
            env["PYTHONPYCACHEPREFIX"] = dataDir.appendingPathComponent("pycache").path
            admin.environment = env
            let log = try FileHandle(forWritingTo: logURL)
            admin.standardOutput = log
            admin.standardError = log
            admin.terminationHandler = { [weak self] _ in
                DispatchQueue.main.async {
                    guard let self = self, !self.quitting else { return }
                    self.fail("Die Verwaltung wurde unerwartet beendet.")
                }
            }
            try admin.run()
        } catch { fail("Die Verwaltung konnte nicht gestartet werden: \(error.localizedDescription)") }
    }

    func waitForAdmin(tries: Int) {
        fetchState { state in
            if state != nil {
                self.web.load(URLRequest(url: self.base))
            } else if tries > 0 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.waitForAdmin(tries: tries - 1) }
            } else {
                self.fail("Die Verwaltung antwortet nicht.")
            }
        }
    }

    func fail(_ text: String) {
        let alert = NSAlert()
        alert.messageText = text
        alert.informativeText = "Einzelheiten stehen in:\n\(logURL.path)"
        alert.addButton(withTitle: "Beenden")
        alert.runModal()
        quitting = true
        stopAdmin()
        exit(1)
    }

    func fetchState(_ done: @escaping (State?) -> Void) {
        var request = URLRequest(url: URL(string: "api/state?since=999999999", relativeTo: base)!)
        request.timeoutInterval = 3
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let state = data.flatMap { try? JSONDecoder().decode(State.self, from: $0) }
            DispatchQueue.main.async { done(state) }
        }.resume()
    }

    func serverActive(_ state: State) -> Bool { state.status == "running" || state.status == "starting" }

    // MARK: Ruhezustand verhindern, solange der Server oder eine Einrichtung läuft

    func updateSleepLock() {
        fetchState { state in
            guard let state = state else { return }
            if self.serverActive(state) || !state.task.isEmpty {
                if self.activity == nil {
                    self.activity = ProcessInfo.processInfo.beginActivity(
                        options: [.userInitiated, .idleSystemSleepDisabled],
                        reason: "MCP-Server aktiv")
                }
            } else if let activity = self.activity {
                ProcessInfo.processInfo.endActivity(activity)
                self.activity = nil
            }
        }
    }

    // MARK: Beenden

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if quitting || !admin.isRunning { return .terminateNow }
        quitting = true
        fetchState { state in
            var what: [String] = []
            if let state = state {
                if self.serverActive(state) { what.append("Der MCP-Server wird gestoppt, verbundene Modelle verlieren die Tools.") }
                if !state.task.isEmpty { what.append("„\(state.task)“ wird abgebrochen.") }
            } else {
                what.append("Die Verwaltung antwortet gerade nicht. Ein laufender Server wird gestoppt.")
            }
            if !what.isEmpty {
                let alert = NSAlert()
                alert.messageText = "V.I.N.C.E.N.T. beenden?"
                alert.informativeText = what.joined(separator: "\n")
                alert.addButton(withTitle: "Beenden")
                alert.addButton(withTitle: "Abbrechen")
                if alert.runModal() != .alertFirstButtonReturn {
                    self.quitting = false
                    NSApp.reply(toApplicationShouldTerminate: false)
                    return
                }
            }
            self.window.orderOut(nil)
            DispatchQueue.global().async {
                self.stopAdmin()
                DispatchQueue.main.async { NSApp.reply(toApplicationShouldTerminate: true) }
            }
        }
        return .terminateLater
    }

    /// SIGTERM: die Verwaltung beendet Server, Browser und Einrichtung selbst. Hängt sie, hart beenden.
    func stopAdmin() {
        guard admin.isRunning else { return }
        admin.terminate()
        for _ in 0..<250 where admin.isRunning { usleep(100_000) }
        if admin.isRunning { kill(admin.processIdentifier, SIGKILL) }
    }

    // MARK: Ordner-Dialog, Links, Meldungen, Export

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "pickFolder", message.frameInfo.request.url?.host == "localhost" else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.canChooseFiles = false
        panel.prompt = "Ordner übernehmen"
        panel.beginSheetModal(for: window) { result in
            guard result == .OK, let path = panel.url?.path,
                  let json = try? JSONSerialization.data(withJSONObject: [path]),
                  let array = String(data: json, encoding: .utf8) else { return }
            self.web.evaluateJavaScript("nativeFolderPicked(\(array)[0])")
        }
    }

    func isOwnPage(_ url: URL) -> Bool { url.host == "localhost" && url.port == Int(port) }

    // Die Tool-Erklärung öffnet im Browser: im App-Fenster gäbe es keinen Weg zurück
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { NSWorkspace.shared.open(url) }
        return nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.shouldPerformDownload { return decisionHandler(.download) }
        // ohne targetFrame: neues Fenster, das übernimmt die Methode darüber
        if action.targetFrame != nil, let url = action.request.url,
           ["http", "https"].contains(url.scheme ?? ""), !isOwnPage(url) {
            NSWorkspace.shared.open(url)
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { result in
            guard result == .OK, let url = panel.url else { return completionHandler(nil) }
            try? fm.removeItem(at: url)   // Überschreiben hat der Dialog schon bestätigt
            completionHandler(url)
        }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Abbrechen")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    // MARK: Menü (ohne Bearbeiten-Menü gäbe es kein Cmd+C / Cmd+V)

    func buildMenu() {
        let main = NSMenu()
        func submenu(_ title: String) -> NSMenu {
            let item = NSMenuItem()
            let menu = NSMenu(title: title)
            item.submenu = menu
            main.addItem(item)
            return menu
        }
        let app = submenu("V.I.N.C.E.N.T.")
        app.addItem(withTitle: "Über V.I.N.C.E.N.T.", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "Einstellungen und Log öffnen", action: #selector(openData), keyEquivalent: "").target = self
        app.addItem(.separator())
        app.addItem(withTitle: "V.I.N.C.E.N.T. beenden", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")

        let edit = submenu("Bearbeiten")
        edit.addItem(withTitle: "Widerrufen", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Ausschneiden", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Kopieren", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Einsetzen", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Alles auswählen", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")

        let view = submenu("Darstellung")
        view.addItem(withTitle: "Verwaltung", action: #selector(goHome), keyEquivalent: "1").target = self
        view.addItem(withTitle: "Neu laden", action: #selector(reload), keyEquivalent: "r").target = self

        let win = submenu("Fenster")
        win.addItem(withTitle: "Im Dock ablegen", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        win.addItem(withTitle: "Schließen", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        NSApp.mainMenu = main
    }

    @objc func openData() { NSWorkspace.shared.open(dataDir) }
    @objc func goHome() { web.load(URLRequest(url: base)) }
    @objc func reload() { web.reload() }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
