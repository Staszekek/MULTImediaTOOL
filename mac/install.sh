#!/bin/bash
# MULTImediaTOOL - instalacja na Macu (Apple M1-M4 i Intel, macOS 11+).
# Uruchom w Terminalu:  bash <przeciągnij ten plik do okna Terminala>  i Enter.
# Instaluje: Homebrew (jeśli brak), Python 3.12, ffmpeg, deno, yt-dlp, biblioteki do transkrypcji,
# i tworzy aplikację MULTImediaTOOL na Biurku.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
echo "== MULTImediaTOOL: instaluję w $DIR"

# 1. Homebrew - menedżer programów na Maca
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
if ! command -v brew >/dev/null 2>&1; then
  echo "== Instaluję Homebrew (zapyta o hasło do Maca - przy wpisywaniu nic nie widać, to normalne)"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
BREW="$(brew --prefix)"

# 2. Python, ffmpeg (konwersja) i deno (potrzebny yt-dlp do części filmów)
echo "== Instaluję Python 3.12, ffmpeg i deno (kilka minut)"
brew install python@3.12 ffmpeg deno

# 3. yt-dlp jako samodzielny program z GitHuba - tylko ta wersja sama się aktualizuje (-U), a strony często się zmieniają
echo "== Pobieram yt-dlp"
mkdir -p tools
curl -fL --progress-bar -o tools/yt-dlp https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_macos
chmod +x tools/yt-dlp

# 4. biblioteki Pythona w osobnym środowisku (venv)
echo "== Instaluję biblioteki do transkrypcji (kilka minut)"
"$BREW/opt/python@3.12/bin/python3.12" -m venv venv
venv/bin/python -m pip install --quiet --upgrade pip
venv/bin/python -m pip install --quiet -r web/requirements.txt

# 5. aplikacja na Biurku: uruchamia serwer w tle i otwiera stronę w przeglądarce
APP="$HOME/Desktop/MULTImediaTOOL.app"
echo "== Tworzę aplikację: $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>MULTImediaTOOL</string>
  <key>CFBundleIdentifier</key><string>io.github.multimediatool</string>
  <key>CFBundleExecutable</key><string>MULTImediaTOOL</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
PLIST
# Aplikacje z Docka/Findera widzą tylko systemowy PATH, więc dopisujemy Homebrew (ffmpeg, deno) ręcznie.
cat > "$APP/Contents/MacOS/MULTImediaTOOL" <<LAUNCHER
#!/bin/bash
export PATH="$BREW/bin:\$PATH"
cd "$DIR"
nohup "$DIR/venv/bin/python" "$DIR/web/app.py" --app >/dev/null 2>&1 &
LAUNCHER
chmod +x "$APP/Contents/MacOS/MULTImediaTOOL"

# ikona z logo (kwadrat z białym tłem); jeśli coś pójdzie nie tak, aplikacja ma po prostu zwykłą ikonę
ICONSET="$(mktemp -d)/icon.iconset"
mkdir -p "$ICONSET"
if sips -Z 500 web/static/logo.png --out "$ICONSET/base.png" >/dev/null 2>&1 \
   && sips -p 512 512 --padColor FFFFFF "$ICONSET/base.png" --out "$ICONSET/icon_512x512.png" >/dev/null 2>&1; then
  rm "$ICONSET/base.png"
  for s in 16 32 128 256; do sips -z $s $s "$ICONSET/icon_512x512.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null 2>&1; done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/icon.icns" 2>/dev/null || true
fi
touch "$APP"

echo
echo "== Gotowe! Na Biurku jest aplikacja MULTImediaTOOL - kliknij ją dwa razy."
echo "   Możesz ją też przeciągnąć do Docka. Nie przenoś już folderu: $DIR"
open "$APP"
