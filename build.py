"""Składa przenośną paczkę MULTImediaTOOL na inny komputer z Windows (nie trzeba tam niczego instalować).

Uruchom:  python build.py   ->  dist/MULTImediaTOOL.zip
Wymaga: Windows 64-bit, internet (pobiera przenośnego Pythona z python.org i biblioteki z pip).
"""
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
DIST = BASE / "dist"
OUT = DIST / "MULTImediaTOOL"
# Python w paczce: gałąź z gotowymi poprawkami bezpieczeństwa (3.12 dostaje je już tylko jako kod źródłowy).
# Przy każdym wydaniu warto podbić do najnowszej 3.14.x z python.org. Biblioteki pip pobiera Python 3.14 z tego
# komputera (py -3.14), żeby pasowały do Pythona w paczce.
PYVER = "3.14.11"
if sys.version_info[:2] != (3, 14):
    sys.exit(subprocess.call(["py", "-3.14", __file__, *sys.argv[1:]]))
EMBED_URL = f"https://www.python.org/ftp/python/{PYVER}/python-{PYVER}-embed-amd64.zip"

LAUNCH_BAT = r"""@echo off
chcp 65001 >nul
rem Jednorazowo: tworzy skrót "MULTImediaTOOL" na pulpicie i od razu uruchamia aplikację.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0web\shortcut.ps1"
start "" "%~dp0python\pythonw.exe" "%~dp0web\app.py" --app
"""

README = """MULTImediaTOOL
==============

1. Wypakuj cały folder w stałe miejsce (np. Dokumenty), NIE uruchamiaj go z wnętrza ZIP-a.
2. Kliknij dwa razy "INSTALL.bat" (tylko za pierwszym razem).
   Jeśli Windows pokaże niebieskie okno "System Windows ochronił ten komputer":
   kliknij "Więcej informacji", potem "Uruchom mimo to".
   Na pulpicie pojawi się ikona MULTImediaTOOL i aplikacja sama się otworzy.
3. Potem zawsze uruchamiaj przez ikonę na pulpicie.

Pobrane i przerobione pliki są w folderach video, audio i transcribed obok tego pliku,
a w aplikacji przycisk "Pobierz" zapisuje je do Pobranych.

Pierwsza transkrypcja pobiera model rozpoznawania mowy (ok. 1,6 GB) - potrwa to kilka minut.
Jeśli przenosisz folder w inne miejsce, uruchom "INSTALL.bat" jeszcze raz.
Problem? Zajrzyj do pliku log.txt.
"""


def sh(*args):
    print(">", " ".join(map(str, args)))
    subprocess.run(args, check=True)


