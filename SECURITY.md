# Bezpieczeństwo MULTImediaTOOL

Notatki: jak program się chroni, co i kiedy naprawiono, co świadomie pominięto i co sprawdzać przy każdym wydaniu.

## Zgłaszanie luk

Znalazłeś lukę? Załóż zgłoszenie w [Issues](https://github.com/Staszekek/MULTImediaTOOL/issues) z krótkim opisem, **bez** szczegółów, jak ją wykorzystać – odezwę się i ustalimy resztę prywatnie.

## Jak program się chroni

Program działa jako mały serwer na Twoim komputerze (`127.0.0.1:8000`), a okno programu to strona z tego serwera. Główne zagrożenie: **złośliwa strona internetowa**, otwarta w przeglądarce, gdy program jest włączony.

| Zagrożenie | Ochrona | Od wersji |
|---|---|---|
| Obca strona podszywa się pod Twój komputer (DNS rebinding) i czyta/usuwa pliki | Program przyjmuje tylko adres IP albo `localhost` jako nazwę hosta | 1.3.7 |
| Obca strona wysyła polecenia (CSRF: usuń, wgraj, wyczyść) | Zmiany (POST) tylko z okna programu albo z rozszerzenia (nagłówek `Origin`) | 1.3.7 |
| Obca strona osadza program w ramce i podsuwa kliknięcia | `X-Frame-Options: DENY`, `frame-ancestors 'none'` | 1.3.8 |
| Wstrzyknięty skrypt wysyła dane na zewnątrz | CSP: strona programu łączy się tylko sama ze sobą | 1.3.8 |
| Plik z biblioteki (np. HTML z obcej strony) uruchamia skrypt | Pliki inne niż audio/wideo w piaskownicy (`CSP: sandbox`), `nosniff` | 1.3.9 |
| Wyjście poza bibliotekę: `../`, `d:plik.mp3`, `plik.txt:ukryty.mp3`, symlinki w ZIP | Każda ścieżka sprawdzana względem folderu biblioteki, nazwy czyszczone | 1.3.9 / 1.4.0 |
| Nazwy-urządzenia Windows (`CON.mp3`, `NUL.mp3`) | Dostają `_` z przodu | 1.4.0 |
| Wgranie pliku o tej samej nazwie nadpisuje istniejący | Nowy dostaje „(2)” | 1.3.8 |
| Link zamieniony w opcję programu (`--exec calc`) | Link musi zaczynać się od `http`, programy dostają argumenty jako listę | od początku |
| Złośliwy tytuł filmu w oknie programu (XSS) | Każdy tekst z sieci wyświetlany jako zwykły tekst (`esc()`) | od początku |
| Twoje konta (ciasteczka z przeglądarki) użyte przez kogoś innego | Tylko z okna programu na tym komputerze: nie w trybie dla telefonów, nie z rozszerzeń | 1.3.9 |
| Zgadywanie hasła w trybie dla telefonów | Sekunda przerwy po złym haśle | 1.3.8 |
| Podrobiona odpowiedź o nowej wersji (link do złego pliku) | Z GitHuba bierzemy tylko numer `X.Y.Z`; przycisk zawsze prowadzi na stałą stronę wydań repozytorium | 1.5.0 |
| Anulowanie jednego pobierania kasuje pliki drugiego (teraz idą równolegle) | Sprzątane są tylko pliki zgłoszone przez yt-dlp w anulowanym zadaniu | 1.5.0 |
| Obcy w tej samej sieci Wi-Fi wchodzi przez „Dostęp z telefonu” | Wyłączone domyślnie i po restarcie; losowy klucz (96 bitów) z kodu QR, nowy przy każdym włączeniu, potem ciasteczko `HttpOnly`; zły klucz = sekunda przerwy | 1.6.0 |
| Telefon zmienia foldery albo otwiera coś na komputerze | Zmiana folderów, okna i ciasteczka z Firefoksa tylko z samego komputera (adres 127.0.0.1) | 1.6.0 |
| Stary Python ze znanymi lukami | Python 3.14.x (gałąź z gotowymi poprawkami); 3.12 dostaje je już tylko jako kod źródłowy | 1.4.0 |

Testy wszystkich powyższych są w `web/test_app.py` (`python web/test_app.py` → `OK`).

## Historia poprawek

- **1.8.10** – nową wersję program sprawdza przy otwarciu okna i po powrocie do niego, najwyżej raz na 6 godzin (wcześniej raz na uruchomienie). Dalej jest to jedno zapytanie do `api.github.com`, które poza adresem IP nic nie wysyła.
- **1.8.9** – prywatność. **Wyciek adresu**: przy proxy innym niż `http://` (np. SOCKS) ffmpeg łączył się z pominięciem proxy przy pobieraniu fragmentu i niektórych transmisji; teraz jest zatrzymywany, a fragment odrzucany z komunikatem. Lista zadań z linkami żyje tylko w pamięci (stary `history.json` jest usuwany), `log.txt` obejmuje tylko ostatnie uruchomienie, a powiadomienia nie zawierają linków. Z pobranych plików znikają link źródłowy, opis i podpisy serwisu.
- **1.7.0** – podgląd wyszukiwania: program pyta Deezera o tytuły, które wpiszesz (jak przy pobieraniu), a okładki ściąga tylko z serwerów Deezera (`*.dzcdn.net`), najwyżej 30 tytułów naraz. Czyszczenie starych plików usuwa pojedynczo przez to samo zabezpieczone `/api/delete` i pyta wcześniej. Panel statystyk (`docs/stats.html`) czyta tylko publiczne liczniki pobrań z GitHuba – program nic nie wysyła.
- **1.6.0** – „Dostęp z telefonu” (Ustawienia): drugi serwer na sieć domową tylko po włączeniu, z kluczem z kodu QR. Poprawka: ukryte wiersze ustawień (np. format muzyki na Macu) nie pokazują się na Windowsie.
- **1.5.0** – sprawdzanie nowej wersji (jedno zapytanie do `api.github.com` przy otwarciu programu – GitHub widzi wtedy Twój adres IP, nic więcej nie jest wysyłane). Dwa zadania naraz i 3 utwory playlisty naraz; transkrypcja dalej pojedynczo.
- **1.4.0** – Python 3.12.10 (kwiecień 2025) → 3.14.11. Aktualizacja usuwa stary folder `python` w całości (bez resztek starych bibliotek), a ręcznie doinstalowane biblioteki NVIDIA (CUDA) zachowuje. Nazwy-urządzenia Windows, ZIP bez symlinków spoza biblioteki.
- **1.3.9** – wgrywanie nie wychodzi poza bibliotekę (nazwy z dyskiem i strumieniami NTFS), piaskownica dla plików tekstowych, ciasteczka tylko z okna programu.
- **1.3.8** – nagłówki bezpieczeństwa (CSP, bez ramek, nosniff, no-referrer), wgrywanie bez nadpisywania, przerwa po złym haśle, ostrzeżenie o braku hasła.
- **1.3.7** – **poważna luka**: złośliwa strona mogła przez DNS rebinding czytać listę plików, zmienić folder pobierania na np. `C:\Users\…` i czytać/usuwać pliki. Do tego CSRF (wgrywanie, czyszczenie historii, anulowanie). Naprawione sprawdzaniem `Host` i `Origin`.

## Świadome decyzje (pominięte)

- **Podpis cyfrowy instalatora** – pominięty (koszt certyfikatu). Skutek: przy pierwszym uruchomieniu Windows pokazuje SmartScreen „nieznany wydawca”.
- **HTTPS w trybie dla telefonów** – pominięty. Hasło idzie w sieci jawnym tekstem, więc w publicznym Wi-Fi tryb dla telefonów lepiej wyłączyć.
- **Tryb dla telefonów** (`python web/app.py` bez `--app`) słucha w całej sieci tylko z hasłem w zmiennej `MMT_PASSWORD`. Bez hasła działa wyłącznie na tym komputerze (127.0.0.1). Zwykła instalacja z instalatora działa tylko na tym komputerze; do sieci wychodzi wyłącznie po włączeniu „Dostępu z telefonu” – wtedy z kluczem, ale bez HTTPS (klucz i pliki idą w sieci jawnie, więc w publicznym Wi-Fi nie włączaj).
- **Każde rozszerzenie przeglądarki** może zlecić pobranie filmu (identyfikator naszego rozszerzenia jest inny na każdym komputerze). Może co najwyżej coś pobrać – bez ciasteczek i bez dostępu do plików.
- **Biblioteki NVIDIA i modele Whisper** pobierane są z oficjalnych źródeł (pip, Hugging Face) bez przypinania wersji; modele to dane (nie kod).

## Sprawdzone i w porządku

- Biblioteki Pythona: `pip-audit` – brak znanych luk (17.12.2026).
- yt-dlp aktualizuje się sam z oficjalnego wydania (najwyżej raz na 6 godzin); ffmpeg 9.0.1.
- Instalator Maca pobiera tylko z oficjalnych źródeł (Homebrew, wydania yt-dlp) przez HTTPS.
- Rozszerzenie ma dostęp tylko do `127.0.0.1` i niczego nie wstawia do stron poza przyciskiem.

## Przy każdym wydaniu

1. `python web/test_app.py` → `OK`.
2. `PYVER` w `build.py` – podbić do najnowszej 3.14.x z [python.org](https://www.python.org/downloads/windows/).
3. `pip-audit --path dist/MULTImediaTOOL/python/Lib/site-packages` → brak znanych luk.
4. Nowy ffmpeg i whisper.cpp, jeśli wyszły z poprawkami bezpieczeństwa.
5. Nowe wejście z sieci (endpoint, parametr, nazwa pliku)? → sprawdzić ścieżki (`resolve()`), nazwy (`safe_name()`) i dopisać test.
