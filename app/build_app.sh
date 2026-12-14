#!/bin/sh
# Baut "VINCENT.app" und eine .dmg nach dist/.
# Braucht auf dem Bau-Rechner: Apple Silicon und die Command Line Tools (swiftc).
# Wer die App benutzt, braucht nichts davon.
set -eu
cd "$(dirname "$0")/.."
ROOT=$(pwd)
DIST="$ROOT/dist"
CACHE="$DIST/cache"
APP="$DIST/VINCENT.app"
RES="$APP/Contents/Resources"

# Eingebaute Versionen – zum Aktualisieren Tag UND Prüfsumme ändern
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.11.18%2B20261211-aarch64-apple-darwin-install_only_stripped.tar.gz"
PY_SHA="4b206adc9ae9d1e0cb8047e46321f441a1161f5aa894b9ec4a9aa2a48b7b120b"
VERSION="1.0.0"

fetch() {  # URL Prüfsumme Zieldatei
    [ -f "$3" ] || curl -fL --progress-bar -o "$3" "$1"
    if [ "$(shasum -a 256 "$3" | cut -d' ' -f1)" != "$2" ]; then
        rm -f "$3"
        echo "Fehler: Prüfsumme von $(basename "$3") stimmt nicht – Datei gelöscht." >&2
        exit 1
    fi
}

mkdir -p "$CACHE"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$RES/vincent"

echo "== Python laden und prüfen"
fetch "$PY_URL" "$PY_SHA" "$CACHE/python.tar.gz"
tar -xzf "$CACHE/python.tar.gz" -C "$RES"
# unnötige Teile von Python (ensurepip bleibt: das venv braucht pip)
for d in "$RES"/python/lib/python3.*/test "$RES"/python/lib/python3.*/idlelib "$RES"/python/lib/python3.*/tkinter \
         "$RES"/python/lib/python3.*/turtledemo "$RES"/python/lib/tcl* "$RES"/python/lib/tk* "$RES"/python/share; do
    rm -rf "$d"
done

echo "== V.I.N.C.E.N.T. $VERSION kopieren"
# einzeln aufgezählt: config.json und Gedächtnis dürfen nie in die App
cp VINCENT_MCP.py vincent_admin.py browser_subprocess.py code_analyzer.py code_guard.py command_guard.py \
   tool_groups.py requirements.txt tools.html LICENSE "$RES/vincent/"

echo "== Icon"
ICONSET="$CACHE/AppIcon.iconset"
rm -rf "$ICONSET" && mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
    sips -z $s $s app/icon-1024.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s * 2)) $((s * 2)) app/icon-1024.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$RES/AppIcon.icns"

echo "== Fenster übersetzen"
xcrun swiftc -O -target arm64-apple-macos12.0 app/main.swift -o "$APP/Contents/MacOS/VINCENT"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>V.I.N.C.E.N.T.</string>
  <key>CFBundleIdentifier</key><string>dev.bague.vincent</string>
  <key>CFBundleExecutable</key><string>VINCENT</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSRemovableVolumesUsageDescription</key><string>Arbeitsordner auf externen Laufwerken benutzen.</string>
  <key>NSDocumentsFolderUsageDescription</key><string>Arbeitsordner im Ordner Dokumente benutzen.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>Arbeitsordner im Ordner Downloads benutzen.</string>
</dict></plist>
PLIST

echo "== Signieren (ad hoc, ohne Apple-Entwicklerkonto)"
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "== DMG"
STAGE="$CACHE/dmg"
rm -rf "$STAGE" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
DMG="$DIST/VINCENT-$VERSION.dmg"
hdiutil create -quiet -volname "VINCENT" -srcfolder "$STAGE" -format UDZO -ov "$DMG"
rm -rf "$STAGE"
echo "Fertig: $APP"
echo "        $DMG"
