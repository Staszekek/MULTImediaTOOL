<p align="center"><img src="web/static/logo.svg" width="110" alt="MULTImediaTOOL logo"></p>

<h1 align="center">MULTImediaTOOL</h1>

<p align="center"><b>Pobieraj filmy i muzykę, zamieniaj na MP3, spisuj nagrania na tekst.</b><br>
Darmowy program open source na Windows i Maca – bez reklam, bez kont, wszystko na Twoim komputerze.</p>

<p align="center">
  <a href="https://staszekek.github.io/MULTImediaTOOL/"><b>🌐 Strona programu</b></a> ·
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases/latest"><b>⬇ Pobierz</b></a> ·
  <a href="https://buymeacoffee.com/sts_it"><b>☕ Postaw kawę</b></a>
</p>

<p align="center">
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases/latest"><img src="https://img.shields.io/github/v/release/Staszekek/MULTImediaTOOL?label=wersja&color=b0102c" alt="wersja"></a>
  <a href="https://github.com/Staszekek/MULTImediaTOOL/releases"><img src="https://img.shields.io/github/downloads/Staszekek/MULTImediaTOOL/total?label=pobrania&color=b0102c" alt="pobrania"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Staszekek/MULTImediaTOOL?label=licencja" alt="licencja GPL v3"></a>
  <a href="https://buymeacoffee.com/sts_it"><img src="https://img.shields.io/badge/Buy%20Me%20a%20Coffee-wesprzyj-FFDD00?logo=buymeacoffee&logoColor=black" alt="Buy Me a Coffee"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>Polski</b></p>

<p align="center"><img src="docs/screenshot.webp" width="560" alt="Okno programu MULTImediaTOOL"></p>

## Co potrafi
Program na Windows (oraz strona do uruchomienia na serwerze domowym), który:
- pobiera filmy z setek stron internetowych (MP4: 720p / 1080p / najlepsza),
- pobiera muzykę jako MP3 w najlepszej jakości i równej głośności, z okładką, tagami i tekstem piosenki (LRCLIB)
  (strony z muzyką, podcasty; na Macu do wyboru MP3 albo M4A),
- zamienia playlisty i albumy z serwisów muzycznych na pliki MP3 (wyszukuje każdy utwór w internecie, z okładką; 3 utwory naraz),
- szuka piosenek po samym tytule (bez linku, kilka naraz – każdy w nowej linii) i przed pobraniem pokazuje znalezione okładki,
- dzieli składanki (pełne albumy, mixy z rozdziałami) na osobne utwory,
- zachowuje oficjalne napisy PL/EN w pliku MP4,
- pobiera tylko fragment nagrania, kilka linków naraz; zadania można anulować,
- nie zapisuje historii na dysku; w plikach zostaje tytuł, autor, data i okładka, ale nie link, z którego pochodzą,
- biblioteka z odtwarzaczem, okładkami płyt, wyszukiwaniem, sortowaniem, rozmiarem plików i czyszczeniem starych; foldery zapisu do ustawienia w programie; pliki można przeciągnąć na okno, żeby dodać, zamienić na MP3 albo przepisać na tekst,
- dwa zadania naraz (transkrypcja zawsze pojedynczo); program sam powie, gdy wyjdzie nowa wersja,
- zamknięcie okna w trakcie pobierania chowa program przy zegarku – pobieranie trwa dalej,
- rozszerzenie do przeglądarki: przycisk "Pobierz MP4" na każdym filmie (folder `extension`, instrukcja w środku),
- dostęp z telefonu: włącz w Ustawieniach, zeskanuj kod QR telefonem (ta sama sieć Wi-Fi) i korzystaj z całego programu,
- tryb jasny / ciemny, kolejność w nazwach plików, wyrównywanie głośności i 12 języków (angielski, polski, niemiecki, hiszpański, francuski, włoski, portugalski, ukraiński, czeski, niderlandzki, turecki, japoński) w Ustawieniach,
- skróty: Ctrl+V w dowolnym miejscu wkleja i startuje, Ctrl+F szuka w bibliotece, Esc anuluje,
- spisuje nagrania na tekst (Whisper; na karcie graficznej NVIDIA, AMD lub Intel Arc kilka razy szybciej niż na procesorze).

Treści prywatne i 18+: zaloguj się w Firefoksie i włącz w programie
"Użyj logowania z Firefoksa" (Chrome/Edge szyfrują logowanie tak, że nie da się go odczytać).

## Instalacja (Windows)
Pobierz `MULTImediaTOOL-Setup-<wersja>.exe` z zakładki **Releases** i uruchom.
Ten sam plik aktualizuje starszą wersję.
Przy pierwszym uruchomieniu Windows może pokazać "System Windows ochronił ten komputer":
kliknij "Więcej informacji" → "Uruchom mimo to".

Mac: `MULTImediaTOOL-mac.zip` z Releases, instrukcja w środku (`README.txt`). Gdy coś nie działa: `diagnostics.sh` zbiera wszystkie informacje w jeden plik.
Linux: `MULTImediaTOOL-linux.zip` z Releases – rozpakuj i wpisz w terminalu `bash install.sh` (Ubuntu, Debian, Mint, Fedora, Arch, openSUSE).
Paczka jest mała (ok. 100 kB), bo to sam program – Pythona, ffmpeg i biblioteki pobiera instalator na Macu
(potrzebny internet, kilka minut).

