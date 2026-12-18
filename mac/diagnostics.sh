#!/bin/bash
# MULTImediaTOOL - diagnostyka na Macu. Zbiera w jeden plik wszystko, czego autor potrzebuje, gdy coś nie działa.
# Uruchom w Terminalu:  bash <przeciągnij ten plik do okna Terminala>  i Enter. Nic nie zmienia, tylko czyta.
DIR="$(cd "$(dirname "$0")" && pwd)"
OUT="$HOME/Desktop/MULTImediaTOOL-diagnostics.txt"
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
{
  echo "== System";        sw_vers; uname -m; sysctl -n machdep.cpu.brand_string 2>/dev/null
  echo "== Folder";        echo "$DIR"; ls "$DIR"
  echo "== Python (venv)"; "$DIR/venv/bin/python" --version 2>&1 || echo "BRAK venv - instalacja nie doszła do końca"
  "$DIR/venv/bin/python" -c "import flask, mutagen, faster_whisper; print('biblioteki OK')" 2>&1 | tail -1
  echo "== ffmpeg";        ffmpeg -version 2>&1 | head -1 || echo "BRAK ffmpeg"
  echo "== deno";          deno --version 2>&1 | head -1 || echo "BRAK deno"
  echo "== yt-dlp";        "$DIR/tools/yt-dlp" --version 2>&1 || echo "BRAK yt-dlp"
  echo "== Aplikacja";     ls -d "$HOME/Desktop/MULTImediaTOOL.app" 2>&1
  echo "== Czy program działa (port 8000-8010)"
  for p in $(seq 8000 8010); do v=$(curl -s -m 2 "http://127.0.0.1:$p/api/version") && [ -n "$v" ] && echo "$p: $v"; done
  echo "== log.txt (ostatnie 80 linii)"; tail -n 80 "$DIR/log.txt" 2>&1
} > "$OUT" 2>&1
echo "Gotowe. Na Biurku jest plik MULTImediaTOOL-diagnostics.txt - wyślij go autorowi."
open -R "$OUT"