def main():
    ffmpeg_bin = next(BASE.glob("ffmpeg*/bin"))  # tylko paczka na Windows; --mac działa bez ffmpeg na dysku (GitHub Actions)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)

    # 1. przenośny Python
    embed_zip = DIST / f"python-{PYVER}-embed-amd64.zip"
    if not embed_zip.exists():
        print("Pobieram", EMBED_URL)
        urllib.request.urlretrieve(EMBED_URL, embed_zip)
    py = OUT / "python"
    zipfile.ZipFile(embed_zip).extractall(py)
    pth = next(py.glob("python*._pth"))
    pth.write_text(pth.read_text().replace("#import site", "import site") + "Lib\\site-packages\n")

    # 2. biblioteki (bez GPU - te mają ~1 GB; na komputerze bez NVIDII i tak nic nie dają)
    sh(sys.executable, "-m", "pip", "install", "--quiet", "--prefer-binary", "--no-warn-script-location",
       "--target", py / "Lib" / "site-packages", "-r", BASE / "web" / "requirements.txt")
    # biblioteki C++ (onnxruntime, ctranslate2) potrzebują runtime'u Visual C++, którego czysty Windows może nie mieć
    for dll in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140_1.dll"):
        src = Path(r"C:\Windows\System32") / dll
        if src.exists() and not (py / dll).exists():
            shutil.copy2(src, py)

    # 3. aplikacja i narzędzia (ikona web/static/icon.ico jest w repo razem z logo; ten sam układ folderów co w projekcie, więc app.py nic nie zmienia)
    shutil.copytree(BASE / "web", OUT / "web", ignore=shutil.ignore_patterns("__pycache__", "test_app.py", "requirements.txt"))
    (OUT / "transcription").mkdir()
    shutil.copy2(BASE / "transcription" / "transcribe.py", OUT / "transcription")
    shutil.copytree(BASE / "extension", OUT / "extension")  # wtyczka do przeglądarki ("Załaduj rozpakowane")
    (OUT / "ffmpeg" / "bin").mkdir(parents=True)
    for exe in ("ffmpeg.exe", "ffprobe.exe"):
        shutil.copy2(ffmpeg_bin / exe, OUT / "ffmpeg" / "bin")
    shutil.copy2(ffmpeg_bin.parent / "LICENSE", OUT / "ffmpeg" / "LICENSE.txt")  # GPL wymaga tekstu licencji przy binarkach
    # whisper.cpp z Vulkanem - transkrypcja na kartach AMD/Intel (zbudowany wg README, razem z LICENSE)
    shutil.copytree(BASE / "whisper-vulkan", OUT / "whisper")
    for f in ("LICENSE", "THIRD-PARTY-LICENSES.txt"):
        shutil.copy2(BASE / f, OUT / f)
    (OUT / "tools").mkdir()
    for exe in ("yt-dlp.exe", "deno.exe"):
        shutil.copy2(BASE / "tools" / exe, OUT / "tools")

    (OUT / "INSTALL.bat").write_text(LAUNCH_BAT, encoding="utf-8")  # nazwa bez ogonków - niektóre rozpakowywacze je psują
    (OUT / "README.txt").write_text(README, encoding="utf-8-sig")

    # 4. ZIP
    zip_path = DIST / "MULTImediaTOOL.zip"
    zip_path.unlink(missing_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in OUT.rglob("*"):
            if f.is_file():
                z.write(f, Path("MULTImediaTOOL") / f.relative_to(OUT))
    print(f"Gotowe: {zip_path}  ({zip_path.stat().st_size / 1e6:.0f} MB)")


MAC_README = """MULTImediaTOOL na Maca
=====================

Instalacja (jednorazowo, potrzebny internet, ok. 10-15 minut):
1. Przenieś cały folder MULTImediaTOOL w stałe miejsce, np. do Dokumentów.
   Po instalacji nie przenoś go już - aplikacja z niego korzysta.
2. Otwórz Terminal (Cmd+Spacja, wpisz "Terminal", Enter).
3. Wpisz:  bash   (ze spacją na końcu), przeciągnij do okna plik install.sh i naciśnij Enter.
4. Jeśli zapyta o hasło - to hasło do Maca (przy wpisywaniu nic nie widać, to normalne).

Na Biurku pojawi się aplikacja MULTImediaTOOL - kliknij ją dwa razy, strona otworzy się
w przeglądarce. Aplikację możesz przeciągnąć do Docka.

Pobrane i przerobione pliki są w folderach video, audio i transcribed w tym folderze.
Transkrypcja na Macu działa na procesorze (bez karty graficznej) - przy długich nagraniach
wybierz model "Small", jeśli "Turbo" idzie za wolno.
Problem? Zajrzyj do pliku log.txt w tym folderze.

TEST - co sprawdzić i co odesłać autorowi
-----------------------------------------
Najpierw sprawdź, jaki masz procesor: menu Apple (jabłko) > Ten Mac.
Zapisz, czy jest tam "Chip Apple M..." czy "Procesor Intel", oraz wersję macOS.

Po instalacji z instrukcji wyżej sprawdź:
1. Czy na Biurku pojawiła się aplikacja MULTImediaTOOL i czy po dwukliku
   otwiera się strona w przeglądarce.
2. Wklej link do krótkiego filmu (np. 1-3 min), wybierz "Wideo MP4", kliknij Start.
   Czy plik pojawił się w zakładce Wideo?
3. Przy tym samym pliku kliknij "Na MP3". Czy pojawił się w zakładce Audio?
4. Wklej ten sam link, wybierz "Tekst", kliknij Start. Czy powstał plik z tekstem
   i ile to trwało?
5. Wrzuć dowolne nagranie z dysku (przeciągnij na stronę). Czy się wgrało?
6. Wpisz w pole kilka piosenek, każdą w osobnej linii (np. "Queen - Bohemian Rhapsody"),
   wybierz "Audio MP3", kliknij Start. Czy pobrały się wszystkie i czy w zakładce Audio
   widać okładki płyt?
7. Zamknij kartę przeglądarki i kliknij aplikację na Biurku jeszcze raz.
   Czy strona otwiera się ponownie (bez błędu "nie można połączyć")?

Odeślij autorowi:
- procesor (Apple M... / Intel) i wersję macOS,
- które punkty 1-7 zadziałały, a które nie,
- jeśli instalacja się wysypała: zrzut ekranu Terminala (Cmd+Shift+4) albo
  skopiowany cały tekst z okna Terminala,
- plik log.txt z folderu MULTImediaTOOL (jeśli jest).

Najprościej: przeciągnij do Terminala plik diagnostics.sh (bash + spacja + plik + Enter).
Na Biurku pojawi się MULTImediaTOOL-diagnostics.txt z całą potrzebną informacją - odeślij go.
"""

MAC_FILES = ["LICENSE", "THIRD-PARTY-LICENSES.txt", "web/app.py", "web/index.html", "web/static/logo.png", "web/static/logo.svg", "web/static/favicon.svg", "web/static/i18n.js", "web/requirements.txt",
             "transcription/transcribe.py", "transcription/requirements.txt",
             *(f.relative_to(BASE).as_posix() for f in sorted((BASE / "extension").rglob("*")) if f.is_file())]


LINUX_README = """MULTImediaTOOL na Linuksa
========================

Instalacja (jednorazowo, potrzebny internet, ok. 5-15 minut):
1. Rozpakuj folder MULTImediaTOOL w stałe miejsce, np. w katalogu domowym.
   Po instalacji nie przenoś go już - program z niego korzysta.
2. Otwórz Terminal w tym folderze (prawy klik w folderze > "Otwórz w terminalu").
3. Wpisz:  bash install.sh   i naciśnij Enter.
4. Zapyta o hasło - to hasło do Twojego konta (przy wpisywaniu nic nie widać, to normalne).

MULTImediaTOOL pojawi się w menu aplikacji (i na pulpicie). Otwiera się w przeglądarce
(w Chrome/Brave/Chromium jako osobne okno). Działa na Ubuntu, Debianie, Mincie, Fedorze,
Archu i openSUSE, na procesorach x86_64 i ARM64.

Pobrane i przerobione pliki są w folderach video, audio i transcribed w tym folderze.
Transkrypcja: z kartą NVIDIA (sterownik zainstalowany) liczy na karcie, inaczej na procesorze -
przy długich nagraniach wybierz model "Small", jeśli "Turbo" idzie za wolno.
Problem? Zajrzyj do pliku log.txt w tym folderze albo uruchom w terminalu:  ./run.sh
"""


def build_mac(name="mac", files=("install.sh", "diagnostics.sh"), readme=MAC_README):
    """Mała paczka na Maca/Linuksa: sam kod + instalator; Python, ffmpeg i biblioteki instaluje install.sh na miejscu."""
    zip_path = DIST / f"MULTImediaTOOL-{name}.zip"
    DIST.mkdir(exist_ok=True)
    zip_path.unlink(missing_ok=True)
    entries = [(BASE / f, f) for f in MAC_FILES] + [(BASE / name / f, f) for f in files]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            info = zipfile.ZipInfo.from_file(src, f"MULTImediaTOOL/{arc}")
            info.create_system = 3  # uprawnienia w stylu Unix, żeby Mac je odczytał
            info.external_attr = (0o755 if arc.endswith(".sh") else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            data = src.read_bytes()
            if arc.endswith(".sh"):  # końce linii z Windows (CRLF) psują skrypt na Macu: "bad interpreter"
                data = data.replace(b"\r\n", b"\n")
            z.writestr(info, data)
        z.writestr("MULTImediaTOOL/README.txt", readme.encode("utf-8-sig"))
    print(f"Gotowe: {zip_path}  ({zip_path.stat().st_size / 1e3:.0f} kB)")


ISS = r'''
[Setup]
AppId={{7E3B2C51-9A4D-4F0B-8C6E-2D5A1F9B3E70}
AppName=MULTImediaTOOL
AppVersion=@VERSION@
AppVerName=MULTImediaTOOL @VERSION@
VersionInfoVersion=@VERSION@
; zwykły kreator: powitanie -> folder -> skróty -> podsumowanie -> instalacja
DisableWelcomePage=no
DisableDirPage=no
DisableReadyPage=no
; per-użytkownik: bez pytania o administratora, a folder jest zapisywalny (Program Files nie jest)
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\MULTImediaTOOL
DisableProgramGroupPage=yes
OutputDir=.
OutputBaseFilename=MULTImediaTOOL-Setup-@VERSION@
SetupIconFile=MULTImediaTOOL\web\static\icon.ico
UninstallDisplayIcon={app}\web\static\icon.ico
UninstallDisplayName=MULTImediaTOOL
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; język wg systemu (polski albo angielski), okienko wyboru tylko, gdy system ma inny
ShowLanguageDialog=auto

[Languages]
; angielski pierwszy = domyślny dla systemów w innych językach; reszta - te same języki co w programie
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "cs"; MessagesFile: "compiler:Languages\Czech.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"

[CustomMessages]
pl.RunApp=Uruchom MULTImediaTOOL
en.RunApp=Start MULTImediaTOOL
pl.Newer=Na tym komputerze jest już nowsza wersja MULTImediaTOOL (%1).%nTen instalator ma starszą wersję @VERSION@, więc nie ma czego aktualizować.
en.Newer=A newer version of MULTImediaTOOL (%1) is already installed.%nThis installer has the older version @VERSION@, so there is nothing to update.
pl.UpdTitle=Aktualizacja MULTImediaTOOL
en.UpdTitle=MULTImediaTOOL update
pl.UpdText=Zainstalowana wersja: %1%nNowa wersja: @VERSION@%n%nPobrane pliki, transkrypcje i ustawienia zostaną zachowane.%nJeśli MULTImediaTOOL jest otwarty, zostanie zamknięty na czas aktualizacji.%n%nKliknij Dalej, aby zaktualizować.
en.UpdText=Installed version: %1%nNew version: @VERSION@%n%nDownloaded files, transcripts and settings will be kept.%nIf MULTImediaTOOL is open, it will be closed for the update.%n%nClick Next to update.
pl.Reinstall=MULTImediaTOOL @VERSION@ jest już zainstalowany.%n%nMożesz zainstalować go ponownie, np. gdy coś przestało działać. Pliki i ustawienia zostaną zachowane.%n%nKliknij Dalej, aby kontynuować.
en.Reinstall=MULTImediaTOOL @VERSION@ is already installed.%n%nYou can install it again, e.g. when something stopped working. Files and settings will be kept.%n%nClick Next to continue.
pl.ReadyTitle=Gotowy do aktualizacji
en.ReadyTitle=Ready to update
pl.ReadyDesc=MULTImediaTOOL %1 zostanie zaktualizowany do wersji @VERSION@.
en.ReadyDesc=MULTImediaTOOL %1 will be updated to version @VERSION@.
pl.ReadyText=Kliknij Aktualizuj, aby rozpocząć, lub Wstecz, aby wrócić.
en.ReadyText=Click Update to start, or Back to go back.
pl.UpdButton=Aktualizuj
en.UpdButton=Update
pl.Updating=Aktualizacja
en.Updating=Updating
pl.UpdWait=Poczekaj, aż instalator zaktualizuje MULTImediaTOOL.
en.UpdWait=Please wait while MULTImediaTOOL is updated.
pl.DoneTitle=Zaktualizowano MULTImediaTOOL do wersji @VERSION@
en.DoneTitle=MULTImediaTOOL has been updated to version @VERSION@
pl.DoneText=Aktualizacja zakończona. Kliknij Zakończ, aby zamknąć instalator.
en.DoneText=The update is complete. Click Finish to close the installer.
de.RunApp=MULTImediaTOOL starten
de.Newer=Auf diesem Computer ist bereits eine neuere Version von MULTImediaTOOL (%1) installiert.%nDieser Installer enthält die ältere Version @VERSION@, es gibt also nichts zu aktualisieren.
de.UpdTitle=MULTImediaTOOL aktualisieren
de.UpdText=Installierte Version: %1%nNeue Version: @VERSION@%n%nHeruntergeladene Dateien, Transkripte und Einstellungen bleiben erhalten.%nWenn MULTImediaTOOL geöffnet ist, wird es für die Aktualisierung geschlossen.%n%nKlicke auf Weiter, um zu aktualisieren.
de.Reinstall=MULTImediaTOOL @VERSION@ ist bereits installiert.%n%nDu kannst es erneut installieren, z. B. wenn etwas nicht mehr funktioniert. Dateien und Einstellungen bleiben erhalten.%n%nKlicke auf Weiter, um fortzufahren.
de.ReadyTitle=Bereit zur Aktualisierung
de.ReadyDesc=MULTImediaTOOL %1 wird auf Version @VERSION@ aktualisiert.
de.ReadyText=Klicke auf Aktualisieren, um zu beginnen, oder auf Zurück.
de.UpdButton=Aktualisieren
de.Updating=Aktualisierung
de.UpdWait=Bitte warte, während MULTImediaTOOL aktualisiert wird.
de.DoneTitle=MULTImediaTOOL wurde auf Version @VERSION@ aktualisiert
de.DoneText=Die Aktualisierung ist abgeschlossen. Klicke auf Fertigstellen, um den Installer zu schließen.
es.RunApp=Abrir MULTImediaTOOL
es.Newer=En este equipo ya hay una versión más reciente de MULTImediaTOOL (%1).%nEste instalador tiene la versión anterior @VERSION@, así que no hay nada que actualizar.
es.UpdTitle=Actualización de MULTImediaTOOL
es.UpdText=Versión instalada: %1%nVersión nueva: @VERSION@%n%nLos archivos descargados, las transcripciones y los ajustes se conservarán.%nSi MULTImediaTOOL está abierto, se cerrará durante la actualización.%n%nHaz clic en Siguiente para actualizar.
es.Reinstall=MULTImediaTOOL @VERSION@ ya está instalado.%n%nPuedes volver a instalarlo, p. ej. si algo ha dejado de funcionar. Los archivos y ajustes se conservarán.%n%nHaz clic en Siguiente para continuar.
es.ReadyTitle=Listo para actualizar
es.ReadyDesc=MULTImediaTOOL %1 se actualizará a la versión @VERSION@.
es.ReadyText=Haz clic en Actualizar para empezar o en Atrás para volver.
es.UpdButton=Actualizar
es.Updating=Actualizando
es.UpdWait=Espera mientras se actualiza MULTImediaTOOL.
es.DoneTitle=MULTImediaTOOL se ha actualizado a la versión @VERSION@
es.DoneText=La actualización ha terminado. Haz clic en Finalizar para cerrar el instalador.
fr.RunApp=Lancer MULTImediaTOOL
fr.Newer=Une version plus récente de MULTImediaTOOL (%1) est déjà installée sur cet ordinateur.%nCe programme d’installation contient l’ancienne version @VERSION@, il n’y a donc rien à mettre à jour.
fr.UpdTitle=Mise à jour de MULTImediaTOOL
fr.UpdText=Version installée : %1%nNouvelle version : @VERSION@%n%nLes fichiers téléchargés, transcriptions et réglages seront conservés.%nSi MULTImediaTOOL est ouvert, il sera fermé pendant la mise à jour.%n%nCliquez sur Suivant pour mettre à jour.
fr.Reinstall=MULTImediaTOOL @VERSION@ est déjà installé.%n%nVous pouvez le réinstaller, par exemple si quelque chose ne fonctionne plus. Les fichiers et réglages seront conservés.%n%nCliquez sur Suivant pour continuer.
fr.ReadyTitle=Prêt pour la mise à jour
fr.ReadyDesc=MULTImediaTOOL %1 sera mis à jour vers la version @VERSION@.
fr.ReadyText=Cliquez sur Mettre à jour pour commencer, ou sur Précédent pour revenir.
fr.UpdButton=Mettre à jour
fr.Updating=Mise à jour
fr.UpdWait=Veuillez patienter pendant la mise à jour de MULTImediaTOOL.
fr.DoneTitle=MULTImediaTOOL a été mis à jour vers la version @VERSION@
fr.DoneText=La mise à jour est terminée. Cliquez sur Terminer pour fermer le programme d’installation.
it.RunApp=Avvia MULTImediaTOOL
it.Newer=Su questo computer è già installata una versione più recente di MULTImediaTOOL (%1).%nQuesto programma di installazione contiene la versione precedente @VERSION@, quindi non c’è nulla da aggiornare.
it.UpdTitle=Aggiornamento di MULTImediaTOOL
it.UpdText=Versione installata: %1%nNuova versione: @VERSION@%n%nI file scaricati, le trascrizioni e le impostazioni verranno mantenuti.%nSe MULTImediaTOOL è aperto, verrà chiuso durante l’aggiornamento.%n%nFai clic su Avanti per aggiornare.
it.Reinstall=MULTImediaTOOL @VERSION@ è già installato.%n%nPuoi installarlo di nuovo, ad es. se qualcosa ha smesso di funzionare. File e impostazioni verranno mantenuti.%n%nFai clic su Avanti per continuare.
it.ReadyTitle=Pronto per l’aggiornamento
it.ReadyDesc=MULTImediaTOOL %1 verrà aggiornato alla versione @VERSION@.
it.ReadyText=Fai clic su Aggiorna per iniziare o su Indietro per tornare.
it.UpdButton=Aggiorna
it.Updating=Aggiornamento
it.UpdWait=Attendi mentre MULTImediaTOOL viene aggiornato.
it.DoneTitle=MULTImediaTOOL è stato aggiornato alla versione @VERSION@
it.DoneText=Aggiornamento completato. Fai clic su Fine per chiudere il programma di installazione.
pt.RunApp=Abrir o MULTImediaTOOL
pt.Newer=Uma versão mais nova do MULTImediaTOOL (%1) já está instalada neste computador.%nEste instalador tem a versão anterior @VERSION@, então não há nada para atualizar.
pt.UpdTitle=Atualização do MULTImediaTOOL
pt.UpdText=Versão instalada: %1%nNova versão: @VERSION@%n%nOs arquivos baixados, as transcrições e as configurações serão mantidos.%nSe o MULTImediaTOOL estiver aberto, ele será fechado durante a atualização.%n%nClique em Avançar para atualizar.
pt.Reinstall=O MULTImediaTOOL @VERSION@ já está instalado.%n%nVocê pode instalá-lo de novo, por exemplo, se algo parou de funcionar. Arquivos e configurações serão mantidos.%n%nClique em Avançar para continuar.
pt.ReadyTitle=Pronto para atualizar
pt.ReadyDesc=O MULTImediaTOOL %1 será atualizado para a versão @VERSION@.
pt.ReadyText=Clique em Atualizar para começar ou em Voltar para voltar.
pt.UpdButton=Atualizar
pt.Updating=Atualizando
pt.UpdWait=Aguarde enquanto o MULTImediaTOOL é atualizado.
pt.DoneTitle=O MULTImediaTOOL foi atualizado para a versão @VERSION@
pt.DoneText=A atualização foi concluída. Clique em Concluir para fechar o instalador.
uk.RunApp=Запустити MULTImediaTOOL
uk.Newer=На цьому комп’ютері вже встановлено новішу версію MULTImediaTOOL (%1).%nЦей інсталятор містить старішу версію @VERSION@, тож оновлювати нічого.
uk.UpdTitle=Оновлення MULTImediaTOOL
uk.UpdText=Встановлена версія: %1%nНова версія: @VERSION@%n%nЗавантажені файли, транскрипції та налаштування збережуться.%nЯкщо MULTImediaTOOL відкритий, його буде закрито на час оновлення.%n%nНатисніть Далі, щоб оновити.
uk.Reinstall=MULTImediaTOOL @VERSION@ уже встановлено.%n%nМожна встановити його повторно, напр. якщо щось перестало працювати. Файли й налаштування збережуться.%n%nНатисніть Далі, щоб продовжити.
uk.ReadyTitle=Готово до оновлення
uk.ReadyDesc=MULTImediaTOOL %1 буде оновлено до версії @VERSION@.
uk.ReadyText=Натисніть Оновити, щоб почати, або Назад, щоб повернутися.
uk.UpdButton=Оновити
uk.Updating=Оновлення
uk.UpdWait=Зачекайте, поки інсталятор оновлює MULTImediaTOOL.
uk.DoneTitle=MULTImediaTOOL оновлено до версії @VERSION@
uk.DoneText=Оновлення завершено. Натисніть Завершити, щоб закрити інсталятор.
cs.RunApp=Spustit MULTImediaTOOL
cs.Newer=V tomto počítači už je nainstalovaná novější verze MULTImediaTOOL (%1).%nTento instalátor obsahuje starší verzi @VERSION@, takže není co aktualizovat.
cs.UpdTitle=Aktualizace MULTImediaTOOL
cs.UpdText=Nainstalovaná verze: %1%nNová verze: @VERSION@%n%nStažené soubory, přepisy a nastavení zůstanou zachovány.%nPokud je MULTImediaTOOL otevřený, bude na dobu aktualizace zavřen.%n%nKlikněte na Další a aktualizujte.
cs.Reinstall=MULTImediaTOOL @VERSION@ je už nainstalovaný.%n%nMůžete ho nainstalovat znovu, např. když něco přestalo fungovat. Soubory a nastavení zůstanou zachovány.%n%nKlikněte na Další a pokračujte.
cs.ReadyTitle=Připraveno k aktualizaci
cs.ReadyDesc=MULTImediaTOOL %1 bude aktualizován na verzi @VERSION@.
cs.ReadyText=Klikněte na Aktualizovat pro zahájení, nebo na Zpět.
cs.UpdButton=Aktualizovat
cs.Updating=Aktualizace
cs.UpdWait=Počkejte, než se MULTImediaTOOL aktualizuje.
cs.DoneTitle=MULTImediaTOOL byl aktualizován na verzi @VERSION@
cs.DoneText=Aktualizace je dokončena. Klikněte na Dokončit a zavřete instalátor.
nl.RunApp=MULTImediaTOOL starten
nl.Newer=Op deze computer is al een nieuwere versie van MULTImediaTOOL (%1) geïnstalleerd.%nDit installatieprogramma bevat de oudere versie @VERSION@, er valt dus niets bij te werken.
nl.UpdTitle=MULTImediaTOOL bijwerken
nl.UpdText=Geïnstalleerde versie: %1%nNieuwe versie: @VERSION@%n%nGedownloade bestanden, transcripties en instellingen blijven bewaard.%nAls MULTImediaTOOL open is, wordt het tijdens het bijwerken gesloten.%n%nKlik op Volgende om bij te werken.
nl.Reinstall=MULTImediaTOOL @VERSION@ is al geïnstalleerd.%n%nJe kunt het opnieuw installeren, bijv. als iets niet meer werkt. Bestanden en instellingen blijven bewaard.%n%nKlik op Volgende om door te gaan.
nl.ReadyTitle=Klaar om bij te werken
nl.ReadyDesc=MULTImediaTOOL %1 wordt bijgewerkt naar versie @VERSION@.
nl.ReadyText=Klik op Bijwerken om te beginnen, of op Vorige om terug te gaan.
nl.UpdButton=Bijwerken
nl.Updating=Bijwerken
nl.UpdWait=Even geduld terwijl MULTImediaTOOL wordt bijgewerkt.
nl.DoneTitle=MULTImediaTOOL is bijgewerkt naar versie @VERSION@
nl.DoneText=Het bijwerken is voltooid. Klik op Voltooien om het installatieprogramma te sluiten.
tr.RunApp=MULTImediaTOOL'u başlat
tr.Newer=Bu bilgisayarda MULTImediaTOOL'un daha yeni bir sürümü (%1) zaten kurulu.%nBu yükleyicide eski @VERSION@ sürümü var, yani güncellenecek bir şey yok.
tr.UpdTitle=MULTImediaTOOL güncellemesi
tr.UpdText=Kurulu sürüm: %1%nYeni sürüm: @VERSION@%n%nİndirilen dosyalar, dökümler ve ayarlar korunacak.%nMULTImediaTOOL açıksa güncelleme süresince kapatılacak.%n%nGüncellemek için İleri'ye tıklayın.
tr.Reinstall=MULTImediaTOOL @VERSION@ zaten kurulu.%n%nÖrneğin bir şey çalışmayı bıraktıysa yeniden kurabilirsiniz. Dosyalar ve ayarlar korunacak.%n%nDevam etmek için İleri'ye tıklayın.
tr.ReadyTitle=Güncellemeye hazır
tr.ReadyDesc=MULTImediaTOOL %1, @VERSION@ sürümüne güncellenecek.
tr.ReadyText=Başlamak için Güncelle'ye, geri dönmek için Geri'ye tıklayın.
tr.UpdButton=Güncelle
tr.Updating=Güncelleniyor
tr.UpdWait=MULTImediaTOOL güncellenirken lütfen bekleyin.
tr.DoneTitle=MULTImediaTOOL @VERSION@ sürümüne güncellendi
tr.DoneText=Güncelleme tamamlandı. Yükleyiciyi kapatmak için Son'a tıklayın.
ja.RunApp=MULTImediaTOOL を起動
ja.Newer=このコンピューターには MULTImediaTOOL の新しいバージョン（%1）がすでにインストールされています。%nこのインストーラーは古いバージョン @VERSION@ のため、更新するものはありません。
ja.UpdTitle=MULTImediaTOOL の更新
ja.UpdText=インストール済みのバージョン：%1%n新しいバージョン：@VERSION@%n%nダウンロードしたファイル、文字起こし、設定はそのまま残ります。%nMULTImediaTOOL が開いている場合は、更新のあいだ閉じられます。%n%n更新するには［次へ］をクリックしてください。
ja.Reinstall=MULTImediaTOOL @VERSION@ はすでにインストールされています。%n%n動かなくなったときなどに再インストールできます。ファイルと設定はそのまま残ります。%n%n続けるには［次へ］をクリックしてください。
ja.ReadyTitle=更新の準備ができました
ja.ReadyDesc=MULTImediaTOOL %1 をバージョン @VERSION@ に更新します。
ja.ReadyText=［更新］をクリックすると開始します。戻るには［戻る］をクリックしてください。
ja.UpdButton=更新
ja.Updating=更新中
ja.UpdWait=MULTImediaTOOL を更新しています。しばらくお待ちください。
ja.DoneTitle=MULTImediaTOOL をバージョン @VERSION@ に更新しました
ja.DoneText=更新が完了しました。［完了］をクリックしてインストーラーを閉じてください。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "MULTImediaTOOL\*"; DestDir: "{app}"; Excludes: "\INSTALL.bat,\README.txt,shortcut.ps1,__pycache__"; Flags: recursesubdirs ignoreversion

[InstallDelete]
; foldery sprzed 1.8.0 (polskie nazwy); stary folder rozszerzenia zostaje, żeby już załadowana wtyczka dalej działała
Type: filesandordirs; Name: "{app}\1audio-to-text"
Type: filesandordirs; Name: "{app}\1twitter-yt-downloader"
Type: files; Name: "{app}\LICENCJE-INNYCH.txt"

[Icons]
Name: "{autoprograms}\MULTImediaTOOL"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\web\app.py"" --app"; WorkingDir: "{app}"; IconFilename: "{app}\web\static\icon.ico"; AppUserModelID: "MULTImediaTOOL.App"
Name: "{autodesktop}\MULTImediaTOOL"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\web\app.py"" --app"; WorkingDir: "{app}"; IconFilename: "{app}\web\static\icon.ico"; AppUserModelID: "MULTImediaTOOL.App"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\web\app.py"" --app"; WorkingDir: "{app}"; Description: "{cm:RunApp}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; pliki tworzone przez Pythona w trakcie działania; pobrane filmy, MP3 i teksty zostają
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\web"

[Code]
const
  UninstKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7E3B2C51-9A4D-4F0B-8C6E-2D5A1F9B3E70}_is1';

var
  OldVersion: String;

function IsUpdate(): Boolean;
begin
  Result := (OldVersion <> '') and (OldVersion <> '@VERSION@');
end;

function InitializeSetup(): Boolean;
var
  OldV, NewV: Int64;
begin
  Result := True;
  if not RegQueryStringValue(HKCU, UninstKey, 'DisplayVersion', OldVersion) then
    RegQueryStringValue(HKLM, UninstKey, 'DisplayVersion', OldVersion);
  if (OldVersion <> '') and StrToVersion(OldVersion, OldV) and StrToVersion('@VERSION@', NewV)
     and (ComparePackedVersion(OldV, NewV) > 0) then
  begin
    MsgBox(FmtMessage(CustomMessage('Newer'), [OldVersion]), mbInformation, MB_OK);
    Result := False;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Nvidia, Keep: String;
begin
  // stary Python znika w całości (inna wersja = inne biblioteki, resztki starych tylko by przeszkadzały);
  // biblioteki NVIDIA (CUDA), doinstalowane ręcznie do transkrypcji na karcie, wracają na miejsce
  Nvidia := ExpandConstant('{app}\python\Lib\site-packages\nvidia');
  Keep := ExpandConstant('{app}\nvidia-zachowane');
  if CurStep = ssInstall then
  begin
    if DirExists(Nvidia) and not DirExists(Keep) then
      RenameFile(Nvidia, Keep);
    DelTree(ExpandConstant('{app}\python'), True, True, True);
  end;
  if (CurStep = ssPostInstall) and DirExists(Keep) then
    RenameFile(Keep, Nvidia);
end;

procedure InitializeWizard();
begin
  if IsUpdate() then
  begin
    WizardForm.WelcomeLabel1.Caption := CustomMessage('UpdTitle');
    WizardForm.WelcomeLabel2.Caption := FmtMessage(CustomMessage('UpdText'), [OldVersion]);
  end
  else if OldVersion <> '' then
    WizardForm.WelcomeLabel2.Caption := CustomMessage('Reinstall');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  // przy aktualizacji folder i skróty zostają takie jak były
  Result := (OldVersion <> '') and ((PageID = wpSelectDir) or (PageID = wpSelectTasks));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if not IsUpdate() then
    exit;
  if CurPageID = wpReady then
  begin
    WizardForm.PageNameLabel.Caption := CustomMessage('ReadyTitle');
    WizardForm.PageDescriptionLabel.Caption := FmtMessage(CustomMessage('ReadyDesc'), [OldVersion]);
    WizardForm.ReadyLabel.Caption := CustomMessage('ReadyText');
    WizardForm.NextButton.Caption := CustomMessage('UpdButton');
  end;
  if CurPageID = wpInstalling then
  begin
    WizardForm.PageNameLabel.Caption := CustomMessage('Updating');
    WizardForm.PageDescriptionLabel.Caption := CustomMessage('UpdWait');
  end;
  if CurPageID = wpFinished then
  begin
    WizardForm.FinishedHeadingLabel.Caption := CustomMessage('DoneTitle');
    WizardForm.FinishedLabel.Caption := CustomMessage('DoneText');
  end;
end;
'''


def build_setup():
    """Instalator MULTImediaTOOL-Setup.exe (Inno Setup) z gotowego folderu dist/MULTImediaTOOL."""
    iscc = next((p for p in (Path.home() / "AppData/Local/Programs/Inno Setup 6/ISCC.exe",
                             Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe")) if p.exists()), None)
    if not iscc:
        print("Pomijam Setup.exe - brak Inno Setup (winget install JRSoftware.InnoSetup)")
        return
    iss = DIST / "MULTImediaTOOL.iss"
    version = re.search(r'^VERSION = "([\d.]+)"', (BASE / "web" / "app.py").read_text(encoding="utf-8"), re.M).group(1)
    iss.write_text(ISS.replace("@VERSION@", version), encoding="utf-8-sig")  # BOM, żeby Inno czytał polskie znaki
    sh(iscc, "/Q", iss)
    setup = DIST / f"MULTImediaTOOL-Setup-{version}.exe"
    print(f"Gotowe: {setup}  ({setup.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    # python build.py        -> paczka na Windows i na Maca
    # python build.py --mac  -> tylko na Maca i Linuksa
    if "--mac" not in sys.argv:
        main()
        build_setup()
    build_mac()
    build_mac("linux", ("install.sh",), LINUX_README)