Android: `MULTImediaTOOL-android-<wersja>.apk` z Releases (Android 11 lub nowszy, 64-bitowy ARM). Otwórz plik i zezwól na instalowanie z tego źródła. Filmy widać w galerii. Bez transkrypcji.

## Dla programisty
```
web/            program: app.py (serwer + okno), index.html (wygląd), static/ (i18n.js, logo)
transcription/  transcribe.py – mowa na tekst (faster-whisper, whisper.cpp)
extension/      rozszerzenie przeglądarki ("Załaduj rozpakowane")
mac/            install.sh i diagnostics.sh dla macOS
docs/           strona na GitHub Pages; docs/_i18n/ = szablony + tłumaczenia, generate.py składa strony
build.py        buduje instalator i paczki do dist/
android/        aplikacja na Androida (budowanie: android/README.md)
tools/          yt-dlp.exe, deno.exe (nie w gicie)   ffmpeg-*/  whisper-vulkan/  (nie w gicie)
```
- `web/app.py` – serwer (Flask) i okno programu (`--app`, pywebview); `web/index.html` – wygląd.
- `transcription/transcribe.py` – transkrypcja.
- `python web/test_app.py` – testy.
- `python web/app.py` – strona dla telefonów/innych komputerów w sieci (port 8000; ustaw zmienną `MMT_PASSWORD`, bez niej strona działa tylko na tym komputerze).
- `python build.py` – buduje instalator, paczkę ZIP i wersję na Maca do `dist/`
  (wymaga Pythona 3.14 – `py -3.14`, bo taki trafia do paczki – Inno Setup oraz `ffmpeg-*/bin`, `tools/yt-dlp.exe`, `deno.exe` i `whisper-vulkan/` na dysku – nie ma ich w repozytorium).
- `whisper-vulkan/` – whisper.cpp z Vulkanem (transkrypcja na kartach AMD/Intel). Budowanie (Vulkan SDK, CMake, VS Build Tools):
  ```
  git clone --depth 1 --branch v1.9.6 https://github.com/ggml-org/whisper.cpp whisper-src
  cmake -S whisper-src -B whisper-src/build -A x64 -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DGGML_VULKAN=ON -DWHISPER_BUILD_TESTS=OFF -DWHISPER_SDL2=OFF
  cmake --build whisper-src/build --config Release -j 8
  ```
  potem do `whisper-vulkan/` skopiuj `whisper-cli.exe` i wszystkie `*.dll` z `whisper-src/build/bin/Release` oraz `whisper-src/LICENSE` jako `LICENSE.txt`.
- Numer wersji: tylko `VERSION` w `web/app.py`.
- Tłumaczenia (12 języków, te same, które zna transkrypcja):
  - program: `web/static/i18n.js` – tekst polski → tłumaczenie dla każdego języka; każdy nowy napis potrzebuje klucza we wszystkich 11 językach (najszybciej widać braki na japońskim),
  - menu przy zegarku i powiadomienia: `SYS_TEXT` w `web/app.py` (język systemu),
  - instalator: `[Languages]` i `CustomMessages` w `build.py`,
  - rozszerzenie: `extension/_locales/<kod>/messages.json` (portugalski musi być `pt_BR`).
- Strona (`docs/`, GitHub Pages): zmieniaj `docs/_i18n/en.html` / `pl.html` i pliki `<kod>.txt` (ponumerowane zdania), potem `python docs/_i18n/generate.py` – przebuduje 12 stron i zatrzyma się, gdy brakuje zdania.
- Statystyki pobrań: `docs/stats.html` (publiczne liczniki GitHuba, bez linku na stronie).
- Wydanie: `VERSION` → `python web/test_app.py` → `python build.py` → zip `extension` → commit → `gh release create vX` z plikiem Setup `.exe`, `MULTImediaTOOL-mac.zip`, `MULTImediaTOOL-linux.zip`, `MULTImediaTOOL-extension.zip` i plikiem `.apk` na Androida. Zmiany bezpieczeństwa – do `SECURITY.md`.

## Odpowiedzialne korzystanie
Program jest narzędziem – za to, co pobierasz, odpowiadasz Ty.
Pobieraj tylko treści, do których masz prawo: własne nagrania, materiały na wolnej licencji
albo kopie na własny użytek osobisty w granicach prawa Twojego kraju.
Nie udostępniaj dalej cudzych utworów chronionych prawem autorskim.
Wiele stron w swoich regulaminach nie pozwala na pobieranie – sprawdź zasady stron, z których korzystasz.
Program nie łamie zabezpieczeń DRM: treści chronionych DRM nie pobierze.
MULTImediaTOOL nie jest powiązany z żadną stroną ani serwisem, a wszystkie znaki towarowe należą do ich właścicieli.

## Bezpieczeństwo
Program blokuje obce strony internetowe (nie mogą nim sterować ani czytać Twoich plików), sprawdza każdą ścieżkę pliku
i ma aktualnego Pythona. Szczegóły, historia poprawek i jak zgłosić lukę: [SECURITY.md](SECURITY.md) (po polsku).

## Licencja
MULTImediaTOOL © 2026, licencja [GNU GPL v3](LICENSE) – możesz używać, zmieniać
i rozpowszechniać program, także zmieniony, pod warunkiem udostępnienia kodu na tej samej licencji.
Program jest dostarczany bez żadnej gwarancji.
Licencje użytych programów i bibliotek (FFmpeg, yt-dlp, Deno, Python i inne): [THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt).
