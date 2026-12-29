<p align="center"><img src="web/static/logo.svg" width="110" alt="MULTImediaTOOL logo"></p>

<h1 align="center">MULTImediaTOOL</h1>

<p align="center"><b>Download videos and music, convert to MP3, transcribe recordings to text.</b><br>
A free, open source app for Windows and Mac – no ads, no accounts, everything stays on your computer.</p>

<p align="center">
  <a href="https://staszekek.github.io/MULTImediaTOOL/en/"><b>🌐 Website</b></a> ·
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases/latest"><b>⬇ Download</b></a> ·
  <a href="https://buymeacoffee.com/sts_it"><b>☕ Buy me a coffee</b></a>
</p>

<p align="center">
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases/latest"><img src="https://img.shields.io/github/v/release/Staszekek/MULTImediaTOOL?label=version&color=b0102c" alt="version"></a>
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases"><img src="https://img.shields.io/github/downloads/Staszekek/MULTImediaTOOL/total?label=downloads&color=b0102c" alt="downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Staszekek/MULTImediaTOOL?label=license" alt="GPL v3 license"></a>
  <a href="https://buymeacoffee.com/sts_it"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>
</p>

<p align="center"><b>English</b> · <a href="README.pl.md">Polski</a></p>

<p align="center"><img src="docs/screenshot.webp" width="560" alt="MULTImediaTOOL window"></p>

## What it does
A desktop app for Windows (plus a web page you can run on a home server) that:
- downloads videos from hundreds of websites (MP4: 720p / 1080p / best),
- downloads music as MP3 in the best quality with even loudness, with album art, tags and lyrics (LRCLIB)
  (music sites, podcasts; on Mac you can pick MP3 or M4A),
- turns playlists and albums from music services into MP3 files (finds each song online, with album art; 3 songs at a time),
- finds songs by title alone (no link needed, several at once – one per line) and shows the covers it found before downloading,
- splits compilations (full albums, mixes with chapters) into separate tracks,
- keeps official subtitles in MP4 files,
- downloads just a part of a recording, several links at once; tasks can be cancelled,
- keeps no history on disk; files carry the title, author, date and cover, but not the link they came from,
- library with a player, album covers, search, sorting, size stats and cleanup of old files; save folders can be changed in the app; drag files onto the window to add, convert or transcribe them,
- runs two tasks at a time (transcription always one at a time) and tells you when a new version is out,
- closing the window during a download hides the app in the system tray – the download keeps going,
- browser extension: a "Download MP4" button on every video (the `extension` folder, instructions inside),
- phone access: turn it on in Settings, scan the QR code with your phone (same Wi-Fi) and use the whole app there,
- light / dark mode, file name order, loudness normalization on/off and 12 languages (English, Polish, German, Spanish, French, Italian, Portuguese, Ukrainian, Czech, Dutch, Turkish, Japanese) in Settings,
- keyboard shortcuts: Ctrl+V anywhere pastes and starts, Ctrl+F searches the library, Esc cancels,
- transcribes recordings to text (Whisper; several times faster on an NVIDIA, AMD or Intel Arc graphics card than on the CPU).

