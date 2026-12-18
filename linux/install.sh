#!/bin/bash
# MULTImediaTOOL - instalacja na Linuksie (Ubuntu, Debian, Mint, Fedora, Arch, openSUSE; x86_64 i ARM64).
# Uruchom w Terminalu w tym folderze:  bash install.sh
# Instaluje: Python, ffmpeg (menedżer pakietów systemu), yt-dlp i deno (do folderu tools), biblioteki do transkrypcji,
# i dodaje MULTImediaTOOL do menu aplikacji.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
echo "== MULTImediaTOOL: instaluję w $DIR"

# 1. Python, ffmpeg, curl, unzip - z menedżera pakietów (zapyta o hasło)
echo "== Instaluję Python, ffmpeg, curl i unzip (zapyta o hasło - przy wpisywaniu nic nie widać, to normalne)"
if command -v apt-get >/dev/null; then
  sudo apt-get update -q && sudo apt-get install -y python3 python3-venv python3-pip ffmpeg curl unzip
elif command -v dnf >/dev/null; then
  sudo dnf install -y python3 python3-pip curl unzip
  sudo dnf install -y ffmpeg || sudo dnf install -y ffmpeg-free  # Fedora bez RPM Fusion ma tylko ffmpeg-free
elif command -v pacman >/dev/null; then
  sudo pacman -S --needed --noconfirm python python-pip ffmpeg curl unzip
elif command -v zypper >/dev/null; then
  sudo zypper --non-interactive install python3 python3-pip ffmpeg curl unzip
else
  echo "!! Nie znam menedżera pakietów tego systemu. Zainstaluj ręcznie: python3 (z venv), ffmpeg, curl, unzip - i uruchom ten skrypt jeszcze raz."
  command -v python3 >/dev/null && command -v ffmpeg >/dev/null || exit 1
fi

# 2. yt-dlp jako samodzielny program z GitHuba (sam się aktualizuje, a strony często się zmieniają) i deno (yt-dlp potrzebuje go do części filmów)
mkdir -p tools
case "$(uname -m)" in
  x86_64)        YTDLP=yt-dlp_linux;         DENO=deno-x86_64-unknown-linux-gnu.zip ;;
  aarch64|arm64) YTDLP=yt-dlp_linux_aarch64; DENO=deno-aarch64-unknown-linux-gnu.zip ;;
  *) echo "!! Procesor $(uname -m) nie jest obsługiwany (tylko x86_64 i ARM64)."; exit 1 ;;
esac
echo "== Pobieram yt-dlp"
curl -fL --progress-bar -o tools/yt-dlp "https://github.com/yt-dlp/yt-dlp/releases/latest/download/$YTDLP"
chmod +x tools/yt-dlp
echo "== Pobieram deno"
curl -fL --progress-bar -o tools/deno.zip "https://github.com/denoland/deno/releases/latest/download/$DENO"
unzip -o -q tools/deno.zip -d tools && rm tools/deno.zip && chmod +x tools/deno

# 3. biblioteki Pythona w osobnym środowisku (venv); karta NVIDIA -> biblioteki CUDA (transkrypcja kilka razy szybciej)
echo "== Instaluję biblioteki do transkrypcji (kilka minut)"
python3 -m venv venv
venv/bin/python -m pip install --quiet --upgrade pip
venv/bin/python -m pip install --quiet -r web/requirements.txt
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  echo "== Wykryto kartę NVIDIA - instaluję biblioteki CUDA (ok. 1 GB)"
  venv/bin/python -m pip install --quiet nvidia-cublas-cu12 "nvidia-cudnn-cu12>=9,<10" || echo "!! Bez CUDA - transkrypcja pójdzie na procesorze"
fi

# 4. program uruchamiający: serwer w tle + strona w przeglądarce; LD_LIBRARY_PATH - żeby faster-whisper znalazł biblioteki CUDA z pip
cat > run.sh <<'RUN'
#!/bin/bash
cd "$(dirname "$0")"
NV="$(venv/bin/python -c 'import nvidia,glob;print(":".join(glob.glob(nvidia.__path__[0]+"/*/lib")))' 2>/dev/null || true)"
export LD_LIBRARY_PATH="$NV${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
nohup venv/bin/python web/app.py --app >/dev/null 2>&1 &
RUN
chmod +x run.sh

# 5. skrót w menu aplikacji (i na pulpicie, jeśli jest)
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS"
cat > "$APPS/multimediatool.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=MULTImediaTOOL
Comment=Pobieraj filmy i muzykę, zamieniaj na MP3, transkrybuj mowę na tekst
Exec="$DIR/run.sh"
Icon=$DIR/web/static/logo.png
Terminal=false
Categories=AudioVideo;Network;
DESKTOP
chmod +x "$APPS/multimediatool.desktop"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESK" ]; then
  cp "$APPS/multimediatool.desktop" "$DESK/" && chmod +x "$DESK/multimediatool.desktop"
  gio set "$DESK/multimediatool.desktop" metadata::trusted true 2>/dev/null || true  # GNOME: bez tego pyta "Zezwól na uruchamianie"
fi

echo
echo "== Gotowe! MULTImediaTOOL jest w menu aplikacji (i na pulpicie). Uruchamiam."
echo "   Nie przenoś już folderu: $DIR"
./run.sh
