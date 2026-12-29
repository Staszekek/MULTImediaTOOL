# MULTImediaTOOL na Androida

Ta sama strona i ten sam serwer (`web/app.py`) co w programie na komputer, tylko w aplikacji na telefon.
Python, yt-dlp, ffmpeg i QuickJS dostarcza biblioteka [youtubedl-android](https://github.com/JunkFood02/youtubedl-android) (GPL-3.0).

*English: the Android app wraps the same web page and server as the desktop app. Build it with the two commands below; it needs only Docker.*

## Co działa, a czego nie ma

- Android 11 lub nowszy. Pobieranie wideo i MP3, wyszukiwanie po tytule, fragmenty, albumy i playlisty, okładki, tagi i teksty.
- „Udostępnij" w innej aplikacji → MULTImediaTOOL: link trafia prosto do pola.
- Filmy leżą w `Movies/MULTImediaTOOL` (galeria pokazuje je jako album), muzyka w `Pobrane/MULTImediaTOOL/audio`. Pobieranie trwa dalej po wyjściu z aplikacji, postęp widać w powiadomieniu.
- Nie ma transkrypcji.
- Sprawdzone na wirtualnym telefonie z Androidem 14 i na prawdziwym telefonie. Na telefonie ze stronami pamięci 16 KB ffmpeg może nie ruszyć:
  dołączone do niego biblioteki libwebp są wyrównane do 4 KB.
- Po odinstalowaniu pliki zostają w telefonie, ale Android uznaje je wtedy za cudze. Ponownie zainstalowana aplikacja
  ich nie pokaże i zapisuje nowe w osobnym folderze (`MULTImediaTOOL 2`).

## Budowanie

Klucz podpisu trzeba zrobić raz i zachować: aktualizacja podpisana innym kluczem nie zainstaluje się na starej wersji.
W folderze z kluczem leżą `klucz.p12` (PKCS12, alias `mmt`) i `haslo.txt`. **Nigdy nie wrzucaj ich do repozytorium.**

```sh
docker build --target build -t mmt-android android
docker run --rm -v "${PWD}:/proj" -v /sciezka/do/klucza:/klucz:ro mmt-android gradle -p /proj/android assembleRelease -Pklucz=/klucz
```

Gotowe pliki są w `android/build/outputs/apk/release/`: `arm64-v8a` na telefony, `x86_64` na emulator.
Numer wersji pochodzi z `VERSION` w `web/app.py`.

## Sprawdzanie na wirtualnym telefonie

```sh
docker build --target phone -t mmt-android:phone android
docker run -d --name telefon --device /dev/kvm -v "${PWD}:/proj:ro" mmt-android:phone
docker exec telefon adb wait-for-device install /proj/android/build/outputs/apk/release/MULTImediaTOOL-x86_64-release.apk
```

Na Windowsie `/dev/kvm` pojawia się po `wsl -d docker-desktop -- modprobe kvm_intel` (po każdym starcie Dockera; procesory AMD: `kvm_amd`).