Private and 18+ content: log in with Firefox and turn on
"Use your Firefox login" in the app (Chrome/Edge encrypt their logins so they can't be read).

## Install (Windows)
Download `MULTImediaTOOL-Setup-<version>.exe` from **Releases** and run it.
The same file updates an older version.
On first start Windows may show "Windows protected your PC":
click "More info" → "Run anyway" (the installer isn't code-signed).

Mac: `MULTImediaTOOL-mac.zip` from Releases, instructions inside (`README.txt`, currently in Polish).
Linux: `MULTImediaTOOL-linux.zip` from Releases – unpack, then run `bash install.sh` in a terminal (Ubuntu, Debian, Mint, Fedora, Arch, openSUSE).
The package is small (about 100 kB) because it's just the app – the installer fetches Python, ffmpeg and libraries on the Mac
(needs internet, a few minutes). If something doesn't work, `diagnostics.sh` collects everything into one file.

Android: `MULTImediaTOOL-android-<version>.apk` from Releases (Android 11 or newer, 64-bit ARM). Open it and allow installing from this source. Videos show up in the gallery. No transcription.

## For developers
```
web/            the app: app.py (server + window), index.html (UI), static/ (i18n.js, logo)
transcription/  transcribe.py – speech to text (faster-whisper, whisper.cpp)
extension/      browser extension ("Load unpacked")
mac/            install.sh and diagnostics.sh for macOS
docs/           GitHub Pages site; docs/_i18n/ = templates + translations, generate.py builds the pages
build.py        builds the installer and packages into dist/
android/        the Android app (build steps in android/README.md)
tools/          yt-dlp.exe, deno.exe (not in git)   ffmpeg-*/  whisper-vulkan/  (not in git)
```
- `web/app.py` – server (Flask) and app window (`--app`, pywebview); `web/index.html` – the UI, written in Polish.
- `transcription/transcribe.py` – transcription.
- `python web/test_app.py` – tests.
- `python web/app.py` – web page for phones/other computers on your network (port 8000; set the `MMT_PASSWORD` environment variable, without it the page works only on this computer).
- `python build.py` – builds the installer, the ZIP package and the Mac package into `dist/`
  (needs Python 3.14 – `py -3.14`, since that's what goes into the package – plus Inno Setup and `ffmpeg-*/bin`, `tools/yt-dlp.exe`, `deno.exe` and `whisper-vulkan/` on disk – they're not in the repository).
- `whisper-vulkan/` – whisper.cpp with Vulkan (transcription on AMD/Intel cards). Building it (Vulkan SDK, CMake, VS Build Tools):
  ```
  git clone --depth 1 --branch v1.9.6 https://github.com/ggml-org/whisper.cpp whisper-src
  cmake -S whisper-src -B whisper-src/build -A x64 -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON -DWHISPER_BUILD_TESTS=OFF -DWHISPER_SDL2=OFF
  cmake --build whisper-src/build --config Release -j 8
  ```
  then copy `whisper-cli.exe` and all `*.dll` from `whisper-src/build/bin/Release`, plus `whisper-src/LICENSE` as `LICENSE.txt`, into `whisper-vulkan/`.
- Version number: only `VERSION` in `web/app.py`.
- Translations (12 languages, the same ones transcription supports):
  - app: `web/static/i18n.js` – Polish text → translation for each language; every new UI text needs a key in all 11 languages (the Japanese page is the quickest check for leftovers),
  - tray menu and notifications: `SYS_TEXT` in `web/app.py` (system language),
  - installer: `[Languages]` and `CustomMessages` in `build.py`,
  - extension: `extension/_locales/<code>/messages.json` (Portuguese must be `pt_BR`).
- Website (`docs/`, GitHub Pages): edit `docs/_i18n/en.html` / `pl.html` and the `<code>.txt` files (numbered sentences), then run `python docs/_i18n/generate.py` – it rebuilds all 12 pages and stops if a sentence is missing.
- Download stats: `docs/stats.html` (public GitHub counters, not linked from the site).
- Release: bump `VERSION` → `python web/test_app.py` → `python build.py` → zip `extension` → commit → `gh release create vX` with the Setup `.exe`, `MULTImediaTOOL-mac.zip`, `MULTImediaTOOL-linux.zip`, `MULTImediaTOOL-extension.zip` and the Android `.apk`. Security changes go to `SECURITY.md`.

## Responsible use
The app is a tool – you're responsible for what you download.
Only download content you have the rights to: your own recordings, freely licensed material,
or copies for personal use within the law of your country.
Don't share other people's copyrighted works.
Many websites don't allow downloading in their terms – check the rules of the sites you use.
The app does not break DRM protection: DRM-protected content will not be downloaded.
MULTImediaTOOL is not affiliated with any website or service, and all trademarks belong to their owners.

## Security
The app blocks other websites (they can't control it or read your files), checks every file path
and ships an up-to-date Python. Details, fix history and how to report a vulnerability: [SECURITY.md](SECURITY.md) (in Polish).

## License
MULTImediaTOOL © 2026, licensed under the [GNU GPL v3](LICENSE) – you may use, change
and share the app, including modified versions, as long as you share the code under the same license.
The app comes with no warranty.
Licenses of the programs and libraries it uses (FFmpeg, yt-dlp, Deno, Python and others): [THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt).
