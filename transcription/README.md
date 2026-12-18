# audio-to-text — transkrypcja i podsumowanie audio z linii komend

Prosty skrypt CLI (`transcribe.py`), który zamienia nagrania audio (i wideo) na
tekst i opcjonalnie tworzy z niego podsumowanie. Działa na Windows, macOS i Linux.

## 1. Wymagania wstępne

- **Python 3.9+**
- **ffmpeg** zainstalowany w systemie:
  - Windows: `winget install ffmpeg` (lub pobierz z https://ffmpeg.org i dodaj do PATH)
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

Sprawdź instalację: `ffmpeg -version` w terminalu powinno coś wypisać.

## 2. Instalacja zależności Python

```bash
pip install -r requirements.txt
```

To zainstaluje `requests` (potrzebne do trybu `--mode api`) oraz `faster-whisper`
(potrzebne do domyślnego trybu `--mode local`, czyli transkrypcji offline).

Jeśli wolisz używać **wyłącznie trybu chmurowego** (`--mode api`) i nie chcesz
instalować lokalnego modelu whisper (ok. 1-2 GB zależności), możesz usunąć/
zakomentować linijkę `faster-whisper` w `requirements.txt` — wtedy wystarczy
sam `requests`.

## 3. Tryb przenośny (auto-wykrywanie folderów) — polecany, jeśli używasz tego na kilku komputerach

Uruchom skrypt bez żadnej ścieżki:

```bash
python transcribe.py --summarize
```

(albo po prostu kliknij dwa razy `transcribe.bat`). Skrypt sam szuka
folderów `audio` i `transcribed` **obok siebie** (w tym samym folderze co
`transcribe.py`). Jeśli ich nie ma — tworzy je i prosi o wrzucenie nagrań do
`audio`. Dzięki temu cały folder (skrypt + `.bat`) możesz skopiować na inny
komputer, na dowolną ścieżkę — nic nie trzeba edytować, zadziała samo.

```
Twoj_folder/
├── transcribe.py
├── transcribe.bat
├── requirements.txt
├── audio/          <- tu wrzucasz nagrania
└── transcribed/    <- tu pojawiają się wyniki
```

Jeśli wolisz wskazać konkretny plik/folder ręcznie (np. spoza tej struktury),
nadal możesz — patrz punkty poniżej.

## 5. Dwa tryby działania (transkrypcja lokalna vs. API)

### Tryb lokalny (offline, za darmo) — domyślny

Transkrypcja dzieje się w całości na Twoim komputerze, bez wysyłania czegokolwiek
do internetu. Nie potrzebujesz żadnego klucza API.

```bash
python transcribe.py nagranie.mp3
```

Rozmiar modelu (dokładność vs. szybkość) wybierasz flagą `--model`:
`tiny`, `base`, `small` (domyślny), `medium`, `large-v3`. Większy model = lepsza
jakość, ale wolniej i więcej RAM-u. Pierwsze uruchomienie z danym modelem pobierze
go automatycznie (potem działa offline).

### Tryb API (chmura) — szybszy, ale wymaga klucza

```bash
python transcribe.py nagranie.mp3 --mode api --provider groq
```

Wymaga ustawienia klucza API jako zmiennej środowiskowej:

```bash
# macOS / Linux (w terminalu, albo dodaj do ~/.bashrc / ~/.zshrc):
export OPENAI_API_KEY="sk-..."
export GROQ_API_KEY="gsk_..."

# Windows (PowerShell):
setx OPENAI_API_KEY "sk-..."
setx GROQ_API_KEY "gsk_..."
```

`--provider openai` używa Whisper API OpenAI (płatne, ale tanie: ok. $0.006/min).
`--provider groq` używa Whisper na infrastrukturze Groq (bardzo szybkie, hojny
darmowy limit) — polecane, jeśli chcesz zacząć bez płacenia.

## 6. Podsumowanie transkrypcji

Dodaj flagę `--summarize`, żeby oprócz transkrypcji powstał też plik z
podsumowaniem:

```bash
python transcribe.py nagranie.mp3 --summarize
```

Podsumowanie też ma dwa tryby:

- `--summary-mode local` (domyślny) — proste podsumowanie ekstrakcyjne
  (wybiera najważniejsze zdania z transkrypcji), całkowicie offline, bez klucza API.
  Liczbę zdań ustawiasz flagą `--summary-sentences 5`.
- `--summary-mode api` — prawdziwe podsumowanie przez model językowy
  (`--summary-provider openai|groq|anthropic`), lepsza jakość, wymaga klucza API
  (`OPENAI_API_KEY`, `GROQ_API_KEY` albo `ANTHROPIC_API_KEY`).

## 7. Przykłady

```bash
# Najprostsze użycie — lokalna transkrypcja, bez podsumowania
python transcribe.py spotkanie.mp3

# Lokalna transkrypcja + lokalne podsumowanie, model "small"
python transcribe.py spotkanie.mp3 --summarize

# Cała chmura: transkrypcja przez Groq + podsumowanie przez GPT
python transcribe.py spotkanie.mp3 --mode api --provider groq \
    --summarize --summary-mode api --summary-provider openai

# Cały folder nagrań naraz
python transcribe.py ./nagrania/ --summarize

# Wymuszenie języka polskiego (pomaga przy krótkich/niewyraźnych nagraniach)
python transcribe.py nagranie.mp3 --language pl
```

## 8. Co powstaje na wyjściu

Dla pliku `spotkanie.mp3` w tym samym folderze (chyba że podasz `--output-dir`)
powstaną:

- `spotkanie.transkrypcja.txt` — pełny tekst
- `spotkanie.podsumowanie.txt` — podsumowanie (tylko z flagą `--summarize`)

## 9. Ochrona przed przypadkowym nadpisaniem gotowych transkrypcji

Zanim skrypt zacznie przetwarzać plik, sprawdza czy w folderze wynikowym nie ma
już dla niego gotowej transkrypcji (i podsumowania, jeśli używasz `--summarize`).
Jeśli tak — najpierw policzy, ile plików to dotyczy, a potem zapyta osobno o
każdy z nich:

```
[transkrybuj] 3 z 5 plik(ów) ma już gotową transkrypcję w folderze docelowym.
[transkrybuj] 'spotkanie.mp3' ma już gotowy wynik: spotkanie.transkrypcja.txt
  Nadpisać? [t]ak / [w]tak dla wszystkich / [n]ie / [p]nie dla wszystkich:
```

Odpowiedzi:

- **t** — nadpisz tylko ten jeden plik, o kolejne pytaj dalej normalnie
- **w** — nadpisz ten i wszystkie następne bez dalszych pytań
- **n** — pomiń tylko ten jeden plik
- **p** — pomijaj ten i wszystkie następne bez dalszych pytań

Jeśli wolisz z góry ustalić zachowanie (np. przy odpalaniu przez `.bat` bez
pilnowania konsoli), użyj flagi `--if-exists`:

```bash
python transcribe.py --summarize --if-exists overwrite   # zawsze nadpisuj, bez pytania
python transcribe.py --summarize --if-exists skip         # zawsze pomijaj gotowe, bez pytania
```

Gdy konsola nie jest interaktywna (np. wynik jest przekierowany do pliku) i nie
podano `--if-exists`, skrypt automatycznie pomija pliki z gotowym wynikiem
zamiast czekać w nieskończoność na odpowiedź — o czym zawsze poinformuje w logu.

## 10. Obsługiwane formaty wejściowe

`.mp3 .wav .m4a .mp4 .mov .ogg .flac .aac .webm .wma` — właściwie wszystko, co
obsługuje ffmpeg (w tym audio wyciągnięte z plików wideo).

## 11. Typowe problemy

- **"Nie znaleziono ffmpeg"** — zainstaluj ffmpeg (patrz punkt 1) i upewnij się,
  że jest w PATH (nowy terminal po instalacji).
- **Tryb local jest bardzo wolny** — użyj mniejszego modelu (`--model tiny` albo
  `--model base`), albo przełącz się na `--mode api`.
- **Błąd 401/403 z API** — sprawdź, czy zmienna środowiskowa z kluczem jest
  poprawnie ustawiona w tym samym terminalu, w którym uruchamiasz skrypt.
- **Duże pliki w trybie api** — skrypt automatycznie dzieli nagrania powyżej
  limitu API (ok. 25 MB) na ~10-minutowe kawałki i skleja transkrypcję.
