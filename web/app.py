"""MULTImediaTOOL - strona WWW: pobieranie (yt-dlp), MP4->MP3 (ffmpeg), transkrypcja (transcribe.py).

Start:  python web/app.py   ->  http://localhost:8000  (z innych urządzeń w sieci: http://<IP-komputera>:8000)
Hasło (zalecane na serwerze): ustaw zmienną MMT_PASSWORD, przeglądarka zapyta o login (dowolny) i hasło.
"""
import base64
import hmac
import ipaddress
import html as htmllib
import io
import itertools
import glob
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

from flask import Flask, Response, abort, jsonify, redirect, request, send_file, send_from_directory

BASE = Path(__file__).resolve().parent.parent


def writable(d):
    # nie tempfile: na Windows przy braku uprawnień ponawia próbę do 10 000 razy i wisi minutami
    probe = d / f".mmt-write-test-{os.getpid()}"
    try:
        probe.open("w").close()
        probe.unlink()
        return True
    except OSError:
        return False


# Zainstalowane np. w C:\Program Files (bez prawa zapisu) -> pliki trzymamy w folderze użytkownika.
DATA = BASE if writable(BASE) else Path.home() / "MULTImediaTOOL"
# Aplikacja na telefon (android/) podaje folder na pobrane pliki i losowy klucz: 127.0.0.1 widzą wszystkie aplikacje w telefonie.
ANDROID = os.environ.get("MMT_ANDROID")
KEY = os.environ.get("MMT_KEY")
MEDIA = Path(ANDROID or DATA)
GALLERY = os.environ.get("MMT_GALLERY")  # telefon: folder na filmy, który widzi galeria
DIRS = {"video": Path(GALLERY) if GALLERY else MEDIA / "video", "audio": MEDIA / "audio", "text": DATA / "transcribed"}
for d in DIRS.values():
    d.mkdir(parents=True, exist_ok=True)

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma", ".opus"}
MODELS = ("tiny", "base", "small", "medium", "large-v3-turbo")
LANGUAGES = ("", "en", "pl", "de", "es", "fr", "it", "pt", "uk", "cs", "nl", "tr", "ja")  # te same co języki programu

# Narzędzia: najpierw kopie leżące w projekcie (Windows), potem systemowe z PATH (np. serwer Linux).
ENV = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
local_bins = [str(p) for p in sorted(BASE.glob("ffmpeg*/bin"))] + [str(BASE / "tools"), str(BASE / "1twitter-yt-downloader")]  # stary folder: Mac po aktualizacji bez ponownego install.sh
ENV["PATH"] = os.pathsep.join(local_bins + [ENV.get("PATH", "")])
YTDLP = shutil.which("yt-dlp", path=ENV["PATH"])
FFMPEG = shutil.which("ffmpeg", path=ENV["PATH"])
TRANSCRIBER = BASE / "transcription" / "transcribe.py"
# Gdy serwer działa jako aplikacja (pythonw.exe, bez konsoli), transkrypcję i tak odpalamy zwykłym python.exe,
# bo pythonw nie ma porządnego stdout, z którego czytamy postęp.
_console_py = Path(sys.executable).with_name("python.exe")
PYTHON = str(_console_py) if Path(sys.executable).name.lower() == "pythonw.exe" and _console_py.exists() else sys.executable
YTDLP_CMD = [PYTHON, YTDLP] if ANDROID else [YTDLP]  # Android nie uruchamia programów z folderu aplikacji - skrypt idzie przez Pythona
FORMATS = ("video", "audio") if ANDROID else ("video", "audio", "text")  # na telefonie nie ma transkrypcji
LEN = "s" if os.name == "nt" else "B"  # limit długości nazwy pliku: Windows liczy znaki, reszta bajty (litera japońska to 3)

PASSWORD = os.environ.get("MMT_PASSWORD")
VERSION = "1.8.10"  # jedyne miejsce z numerem wersji - bierze go stąd też instalator i stopka strony
LOCAL_APP = "--app" in sys.argv  # program na tym komputerze (okno), a nie serwer dla telefonów
MAC = sys.platform == "darwin"


# Okienka systemowe (menu przy zegarku, powiadomienia) mówią językiem systemu - strona ma własny przełącznik.
# (pokaż, zakończ, tło: tytuł, tło: tekst, pytanie przy zamykaniu, gotowe, nie udało się)
SYS_TEXT = {
    "pl": ("Pokaż MULTImediaTOOL", "Zakończ", "MULTImediaTOOL działa w tle", "Pobieranie trwa dalej - program jest przy zegarku.",
           "Trwa pobieranie lub transkrypcja. Zamknąć program i przerwać zadania?", "Gotowe", "Nie udało się"),
    "en": ("Show MULTImediaTOOL", "Quit", "MULTImediaTOOL is running in the background", "Downloads continue - the app is in the system tray.",
           "A download or transcription is running. Close the app and stop it?", "Done", "Failed"),
    "de": ("MULTImediaTOOL anzeigen", "Beenden", "MULTImediaTOOL läuft im Hintergrund", "Der Download läuft weiter - das Programm ist neben der Uhr.",
           "Ein Download oder eine Transkription läuft. Programm schließen und abbrechen?", "Fertig", "Fehlgeschlagen"),
    "es": ("Mostrar MULTImediaTOOL", "Salir", "MULTImediaTOOL sigue en segundo plano", "La descarga continúa: el programa está junto al reloj.",
           "Hay una descarga o transcripción en curso. ¿Cerrar el programa y detenerla?", "Listo", "Ha fallado"),
    "fr": ("Afficher MULTImediaTOOL", "Quitter", "MULTImediaTOOL tourne en arrière-plan", "Le téléchargement continue : le programme est près de l'horloge.",
           "Un téléchargement ou une transcription est en cours. Fermer le programme et l'arrêter ?", "Terminé", "Échec"),
    "it": ("Mostra MULTImediaTOOL", "Esci", "MULTImediaTOOL è in background", "Il download continua: il programma è accanto all'orologio.",
           "È in corso un download o una trascrizione. Chiudere il programma e interromperlo?", "Fatto", "Non riuscito"),
    "pt": ("Mostrar MULTImediaTOOL", "Sair", "MULTImediaTOOL está em segundo plano", "O download continua – o programa está perto do relógio.",
           "Há um download ou transcrição em andamento. Fechar o programa e interromper?", "Pronto", "Falhou"),
    "uk": ("Показати MULTImediaTOOL", "Вийти", "MULTImediaTOOL працює у фоні", "Завантаження триває – програма біля годинника.",
           "Триває завантаження або транскрипція. Закрити програму й зупинити?", "Готово", "Не вдалося"),
    "cs": ("Zobrazit MULTImediaTOOL", "Ukončit", "MULTImediaTOOL běží na pozadí", "Stahování pokračuje – program je u hodin.",
           "Probíhá stahování nebo přepis. Zavřít program a zastavit je?", "Hotovo", "Nepodařilo se"),
    "nl": ("MULTImediaTOOL tonen", "Afsluiten", "MULTImediaTOOL draait op de achtergrond", "De download gaat door – het programma staat bij de klok.",
           "Er loopt een download of transcriptie. Programma sluiten en stoppen?", "Klaar", "Mislukt"),
    "tr": ("MULTImediaTOOL'u göster", "Çık", "MULTImediaTOOL arka planda çalışıyor", "İndirme sürüyor – program saatin yanında.",
           "Bir indirme veya döküm sürüyor. Program kapatılıp durdurulsun mu?", "Bitti", "Başarısız"),
    "ja": ("MULTImediaTOOL を表示", "終了", "MULTImediaTOOL はバックグラウンドで動作中", "ダウンロードは続いています。アプリは時計の横にあります。",
           "ダウンロードまたは文字起こしの実行中です。アプリを閉じて中止しますか？", "完了", "失敗"),
}
WIN_LANG = {0x15: "pl", 0x09: "en", 0x07: "de", 0x0A: "es", 0x0C: "fr", 0x10: "it", 0x16: "pt",
            0x22: "uk", 0x05: "cs", 0x13: "nl", 0x1F: "tr", 0x11: "ja"}  # główny identyfikator języka Windows


def system_lang():
    try:
        if os.name == "nt":
            import ctypes
            return WIN_LANG.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
        import locale
        code = (locale.getlocale()[0] or os.environ.get("LANG", ""))[:2].lower()
        return code if code in SYS_TEXT else "en"
    except Exception:
        return "en"


SYS_LANG = system_lang()
SYS_KEYS = ("show", "quit", "bg_title", "bg_text", "ask_close", "done", "failed")


def sys_text(key):
    """Tekst okienka systemowego w języku wybranym w programie (Ustawienia → Język), a gdy "auto" - w języku systemu."""
    return SYS_TEXT[settings.get("uilang") or SYS_LANG][SYS_KEYS.index(key)]


def downloads_dir():
    """Folder Pobrane użytkownika (także gdy przeniesiony np. na D:)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
            return Path(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
    except Exception:
        pass
    try:  # Linux: folder wg języka systemu (np. ~/Pobrane)
        d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
        if d and d != str(Path.home()) and Path(d).is_dir():
            return Path(d)
    except Exception:
        pass
    return Path.home() / "Downloads"

def data_file(name, old):
    """Plik danych; stara polska nazwa (sprzed 1.8.0) przechodzi na nową przy pierwszym starcie."""
    new = DATA / name
    if not new.exists():
        try:
            (DATA / old).rename(new)
        except OSError:
            pass  # brak starego pliku = świeża instalacja
    return new


SETTINGS = data_file("settings.json", "ustawienia.json")
DEFAULT_DIRS = dict(DIRS)


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


settings = load_settings()


# proxy z Ustawień: serwisy widzą adres proxy zamiast adresu tego komputera
PROXY_RE = re.compile(r"^(https?|socks4a?|socks5h?)://[^\s/?#]+$")
PROXY_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def apply_settings():
    """Foldery wideo/audio z ustawień (np. D:\\Filmy); niedostępny folder (odłączony dysk) -> domyślny."""
    for kind in ("video", "audio"):
        try:
            DIRS[kind] = Path(settings[kind]) if settings.get(kind) else DEFAULT_DIRS[kind]
            DIRS[kind].mkdir(parents=True, exist_ok=True)
        except OSError:
            DIRS[kind] = DEFAULT_DIRS[kind]
    # proxy dla wszystkiego, co program uruchamia (yt-dlp, ffmpeg, pobieranie modeli); bez proxy - jak w systemie
    p = settings.get("proxy", "")
    want = {**{v: p for v in PROXY_ENV}, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"} if p else {}
    for v in (*PROXY_ENV, "NO_PROXY", "no_proxy"):
        if (val := want.get(v, os.environ.get(v))) is None:
            ENV.pop(v, None)
        else:
            ENV[v] = val


apply_settings()


def playlist_dir():
    """Playlisty: folder z ustawień; domyślnie Pobrane w programie, a biblioteka audio na serwerze."""
    if settings.get("playlists"):
        return Path(settings["playlists"])
    return downloads_dir() if LOCAL_APP else DIRS["audio"]


def audio_ext():
    # na Macu do wyboru AAC (.m4a, natywny format Apple); Windows zawsze MP3
    return "m4a" if MAC and settings.get("audio_format") == "m4a" else "mp3"


def move_to_gallery():
    """Do 1.8.8 filmy na telefonie leżały w Pobranych, gdzie galeria ich nie pokazywała."""
    old = MEDIA / "video"
    for f in [p for p in old.rglob("*") if p.suffix.lower() in VIDEO_EXTS]:
        dst = DIRS["video"] / f.relative_to(old)
        try:
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                f.rename(dst)
        except OSError as e:
            print("galeria:", e.strerror, flush=True)  # film zostaje tam, gdzie był


if GALLERY:
    move_to_gallery()

app = Flask(__name__)

# ---------------- kolejka zadań (2 naraz; transkrypcja zawsze pojedynczo, żeby nie zarżnąć CPU/GPU) ----------------
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # bez wyskakujących konsol
ACTIVE = ("w trakcie", "w kolejce")
jobs = []  # lista zadań (z linkami i dziennikiem) żyje tylko w pamięci - po zamknięciu programu nie zostaje po niej ślad
for _old in ("history.json", "history.tmp", "historia.json", "historia.tmp"):  # do 1.8.8 historia leżała na dysku
    try:
        (DATA / _old).unlink(missing_ok=True)
    except OSError:
        pass
job_queue = queue.Queue()
job_ids = itertools.count(int(time.time()))  # po ponownym uruchomieniu numery się nie powtarzają (strona pamięta swoje)
procs = {}  # id zadania -> trwające procesy (osobno, bo zadanie idzie do JSON-a); kilka, gdy utwory idą równolegle
dests = {}  # id zadania -> pliki, które yt-dlp właśnie zapisuje (po anulowaniu sprzątamy tylko swoje .part)
JOB_WORKERS, TRACK_WORKERS = 2, 3  # zadania naraz / utwory playlisty naraz (więcej = YouTube zaczyna blokować)
quiet = threading.local()  # utwór w równoległej playliście: postęp liczy playlista, nie pojedynczy proces


class JobFailed(Exception):
    pass


class Cancelled(JobFailed):
    pass


def add_job(title, work):
    """work(job) wykonuje kroki i zwraca listę wynikowych plików (Path)."""
    job = {"id": next(job_ids), "title": title, "status": "w kolejce", "stage": "", "log": [], "files": [],
           "created": time.time()}
    jobs.append(job)
    finished = [j for j in jobs if j["status"] not in ACTIVE]  # czekających i trwających nie ruszamy - znikłyby z listy
    for j in finished[:max(0, len(jobs) - 30)]:
        jobs.remove(j)
    job_queue.put((job, work))
    return job


def kill_tree(proc):
    """yt-dlp uruchamia ffmpeg - zabijamy oba, inaczej ffmpeg dalej mieli w tle."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # cała grupa - run() daje każdemu procesowi własną sesję
        except (ProcessLookupError, PermissionError):  # już się skończył (Mac zgłasza to jako brak uprawnień)
            pass


def quit_server(*_):
    """Koniec programu razem z tym, co uruchomił (yt-dlp, ffmpeg)."""
    for proc in [p for ps in list(procs.values()) for p in list(ps)]:
        kill_tree(proc)
    os._exit(0)


def progress(job):
    """Postęp całego zadania w % (-1 = trwa, ale bez znanego %); przy playliście liczy całość, nie jeden utwór."""
    pct = job.get("pct", -1)
    if part := job.get("part"):
        return ((part[0] - 1) + max(pct, 0) / 100) / part[1] * 100
    return pct


def run(job, args, stage, check=True, timeout=None):
    if job.get("cancel"):
        raise Cancelled("Anulowano")
    if not getattr(quiet, "on", False):
        job["stage"], job["pct"] = stage, -1
    try:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace", env=ENV, cwd=BASE, creationflags=NO_WINDOW,
                                start_new_session=True)  # dla kill_tree; Windows to ignoruje
    except OSError as e:
        raise JobFailed(f"Nie udało się uruchomić: {e}")
    procs.setdefault(job["id"], set()).add(proc)
    if job.get("cancel"):  # anulowane w chwili startu
        kill_tree(proc)
    # strażnik: zawieszony proces (np. yt-dlp przy jednym utworze) nie blokuje całej kolejki
    expired = threading.Event()
    timer = threading.Timer(timeout, lambda: (expired.set(), kill_tree(proc))) if timeout else None
    if timer:
        timer.start()
    try:
        for line in proc.stdout:  # tryb tekstowy zamienia \r na \n, więc paski postępu też przychodzą liniami
            if line.strip():
                job["log"].append(line.rstrip())
                del job["log"][:-300]
                if m := re.match(r"\[download\] Destination: (.+)", line):
                    dests.setdefault(job["id"], set()).add(m[1].strip())
                if getattr(quiet, "on", False):
                    pass
                elif m := re.search(r"Downloading item (\d+) of (\d+)", line):  # playlista/podcast z yt-dlp
                    job["part"], job["pct"] = (int(m[1]), int(m[2])), 0
                elif m := re.search(r"(\d{1,3}(?:\.\d+)?)%", line):
                    job["pct"] = min(100.0, float(m[1]))
        code = proc.wait()
    finally:
        procs.get(job["id"], set()).discard(proc)
        if timer:
            timer.cancel()
    if expired.is_set() and not job.get("cancel"):
        job["log"].append(f"{stage}: przerwano po {timeout // 60} min bez końca")
    if job.get("cancel"):
        raise Cancelled("Anulowano")
    if code != 0 and check:
        raise JobFailed(f"{stage}: nie powiodło się")
    return code


def as_file(path):
    for kind, root in DIRS.items():
        if root.resolve() in path.resolve().parents:
            return {"kind": kind, "name": path.resolve().relative_to(root.resolve()).as_posix()}
    raise ValueError(path)


def remove_partials(job):
    """Po anulowaniu: niedokończone pliki yt-dlp (.part, .ytdl, fragmenty) tego zadania - inaczej zostają setki MB śmieci.
    Tylko te, które yt-dlp zgłosił w tym zadaniu: drugie zadanie pobierające obok nie traci swoich."""
    for dest in dests.pop(job["id"], ()):
        d = BASE / dest  # yt-dlp podaje pełną ścieżkę; względną liczymy od folderu programu (cwd procesu)
        for f in [d.with_name(d.name + ".part"), d.with_name(d.name + ".ytdl"), *d.parent.glob(glob.escape(d.name) + ".part-Frag*")]:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass


ytdlp_lock = threading.Lock()
ytdlp_checked = [0.0]


def update_ytdlp(job):
    """yt-dlp -U raz na 6 godzin, a nie przy każdym zadaniu: dwa naraz na Windows = podmiana pliku w trakcie pobierania.
    Inne zadania czekają na koniec aktualizacji (zamek)."""
    with ytdlp_lock:
        if time.time() - ytdlp_checked[0] > 6 * 3600:
            run(job, [*YTDLP_CMD, "-U"], "Aktualizacja yt-dlp", check=False)
            ytdlp_checked[0] = time.time()


on_job_done = None  # w programie na komputerze: powiadomienie Windows (ustawiane przy starcie okna)


def worker():
    while True:
        job, work = job_queue.get()
        if job.get("cancel"):  # anulowane jeszcze w kolejce
            continue
        job["status"], job["started"] = "w trakcie", time.time()
        try:
            job["files"] = [as_file(p) for p in work(job)]
            job["status"] = "gotowe"
        except Cancelled:
            remove_partials(job)
            job["status"] = "anulowane"
        except Exception as e:
            job["log"].append(str(e))
            job["status"] = "błąd"
        dests.pop(job["id"], None)
        if on_job_done:
            try:
                on_job_done(job)
            except Exception:
                pass  # powiadomienie to dodatek - nie może zatrzymać kolejki


for _ in range(JOB_WORKERS):
    threading.Thread(target=worker, daemon=True).start()

# ---------------- kroki ----------------


# -N 8: 8 kawałków filmu naraz (zmierzone 2026-12-17: YouTube 1080p 34,8 s -> 27,9 s, TED/HLS 14,7 s -> 12,1 s)
YT_ARGS = ["--extractor-args", "youtube:player_client=tv,web_safari,web_embedded", "-N", "8"]
# równa głośność jak w serwisach z muzyką (-14 LUFS) - piosenki z playlisty nie skaczą głośnością w aucie
LOUDNORM = ["-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100"]
CODEC = {"mp3": ["-c:a", "libmp3lame", "-q:a", "0"], "m4a": ["-c:a", "aac", "-b:a", "256k"]}


def loud():
    return settings.get("loudnorm", True)  # wyłącznik w Ustawieniach


# W pliku zostaje tytuł, autor, data i okładka. Znika to, co mówi, skąd i kiedy go pobrano: link, opis (pełen linków),
# kategoria serwisu i jego podpisy w ścieżkach ("ISO Media file produced by ...").
META_ARGS = ["--embed-metadata", "--no-mtime",
             "--parse-metadata", ":(?P<meta_purl>)(?P<meta_comment>)(?P<meta_description>)(?P<meta_synopsis>)",
             "--parse-metadata", "%(genre|)s:(?P<meta_genre>.*)"]
META_PPA = "Metadata:-metadata creation_time= -metadata:s creation_time= -metadata:s handler_name= -metadata:s vendor_id="
# Tagi, które zostają w muzyce (ID3 i MP4); reszta - linki, komentarze, identyfikatory z cudzych plików - znika.
KEEP_TAGS = {"TIT2", "TPE1", "TPE2", "TALB", "TRCK", "TPOS", "TDRC", "TYER", "TCON", "TCOM", "APIC", "USLT", "CHAP", "CTOC",
             "\xa9nam", "\xa9ART", "aART", "\xa9alb", "trkn", "disk", "\xa9day", "\xa9gen", "\xa9wrt", "covr", "\xa9lyr"}


def clean_tags(path):
    """Zostawia w pliku tylko tagi z KEEP_TAGS. Pliku, którego nie umiemy odczytać, nie ruszamy."""
    from mutagen import File, MutagenError
    try:
        f = File(path)
        if f is None or not f.tags or path.suffix not in (".mp3", ".m4a", ".mp4"):
            return
        for key in [k for k in f.tags if k[:4] not in KEEP_TAGS]:
            del f.tags[key]
        if path.suffix == ".mp3":
            f.tags.update_to_v23()  # inaczej rok ginie przy zapisie w starszej wersji tagów
            f.save(v2_version=3)
        else:
            f.save()
    except MutagenError as e:
        print("tagi:", type(e).__name__, flush=True)


def audio_args(ext):
    """Najlepsza jakość, równa głośność, tytuł/wykonawca i okładka przycięta do kwadratu (jak w telefonie i w aucie)."""
    return ["-x", "--audio-format", ext, "--audio-quality", "0",
            "--ppa", "ExtractAudio:" + " ".join(CODEC[ext] + (LOUDNORM if loud() else [])),
            *META_ARGS, "--ppa", META_PPA, "--embed-thumbnail", "--convert-thumbnails", "jpg",
            "--ppa", 'ThumbnailsConvertor:-vf "crop=min(iw\\,ih):min(iw\\,ih)"']


def not_converted(job):
    """Pliki, które yt-dlp zostawił bez przekodowania (źródło już było MP3) - im głośność wyrównujemy osobno."""
    return {Path(m[1]).name for line in job["log"] if (m := re.search(r"Not converting audio (.+?); file is already", line))}


def normalize(job, path):
    if not loud():
        return
    tmp = path.with_name(path.name + ".part")
    try:
        code = run(job, [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0", "-c:v", "copy",
                         *CODEC[path.suffix[1:]], *LOUDNORM, "-id3v2_version", "3", "-f", "mp3" if path.suffix == ".mp3" else "mp4",
                         str(tmp)], "Wyrównuję głośność", check=False, timeout=1800)
        if code == 0:
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def lyrics(artist, title, seconds=0, strict=False):
    """Tekst piosenki z darmowej bazy LRCLIB. strict: tylko dokładne trafienie (wykonawca+tytuł+długość)."""
    head = {"User-Agent": f"MULTImediaTOOL {VERSION}"}  # LRCLIB prosi o nazwę programu
    q = {"artist_name": artist.split(",")[0], "track_name": title, **({"duration": round(seconds)} if seconds else {})}
    try:
        hit = json.loads(fetch("https://lrclib.net/api/get?" + urllib.parse.urlencode(q), headers=head))
        return hit.get("albumName") or "", hit.get("plainLyrics") or ""
    except Exception:
        if strict:
            return "", ""
    try:
        hits = json.loads(fetch("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": f"{artist} {title}"}), headers=head))
        hit = next(h for h in hits if h.get("plainLyrics") and title.casefold() in h["trackName"].casefold())
        return hit.get("albumName") or "", hit["plainLyrics"]
    except Exception:
        return "", ""


def write_tags(path, t, number=None):
    """Wykonawca, tytuł, album, numer, okładka i tekst w pliku (MP3: ID3v2.3 - Eksplorator i radia w autach; M4A: tagi Apple)."""
    from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, TRCK, USLT, ID3NoHeaderError
    from mutagen.mp4 import MP4, MP4Cover
    cover = b""
    if t.get("cover"):
        try:
            cover = fetch(t["cover"], raw=True)
        except Exception:
            pass  # zostaje okładka z YouTube
    if path.suffix == ".mp3":
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        for frame, value in ((TPE1, t.get("artist")), (TIT2, t.get("title")), (TALB, t.get("album")),
                             (TRCK, str(number) if number else "")):
            if value:
                tags.setall(frame.__name__, [frame(encoding=3, text=value)])
        if cover:
            tags.setall("APIC", [APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=cover)])
        if t.get("lyrics"):
            tags.setall("USLT", [USLT(encoding=3, lang="XXX", desc="", text=t["lyrics"])])
        tags.save(path, v2_version=3)
    else:
        tags = MP4(path)
        for key, value in (("\xa9ART", t.get("artist")), ("\xa9nam", t.get("title")), ("\xa9alb", t.get("album")),
                           ("\xa9lyr", t.get("lyrics"))):
            if value:
                tags[key] = [value]
        if number:
            tags["trkn"] = [(number, 0)]
        if cover:
            tags["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]
        tags.save()
    clean_tags(path)


def song_from_title(text):
    """'Wykonawca - Tytuł (Official Video)' -> (wykonawca, tytuł); bez myślnika -> ('', tekst)."""
    text = re.sub(r"\s*[(\[][^)\]]*(official|video|audio|lyric|tekst|teledysk|hd|4k)[^)\]]*[)\]]", "", text, flags=re.I).strip()
    parts = re.split(r"\s+[-–—]\s+", text, maxsplit=1)
    return (parts[0].strip(), parts[1].strip()) if len(parts) == 2 else ("", text)


def add_lyrics_from_title(path, seconds):
    """Pojedyncza piosenka z YouTube: jeśli LRCLIB zna dokładnie taki utwór (z długością), dopisujemy tekst i porządne tagi."""
    from mutagen import File
    try:
        title = (File(path, easy=True) or {}).get("title", [""])[0]
    except Exception:
        return
    artist, name = song_from_title(title)
    if not artist:
        return
    album, text = lyrics(artist, name, seconds, strict=True)
    if text:  # trafienie potwierdza, że to piosenka - wtedy też czyste tagi i okładka płyty zamiast kadru z filmu
        t = fill_tags({"artist": artist, "title": name, "seconds": seconds, "album": album, "cover": ""})
        write_tags(path, {**t, "lyrics": text})


COMPILATION_RE = re.compile(r"\b(full album|album|mix|tracklist|playlist|sk[łl]adanka|greatest hits|best of|ost|soundtrack|compilation)\b", re.I)


def is_compilation(info):
    """Składanka piosenek (dzielimy po rozdziałach), a nie podcast/wywiad: krótkie rozdziały i muzyka albo 'album/mix' w tytule."""
    ch = info.get("chapters") or []
    return (len(ch) >= 2 and all(c["end_time"] - c["start_time"] <= 720 for c in ch)
            and ("Music" in (info.get("categories") or []) or bool(COMPILATION_RE.search(info.get("title") or ""))))


def split_compilation(job, path, info, chunks_dir):
    """Rozdziały pocięte przez yt-dlp -> folder o nazwie składanki, każdy utwór z tytułem, numerem i tekstem."""
    chunks = sorted(chunks_dir.glob(f"*{path.suffix}"))
    if not chunks:
        return [path]
    folder = path.parent / safe_name(info.get("title") or path.stem)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n, chunk in enumerate(chunks, 1):
        dst = folder / chunk.name
        shutil.move(str(chunk), dst)
        section = re.sub(r"^\d+ - ", "", chunk.stem)
        artist, title = song_from_title(section)
        t = {"artist": artist, "title": title, "album": info.get("title")}
        if artist:
            t["lyrics"] = lyrics(artist, title)[1]
        write_tags(dst, t, n)
        out.append(dst)
    path.unlink(missing_ok=True)  # cała składanka jest już w kawałkach
    job["log"].append(f"Podzielono na {len(out)} utworów: {folder.name}")
    return out
QUALITIES = ("720", "1080", "best")
TIME_RE = re.compile(r"^\d{1,2}(:\d{1,2}){0,2}$")
# strony tylko z dźwiękiem - "Wideo" nie ma tam sensu
AUDIO_ONLY_RE = re.compile(r"^https://([\w-]+\.)*(soundcloud\.com|bandcamp\.com|mixcloud\.com|music\.youtube\.com|podcasts\.apple\.com)/")
FEED_RE = re.compile(r"podcasts\.apple\.com|rss|feed|\.xml\b", re.I)
APPLE_PODCAST_RE = re.compile(r"^https://podcasts\.apple\.com/.*/id(\d+)")
UA = {"User-Agent": "Mozilla/5.0"}


def net_open(req, timeout=30):
    """Połączenie z internetem przez proxy z Ustawień. SOCKS urllib nie obsługuje - wtedy błąd, a nie połączenie z Twojego adresu."""
    p = settings.get("proxy", "")
    if not p:
        return urllib.request.urlopen(req, timeout=timeout)
    if p.startswith("socks"):
        raise urllib.error.URLError("z proxy SOCKS to nie działa - wpisz proxy HTTP")
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": p, "https": p})).open(req, timeout=timeout)


def proxy_args():
    if not (p := settings.get("proxy")):
        return []
    # ffmpeg (fragmenty, transmisje) zna tylko proxy http://, a innego nie zgłasza, tylko łączy się wprost i zdradza adres.
    # Martwe proxy zatrzymuje go, zanim to zrobi.
    return ["--proxy", p] + ([] if p.startswith("http://") else ["--downloader-args", "ffmpeg_i:-http_proxy http://127.0.0.1:9"])


def fetch(url, raw=False, headers=UA):
    data = net_open(urllib.request.Request(url, headers=headers)).read()
    return data if raw else data.decode("utf-8")


def apple_podcast(url):
    """yt-dlp nie radzi sobie z Apple Podcasts: bierzemy kanał RSS (cały podcast) albo plik odcinka z publicznego API iTunes."""
    episode = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("i", [""])[0]
    try:
        found = json.loads(fetch(f"https://itunes.apple.com/lookup?id={APPLE_PODCAST_RE.match(url)[1]}"
                                 "&entity=podcastEpisode&limit=200"))["results"]
    except Exception as e:
        raise JobFailed(f"Nie udało się odczytać podcastu: {e}")
    if not episode:
        return found[0]["feedUrl"], None
    hit = next((r for r in found if str(r.get("trackId")) == episode), None)
    if not hit:
        raise JobFailed("Nie znalazłem tego odcinka (API iTunes zna tylko 200 najnowszych)")
    return hit["episodeUrl"], hit["trackName"]


def to_gallery(path, root):
    """Gotowy film -> folder galerii. Ten sam (nazwa i rozmiar) już tam jest = zostaje jeden; inny o tej samej nazwie -> "nazwa (2)"."""
    first = dst = DIRS["video"] / path.relative_to(root)
    n = 2
    while dst.exists():
        if dst.stat().st_size == path.stat().st_size:
            return dst
        dst, n = first.with_name(f"{first.stem} ({n}){first.suffix}"), n + 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(path, dst)
    return dst


def step_download(job, url, fmt="video", quality="1080", section="", cookies=False):
    """Pobiera z linku: wideo MP4 (z napisami PL/EN, jeśli są) albo muzykę (najlepsza jakość, równa głośność, tagi)."""
    if section and (settings.get("proxy") or "http://")[:7] != "http://":
        raise JobFailed("Fragment przez to proxy pobrałby się z Twojego adresu - wpisz proxy http:// albo pobierz całość")
    name = f"%(title).150{LEN}"
    if APPLE_PODCAST_RE.match(url):
        job["stage"] = "Szukam podcastu"
        url, title = apple_podcast(url)
        if title:  # plik odcinka nie ma tytułu - bierzemy go z Apple
            name = safe_name(title).replace("%", "%%")
    split = tempfile.mkdtemp(prefix="mmt-split-")
    # do folderu galerii Android wpuszcza tylko gotowe filmy, więc film powstaje obok i przechodzi tam na końcu
    root = Path(split) / "film" if GALLERY and fmt == "video" else DIRS["video" if fmt == "video" else "audio"]
    if section:  # fragment nie nadpisuje pobranej całości
        name += f" [{section.replace(':', '.')}]"
    # playlista/podcast -> własny folder i numeracja; pojedynczy plik -> prosto do biblioteki (puste pola znikają)
    out = str(root).replace("%", "%%") + "/%(playlist_title)s/%(playlist_index&{:03d} - |)s" + name + ".%(ext)s"
    # --ignore-errors: jeden niedostępny film nie przerywa playlisty; o sukcesie decydują pobrane pliki
    args = [*YTDLP_CMD, "--newline", "--no-playlist", "--ignore-errors", "--output-na-placeholder", "", *YT_ARGS, *proxy_args(), "-o", out]
    info_file = Path(split) / "info.jsonl"
    if fmt == "video":
        # h264 do 1080p gra wszędzie; "najlepsza" bierze też 4K (VP9/AV1, starsze komputery mogą nie dać rady)
        args += ["-S", ("res," if quality == "best" else f"res:{quality},") + "vcodec:h264,acodec:m4a",
                 "--merge-output-format", "mp4",
                 *META_ARGS, "--ppa", META_PPA]
        if not section:  # oficjalne napisy w MP4 (VLC, telefon, TV); we fragmencie byłyby z całego filmu, od złej sekundy
            args += ["--write-subs", "--sub-langs", "pl,en", "--embed-subs"]
    else:
        args += audio_args(audio_ext())
        if not section:  # rozdziały tniemy zawsze (szybkie), a zostawiamy tylko dla składanek piosenek
            args += ["--split-chapters", "--ppa", "SplitChapters:-map_chapters -1",  # inaczej utwór niesie rozdziały całej składanki
                     "-o", "chapter:" + split.replace("%", "%%") + f"/%(id)s/%(section_number)03d - %(section_title).120{LEN}.%(ext)s",
                     "--print-to-file", "after_move:%(.{filepath,id,title,categories,chapters,duration})j", str(info_file)]
    if section:
        args += ["--download-sections", f"*{section}", "--force-keyframes-at-cuts", "--no-embed-chapters"]  # rozdziały też są z całego filmu: telefon brał z nich długość
    if cookies:  # logowanie z Firefoksa (Instagram, Facebook, YouTube 18+); Chrome/Edge szyfrują ciasteczka nie do odczytu
        args += ["--cookies-from-browser", "firefox"]
    if FEED_RE.search(url):
        args += ["--playlist-items", "1-100"]  # shortcut: podcast to 100 najnowszych odcinków; więcej - dodać wybór w UI
    list_file = Path(split) / "files.txt"
    # -U: YouTube często zmienia zabezpieczenia, aktualny yt-dlp naprawia większość błędów 403
    update_ytdlp(job)
    try:
        run(job, [*args, "--print-to-file", "after_move:filepath", str(list_file), "--", url], "Pobieranie", check=False)
        try:
            paths = [p for p in (Path(x) for x in list_file.read_text(encoding="utf-8").splitlines() if x.strip()) if p.is_file()]
        except OSError:
            paths = []
        if not paths:
            raise JobFailed("Pobieranie: nie powiodło się")
        if fmt == "video":
            for p in paths:  # napisy są już w MP4; przy fragmencie yt-dlp zostawia jeszcze pliki .vtt obok
                for sub in p.parent.glob(glob.escape(p.stem) + ".*.vtt"):
                    sub.unlink(missing_ok=True)
                clean_tags(p)
            return [to_gallery(p, root) for p in paths] if GALLERY else paths
        skipped = not_converted(job)
        infos = {}
        if info_file.exists():
            infos = {i["filepath"]: i for i in map(json.loads, info_file.read_text(encoding="utf-8").splitlines())}
        files = []
        for p in paths:
            if p.name in skipped:
                normalize(job, p)
            info = infos.get(str(p), {})
            if is_compilation(info):
                files += split_compilation(job, p, info, Path(split) / info["id"])
            else:
                if "youtube" in url or "youtu.be" in url:
                    add_lyrics_from_title(p, info.get("duration") or 0)
                clean_tags(p)
                files.append(p)
        return files
    finally:
        list_file.unlink(missing_ok=True)
        shutil.rmtree(split, ignore_errors=True)


def safe_name(text):
    """Nazwa pliku/folderu bez znaków zakazanych w Windows (np. AC/DC -> AC_DC)."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")[:150]
    if LEN == "B":
        name = name.encode()[:150].decode(errors="ignore")
    name = name or "Playlista"
    # CON, NUL, COM1... to w Windows urządzenia, nie pliki - zapis "CON.mp3" znikał
    return "_" + name if re.match(r"(CON|PRN|AUX|NUL|COM\d|LPT\d)(\.|$)", name, re.I) else name


# ---------------- playlisty Spotify / Deezer / Apple Music: lista utworów -> szukanie na YouTube ----------------
# Każde źródło zwraca (nazwa, [{"artist", "title", "seconds", "album", "cover"}]) z publicznych stron - bez kont i kluczy.


def spotify_tracks(kind, sid):
    # shortcut: embed daje max 100 utworów; dla dłuższych playlist potrzebny klucz Spotify Web API (developer.spotify.com)
    html = fetch(f"https://open.spotify.com/embed/{kind}/{sid}")
    data = re.search(r'id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S).group(1)
    entity = json.loads(data)["props"]["pageProps"]["state"]["data"]["entity"]
    # okładkę ma tylko album; utwory z playlisty dostaną okładkę z Deezera (fill_tags)
    cover = max(entity.get("coverArt", {}).get("sources", []), key=lambda c: c.get("width") or 0, default={}).get("url")
    album = kind == "album"
    return entity["name"], [{"artist": t["subtitle"].replace("\xa0", " "), "title": t["title"], "seconds": t["duration"] / 1000,
                             "album": entity["name"] if album else "", "cover": cover if album else ""}
                            for t in entity["trackList"]]


def deezer_tracks(kind, did):
    info = json.loads(fetch(f"https://api.deezer.com/{kind}/{did}"))
    if "error" in info:
        raise JobFailed(str(info["error"].get("message")))
    tracks, url = [], f"https://api.deezer.com/{kind}/{did}/tracks?limit=500"
    while url:  # API oddaje utwory stronami
        page = json.loads(fetch(url))
        tracks += page["data"]
        url = page.get("next")
    return info["title"], [{"artist": t["artist"]["name"], "title": t["title"], "seconds": t["duration"],
                            "album": t.get("album", {}).get("title") or info["title"],
                            "cover": t.get("album", {}).get("cover_xl") or info.get("cover_xl")} for t in tracks]


def apple_tracks(url):
    # shortcut: strona Apple Music pokazuje część dużych playlist (np. 50); pełna lista wymaga klucza Apple Music API
    html = fetch(url)
    data = json.loads(re.search(r'id="serialized-server-data">(.*?)</script>', html, re.S).group(1))
    name = htmllib.unescape(re.search(r'<meta property="og:title" content="([^"]*)"', html).group(1))
    name = re.sub(r"\s+\S+\s+Apple\s+Music$", "", name)  # "... on Apple Music" / "... w Apple Music"

    def found(o):  # utwory to słowniki z wykonawcą, tytułem i długością - szukamy ich w całym JSON-ie strony
        if isinstance(o, dict):
            if {"artistName", "title", "duration"} <= o.keys():
                yield o
            else:
                for v in o.values():
                    yield from found(v)
        elif isinstance(o, list):
            for v in o:
                yield from found(v)

    def art(t):
        u = ((t.get("artwork") or {}).get("dictionary") or {}).get("url", "")
        return u.replace("{w}", "600").replace("{h}", "600").replace("{f}", "jpg")

    return name, [{"artist": t["artistName"], "title": t["title"], "seconds": t["duration"] / 1000, "album": "", "cover": art(t)}
                  for t in found(data)]


TRACKLISTS = [  # (wzór linku, nazwa źródła, funkcja z listą utworów)
    (re.compile(r"^https://open\.spotify\.com/(?:intl-[\w-]+/)?(playlist|album)/([A-Za-z0-9]+)"), "Spotify", spotify_tracks),
    (re.compile(r"^https://(?:www\.)?deezer\.com/(?:[a-z]{2}/)?(playlist|album)/(\d+)"), "Deezer", deezer_tracks),
    (re.compile(r"^(https://music\.apple\.com/[a-z]{2}/(?:playlist|album)/[^?#]+)"), "Apple Music", apple_tracks),
]
SHORT_LINK_RE = re.compile(r"^https://(link\.deezer\.com|deezer\.page\.link|spotify\.link)/")


def fill_tags(t):
    """Brakujące: album, okładka, a przy szukaniu po tytule także długość i poprawny wykonawca - z wyszukiwarki Deezera."""
    if t["album"] and t["cover"] and t["seconds"]:
        return t
    first = t["artist"].split(",")[0]
    norm = lambda x: re.sub(r"\W+", "", x.casefold())

    def same(h):  # Deezer potrafi przy "FE!N" oddać inną piosenkę tego wykonawcy - tytuł też musi pasować
        a, b = norm(t["title"]), norm(h["title"])
        return first.casefold() in h["artist"]["name"].casefold() and bool(a) and (a in b or b in a)

    hit = None  # najpierw dokładnie (wykonawca + tytuł), potem zwykłe wyszukiwanie
    for q in ([f'artist:"{first}" track:"{t["title"]}"', f'{first} {t["title"]}'] if t["artist"] else [t["title"]]):
        try:
            found = json.loads(fetch("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": q, "limit": 5})))["data"]
        except Exception:
            continue
        hit = next((h for h in found if same(h)), None) if t["artist"] else (found or [None])[0]
        if hit:
            break
    if not hit:
        return t  # nie znaleziono (albo inny utwór) - zostaje okładka z YouTube
    if not t["seconds"]:  # szukanie po tytule: bierzemy dane znalezionego utworu
        t = {**t, "artist": hit["artist"]["name"], "title": hit["title"], "seconds": hit["duration"]}
    return {**t, "album": t["album"] or hit["album"]["title"], "cover": t["cover"] or hit["album"]["cover_xl"]}


def song_name(t):
    """Nazwa pliku piosenki wg Ustawień: Wykonawca - Tytuł / Tytuł - Wykonawca / Tytuł."""
    order, a, ti = settings.get("name_order", "artist_title"), t["artist"], t["title"]
    return ti if not a or order == "title" else f"{ti} - {a}" if order == "title_artist" else f"{a} - {ti}"


def preview_one(query):
    """Co znajdzie szukanie po tytule: dane z Deezera (te same, które trafią do tagów) + mała okładka jako data URI."""
    a, ti = song_from_title(query)
    t = fill_tags({"artist": a, "title": ti, "seconds": 0, "album": "", "cover": ""})
    cover = ""
    u = urllib.parse.urlsplit(t["cover"] or "")
    if u.scheme == "https" and (u.hostname or "").endswith(".dzcdn.net"):  # tylko CDN Deezera
        try:
            cover = "data:image/jpeg;base64," + base64.b64encode(fetch(t["cover"].replace("/1000x1000-", "/120x120-"), raw=True)).decode()
        except Exception:
            pass
    return {"query": query, "found": bool(t["seconds"]), "artist": t["artist"], "title": t["title"],
            "seconds": t["seconds"], "album": t["album"], "cover": cover}


@app.post("/api/preview")
def preview():
    queries = [q.strip() for q in (request.json or {}).get("queries", []) if q.strip()][:30]
    with ThreadPoolExecutor(6) as pool:
        return jsonify(list(pool.map(preview_one, queries)))


def search_tracks(queries):
    """Szukanie bez linku: 'Wykonawca - Tytuł' albo sam tytuł, po jednym w linii."""
    return None, [{"artist": a, "title": t, "seconds": 0, "album": "", "cover": ""} for a, t in map(song_from_title, queries)]


def step_tracklist(job, source, read_tracks):
    """Utwory szukane na YouTube i zapisane jako muzyka z tagami, okładką i tekstem: playlista -> folder o jej nazwie,
    szukanie po tytułach -> prosto do biblioteki audio."""
    job["stage"] = "Czytam listę utworów"
    try:
        name, tracks = read_tracks()
    except JobFailed:
        raise
    except Exception as e:
        raise JobFailed(f"Nie udało się odczytać playlisty (czy jest publiczna?): {e}")
    if not tracks:
        raise JobFailed("Playlista jest pusta albo prywatna")
    folder = playlist_dir() / safe_name(name) if name else DIRS["audio"]
    folder.mkdir(parents=True, exist_ok=True)
    job["workdir"] = str(folder)
    job["log"].append(f"{name or 'Szukanie'}: {len(tracks)} utworów")
    update_ytdlp(job)
    ext = audio_ext()
    done, missing, finished = [], [], [0]
    lock = threading.Lock()

    def one(i, t):  # jeden utwór; TRACK_WORKERS takich naraz
        quiet.on = True
        try:
            dst, ok = track(i, t)
        finally:
            quiet.on = False
        with lock:
            (done if ok else missing).append(dst)
            finished[0] += 1
            job["part"], job["pct"] = (min(finished[0] + 1, len(tracks)), len(tracks)), 0
            job["stage"] = f"Utwory: {finished[0]}/{len(tracks)}"

    def track(i, t):
        if job.get("cancel"):
            raise Cancelled("Anulowano")
        t = fill_tags(t)
        query = f'{t["artist"]} - {t["title"]}' if t["artist"] else t["title"]
        number = f"{i:03d} - " if name and settings.get("track_numbers", True) else ""
        dst = folder / f"{number}{safe_name(song_name(t))}.{ext}"
        if dst.is_file():  # ponowne uruchomienie tej samej playlisty dociąga tylko brakujące
            return dst, True
        # najpierw wynik o długości zbliżonej do oryginału (omija wersje live, godzinne pętle), potem pierwszy z brzegu
        searches = [[f"ytsearch1:{query}"]]
        if t["seconds"]:
            searches.insert(0, [f"ytsearch5:{query}", "--match-filter", f"duration>{t['seconds'] - 30} & duration<{t['seconds'] + 30}"])
        for search in searches:
            run(job, [*YTDLP_CMD, "--newline", *YT_ARGS, *proxy_args(), *audio_args(ext), "--max-downloads", "1",
                      "-o", str(dst.with_suffix("")).replace("%", "%%") + ".%(ext)s", *search],
                f"Utwór {i}/{len(tracks)}: {query}", check=False, timeout=600)
            if dst.is_file():
                break
        if not dst.is_file():
            return dst, False
        if dst.name in not_converted(job):
            normalize(job, dst)
        t["lyrics"] = lyrics(t["artist"], t["title"], t["seconds"])[1] if t["artist"] else ""
        write_tags(dst, t, i if name else None)
        return dst, True

    job["part"], job["pct"], job["stage"] = (1, len(tracks)), 0, f"Utwory: 0/{len(tracks)}"
    with ThreadPoolExecutor(TRACK_WORKERS) as pool:
        for f in [pool.submit(one, i, t) for i, t in enumerate(tracks, 1)]:
            f.result()  # błąd/anulowanie w utworze przerywa całość (pozostałe w kolejce same się zakończą przez "cancel")
    done.sort()
    job.pop("part", None)
    if missing:
        job["log"].append("Nie znaleziono: " + ", ".join(p.stem for p in missing))
    if not done:
        raise JobFailed("Nie udało się pobrać żadnego utworu")
    if DIRS["audio"].resolve() in [folder.resolve(), *folder.resolve().parents]:
        return done  # w bibliotece - strona pokaże pliki
    job["folder"] = str(folder)
    job["log"].append(f"Zapisano w: {folder}")
    return []  # poza biblioteką - strona pokaże "Otwórz folder"


def step_mp3(job, src, dst=None):
    dst = dst or DIRS["audio"] / src.resolve().relative_to(DIRS["video"].resolve()).with_suffix(".mp3")
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(job, [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-stats",
              "-i", str(src), "-vn", "-ar", "44100", "-ac", "2", "-q:a", "0", str(dst)], "Konwersja do MP3")
    clean_tags(dst)  # film z innego źródła może mieć w tagach link
    return dst


gpu_lock = threading.Lock()


def step_text(job, src, model, language):
    kind = as_file(src)["kind"]
    out_dir = DIRS["text"] / src.resolve().relative_to(DIRS[kind].resolve()).parent
    with tempfile.TemporaryDirectory(prefix="mmt-") as tmp:
        audio = src
        if src.suffix.lower() in VIDEO_EXTS:  # wideo: najpierw MP3 w folderze tymczasowym, po transkrypcji znika
            audio = step_mp3(job, src, Path(tmp) / f"{src.stem}.mp3")
        # --device auto: karta NVIDIA z CUDA, potem dowolna karta dedykowana przez whisper.cpp (Vulkan), inaczej CPU
        cmd = [PYTHON, str(TRANSCRIBER), str(audio), "--output-dir", str(out_dir),
               "--if-exists", "overwrite", "--model", model, "--device", "auto"]
        if language:
            cmd += ["--language", language]
        job["stage"] = "Czeka na transkrypcję"
        with gpu_lock:  # jedna transkrypcja naraz - dwie na raz to podwójny czas i pamięć karty
            run(job, cmd, "Transkrypcja")
    return out_dir / f"{src.stem}.transkrypcja.txt"


# ---------------- pomocnicze ----------------


@app.before_request
def block_other_sites():
    """Obca strona WWW nie może sterować programem.
    Host: tylko adres IP albo localhost - nazwa domeny tu = DNS rebinding (zła strona podszywa się pod 127.0.0.1
    i czyta/usuwa pliki). Origin: zmiany (POST) tylko z naszej strony albo z rozszerzenia; bez Origin = nie przeglądarka."""
    host = urllib.parse.urlsplit("//" + request.host).hostname or ""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if host != "localhost":
            abort(403)
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin != f"{request.scheme}://{request.host}" and not (
            request.path in ("/api/version", "/api/download") and origin.startswith(("chrome-extension://", "moz-extension://"))):
        abort(403)


def local():
    """Okno programu na tym komputerze - a nie telefon, który wszedł przez "Dostęp z telefonu"."""
    return LOCAL_APP and ipaddress.ip_address(request.remote_addr or "0.0.0.0").is_loopback


WRONG_KEY = threading.Lock()  # zła próba hasła/klucza czeka w kolejce: wiele połączeń naraz nie przyspiesza zgadywania


def penalty():
    with WRONG_KEY:
        time.sleep(1)


phone = {}  # "Dostęp z telefonu": {"server", "token", "url"}; po restarcie programu wyłączony


@app.before_request
def phone_login():
    """Telefon w sieci Wi-Fi: wpuszczamy tylko z kluczem z kodu QR (?k=...), potem z ciasteczka.
    Aplikacja na telefon: to samo, ale klucz (KEY) losuje ona."""
    if not KEY and (not LOCAL_APP or local()):
        return None
    token = KEY or phone.get("token")
    if not token:
        abort(403)
    if "k" in request.args:
        if hmac.compare_digest(request.args["k"].encode(), token.encode()):
            resp = redirect("/")  # klucz znika z paska adresu
            resp.set_cookie("mmt_k", token, httponly=True, samesite="Strict", max_age=30 * 86400)
            return resp
        penalty()  # zgadywanie klucza: sekunda na próbę
    if hmac.compare_digest(request.cookies.get("mmt_k", "").encode(), token.encode()):
        return None
    return Response("Zeskanuj kod QR w programie MULTImediaTOOL (Ustawienia → Dostęp z telefonu).", 401)


def lan_ip():
    """Adres tego komputera w sieci domowej. Najpierw karta z trasą do internetu (zwykle Wi-Fi), adresy 172.x
    (Hyper-V, WSL, Docker) na końcu; Tailscale (100.x) i link-local pomijamy."""
    import socket
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))  # UDP connect niczego nie wysyła - tylko wybiera kartę sieciową
            found.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        found += [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    ok = [ip for ip in found if ipaddress.ip_address(ip).is_private and not ip.startswith(("127.", "169.254."))]
    return (sorted(ok, key=lambda ip: ip.startswith("172.")) or ["127.0.0.1"])[0]


def phone_view():
    if not phone:
        return {"on": False}
    import segno
    return {"on": True, "url": phone["url"], "qr": segno.make(phone["url"], error="m").svg_data_uri(scale=5, border=2)}


@app.route("/api/phone", methods=["GET", "POST"])
def phone_share():
    """Włącza/wyłącza drugi serwer na całą sieć (0.0.0.0) z nowym losowym kluczem. Tylko z okna programu."""
    if not local():
        abort(403)
    if request.method == "POST":
        on = bool((request.json or {}).get("on"))
        if on and not phone:
            import secrets
            from werkzeug.serving import make_server
            for port in range(8100, 8111):
                try:
                    srv = make_server("0.0.0.0", port, app, threaded=True)
                    break
                except (OSError, SystemExit):  # zajęty port to w werkzeug SystemExit
                    continue
            else:
                abort(Response("Brak wolnego portu (8100-8110).", 500))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            token = secrets.token_urlsafe(12)
            phone.update(server=srv, token=token, url=f"http://{lan_ip()}:{srv.server_port}/?k={token}")
        elif not on and phone:
            srv = phone["server"]
            phone.clear()
            threading.Thread(target=srv.shutdown, daemon=True).start()
    return jsonify(phone_view())


@app.before_request
def check_password():
    if not PASSWORD:
        return None
    auth = request.authorization
    if auth and hmac.compare_digest((auth.password or "").encode(), PASSWORD.encode()):
        return None
    if auth:  # złe hasło: sekunda przerwy - zgadywanie po kolei zajęłoby lata
        penalty()
    return Response("Podaj hasło", 401, {"WWW-Authenticate": 'Basic realm="MULTImediaTOOL"'})


# 'unsafe-inline': skrypt i style są w index.html; reszta zamyka drogę wyciekom (connect/img tylko do siebie) i ramkom
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "media-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.after_request
def security_headers(resp):
    """Obca strona nie osadzi programu w ramce (podstawione kliknięcia) ani nie przemyci skryptu jako pliku."""
    # sandbox: plik z biblioteki inny niż audio/wideo (np. HTML z obcej strony) nie uruchomi skryptu w imieniu programu.
    # Audio/wideo bez niego - skryptu i tak nie mają, a w piaskownicy przeglądarka nie odtwarza ich w nowej karcie.
    sandbox = request.path.startswith(("/files/", "/zip/")) and not resp.mimetype.startswith(("audio/", "video/"))
    resp.headers["Content-Security-Policy"] = "sandbox; frame-ancestors 'none'" if sandbox else CSP
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.after_request
def extension_cors(resp):
    """Rozszerzenie przeglądarki łączy się też bez uprawnień do 127.0.0.1 (Brave/Chrome: dostęp "po kliknięciu").
    Wpuszczamy tylko rozszerzenia - zwykła strona WWW nie może zlecać pobierań."""
    origin = request.headers.get("Origin", "")
    if request.path in ("/api/version", "/api/download") and origin.startswith(("chrome-extension://", "moz-extension://")):
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


def resolve(kind, name):
    """Ścieżka pliku wewnątrz dozwolonego folderu albo 404 (ochrona przed ../)."""
    if kind not in DIRS:
        abort(404)
    root = DIRS[kind].resolve()
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        abort(404)
    return path


def need(tool, name):
    if not tool:
        abort(Response(f"Brak programu {name} - zainstaluj go albo wrzuć do folderu projektu.", 500))


def text_options(data):
    model = data.get("model", "small")
    language = data.get("language", "")
    if model not in MODELS or language not in LANGUAGES:
        abort(400)
    return model, language


# ---------------- API ----------------


@app.get("/")
def index():
    page = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")
    if ANDROID:
        page = page.replace("<body>", '<body class="android">')  # strona chowa to, czego telefon nie ma
    return page.replace("__VERSION__", VERSION).replace("__LOCAL__", "1" if local() else "")


@app.get("/api/version")
def version():
    return f"MULTImediaTOOL {VERSION}"


RELEASES = "https://api.github.com/repos/Staszekek/MULTImediaTOOL/releases/latest"
_latest = []  # [numer nowszej wersji z GitHuba albo None, kiedy sprawdzono]


def newer(tag, current=VERSION):
    """Numer z GitHuba, jeśli jest nowszy od naszego; cokolwiek innego niż X.Y.Z (np. podrobiona odpowiedź) = brak."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(tag))
    if m and tuple(map(int, m.groups())) > tuple(map(int, current.split("."))):
        return ".".join(m.groups())
    return None


@app.get("/api/update")
def update_check():
    """Czy jest nowsza wersja - sprawdza serwer, bo strona może łączyć się tylko z programem (CSP)."""
    if not _latest or time.time() - _latest[1] > 6 * 3600:  # na telefonie program działa w tle całymi dniami
        try:
            _latest[:] = [newer(json.loads(fetch(RELEASES, headers={**UA, "Accept": "application/vnd.github+json"})).get("tag_name")), time.time()]
        except Exception:
            if not _latest:
                return jsonify(version=None)  # offline / limit GitHuba - spróbujemy przy następnym otwarciu strony
    return jsonify(version=_latest[0], self_update=os.name != "nt" and not ANDROID)


def unpack_update(data, dst):
    """Rozpakowuje paczkę Mac/Linux (pliki w MULTImediaTOOL/...) do dst; nazwy z .. albo ścieżką bezwzględną = odrzucona paczka."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        rels = [PurePosixPath(n).relative_to("MULTImediaTOOL") if n.startswith("MULTImediaTOOL/") else None for n in names]
        if not names or any(r is None or ".." in r.parts or r.is_absolute() or ":" in str(r) for r in rels):
            raise ValueError("nieprawidłowa paczka")
        for n, r in zip(names, rels):
            (dst / r).parent.mkdir(parents=True, exist_ok=True)
            (dst / r).write_bytes(z.read(n))


@app.post("/api/update/install")
def update_install():
    """Mac/Linux (bez instalatora): pobiera paczkę z GitHuba, doinstalowuje biblioteki, podmienia pliki programu i uruchamia go ponownie.
    Ustawienia, venv i pobrane pliki nie są w paczce, więc zostają."""
    if os.name == "nt" or ANDROID or not local():
        abort(404)
    if not _latest or not _latest[0]:
        abort(Response("Brak nowszej wersji.", 400))
    if any(j["status"] not in ("gotowe", "anulowane", "błąd", "przerwane") for j in jobs):
        abort(Response("Poczekaj, aż skończą się zadania - aktualizacja uruchamia program ponownie.", 409))
    name = "mac" if MAC else "linux"
    try:
        data = fetch(f"https://github.com/Staszekek/MULTImediaTOOL/releases/download/v{_latest[0]}/MULTImediaTOOL-{name}.zip", raw=True)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            unpack_update(data, tmp)
            # biblioteki z nowego requirements.txt przed podmianą plików - gdy pip się nie uda, zostaje działająca stara wersja
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "-r", str(tmp / "web" / "requirements.txt")],
                           check=True, timeout=900, capture_output=True)
            for f in tmp.rglob("*"):
                if f.is_file() and f.name != "README.txt":
                    (BASE / f.relative_to(tmp)).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, BASE / f.relative_to(tmp))
    except Exception as e:
        print("aktualizacja:", repr(e), flush=True)
        abort(Response("Nie udało się zaktualizować - spróbuj później albo pobierz paczkę ze strony.", 502))
    # ponowne uruchomienie tym samym poleceniem; okno (przeglądarka --app) już jest, strona sama się odświeży
    os.environ["MMT_NO_WINDOW"] = "1"
    def restart():
        os.closerange(3, 4096)  # bez tego nowy proces dziedziczy gniazdo serwera: port zajęty, nikt nie odpowiada
        os.execv(sys.executable, [sys.executable, *sys.argv])
    threading.Timer(1, restart).start()
    return jsonify(ok=True, version=_latest[0])


@app.get("/api/files")
def list_files():
    out = {}
    for kind, root in DIRS.items():
        files = [p for p in root.rglob("*") if p.is_file() and not p.name.endswith((".part", ".ytdl"))
                 and ".part-Frag" not in p.name and not p.name.startswith(".")]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        out[kind] = [{"name": p.relative_to(root).as_posix(), "size": p.stat().st_size, "mtime": p.stat().st_mtime}
                     for p in files]
    return jsonify(out)


@app.get("/api/jobs")
def list_jobs():
    return jsonify([{**j, "log": j["log"][-40:], "progress": progress(j)} for j in reversed(jobs)])


@app.post("/api/cancel/<int:job_id>")
def cancel(job_id):
    job = next((j for j in jobs if j["id"] == job_id), None)
    if not job:
        abort(404)
    if job["status"] in ACTIVE:
        job["cancel"] = True
        if job["status"] == "w kolejce":  # worker go pominie
            job["status"] = "anulowane"
        for proc in list(procs.get(job_id, ())):
            kill_tree(proc)
    return jsonify(ok=True)


@app.post("/api/jobs/clear")
def clear_jobs():
    """Czyści listę zadań (trwające i czekające zostają); pliki zostają."""
    jobs[:] = [j for j in jobs if j["status"] in ACTIVE]
    return jsonify(ok=True)


@app.post("/api/download")
def download():
    need(YTDLP, "yt-dlp")
    data = request.json or {}
    url = data.get("url", "").strip()
    fmt = data.get("format", "video")
    quality = data.get("quality", "1080")
    start, end = data.get("start", "").strip(), data.get("end", "").strip()
    if not re.match(r"^https?://\S+$", url):
        abort(Response("To nie wygląda na link (musi zaczynać się od http).", 400))
    if fmt not in FORMATS or quality not in QUALITIES:
        abort(400)
    if (start or end) and not (TIME_RE.match(start) and TIME_RE.match(end)):
        abort(Response("Fragment: wpisz początek i koniec, np. 1:20 i 3:45.", 400))
    need(FFMPEG, "ffmpeg")
    if SHORT_LINK_RE.match(url):  # krótkie linki z aplikacji Deezer/Spotify prowadzą do zwykłych
        try:
            url = net_open(urllib.request.Request(url, headers=UA), timeout=15).geturl()
        except Exception:
            pass
    for pattern, source, read_tracks in TRACKLISTS:  # playlisty zawsze dają MP3 (szukane na YouTube)
        if m := pattern.match(url):
            return jsonify(add_job(f"Playlista → MP3: {url}",
                                   lambda job, g=m.groups(), src=source, rt=read_tracks: step_tracklist(job, src, lambda: rt(*g))))
    if fmt == "video" and AUDIO_ONLY_RE.match(url):
        fmt = "audio"
    model, language = text_options(data)
    # logowanie z przeglądarki tylko w programie na komputerze - na serwerze każdy z hasłem używałby Twoich kont
    opts = dict(quality=quality, section=f"{start}-{end}" if start else "", cookies=local() and bool(data.get("cookies"))
                and "-extension://" not in request.headers.get("Origin", ""))  # ciasteczka tylko z okna programu

    def work(job):
        files = step_download(job, url, "video" if fmt == "video" else "audio", **opts)
        if fmt == "text":
            return [step_text(job, f, model, language) for f in files]
        return files

    label = {"video": "Wideo", "audio": "MP3", "text": "Tekst"}[fmt]
    return jsonify(add_job(f"{label} z linku: {url}", work))


@app.post("/api/search")
def search():
    need(YTDLP, "yt-dlp")
    need(FFMPEG, "ffmpeg")
    queries = [q.strip() for q in (request.json or {}).get("queries", []) if q.strip()][:200]
    if not queries:
        abort(400)
    title = ", ".join(queries[:3]) + (f" i {len(queries) - 3} innych" if len(queries) > 3 else "")
    return jsonify(add_job(f"Szukaj → muzyka: {title}", lambda job: step_tracklist(job, "wyszukiwarka", lambda: search_tracks(queries))))


def settings_view():
    return {"video": str(DIRS["video"]), "audio": str(DIRS["audio"]), "playlists": str(playlist_dir()),
            "audio_format": audio_ext(), "mac": MAC, "local": local(), "extension": str(BASE / "extension"),
            "loudnorm": loud(), "name_order": settings.get("name_order", "artist_title"),
            "track_numbers": settings.get("track_numbers", True), "uilang": settings.get("uilang", ""),
            "proxy": settings.get("proxy", "") if local() else ""}  # adres może mieć hasło - telefon go nie dostaje


@app.get("/api/settings")
def get_settings():
    return jsonify(settings_view())


@app.post("/api/settings")
def set_settings():
    """Tylko w programie na komputerze i w telefonie: na serwerze ktoś z hasłem mógłby wskazać np. C:\\ i przeglądać/usuwać pliki."""
    if not (local() or ANDROID):
        abort(403)
    data = request.json or {}
    for kind in ("video", "audio", "playlists"):
        if kind in data:
            path = str(data[kind] or "").strip()
            if path and not Path(path).is_absolute():
                abort(Response("Podaj pełną ścieżkę folderu.", 400))
            settings[kind] = path
    if data.get("audio_format") in ("mp3", "m4a"):
        settings["audio_format"] = data["audio_format"]
    if data.get("name_order") in ("artist_title", "title_artist", "title"):
        settings["name_order"] = data["name_order"]
    if data.get("uilang") in ("", *SYS_TEXT):  # "" = jak system
        settings["uilang"] = data["uilang"]
        if tray_ref:
            tray_ref.update_menu()  # menu przy zegarku od razu w nowym języku
    if "proxy" in data:
        p = str(data["proxy"] or "").strip()
        if p and not PROXY_RE.match(p):
            abort(Response("Proxy: wpisz adres w rodzaju socks5h://127.0.0.1:9050 albo http://host:8080.", 400))
        settings["proxy"] = p
    for key in ("loudnorm", "track_numbers"):
        if isinstance(data.get(key), bool):
            settings[key] = data[key]
    tmp = SETTINGS.with_suffix(".tmp")  # najpierw obok, potem podmiana: awaria w trakcie zapisu nie zeruje ustawień
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, SETTINGS)
    apply_settings()
    return jsonify(settings_view())


window_ref = None  # okno programu (tryb --app)
tray_ref = None  # ikona przy zegarku
window_hidden = threading.Event()  # okno schowane do ikony przy zegarku


@app.post("/api/pick-folder")
def pick_folder():
    if not local() or not window_ref:
        abort(404)
    import webview
    chosen = window_ref.create_file_dialog(webview.FileDialog.FOLDER)
    return jsonify(path=chosen[0] if chosen else "")


@app.post("/api/show")
def show_window():
    """Drugie uruchomienie programu pokazuje schowane okno zamiast otwierać nowe."""
    if not local() or not window_ref:
        abort(404)
    window_ref.show()
    window_ref.restore()
    window_hidden.clear()
    return jsonify(ok=True)


@app.post("/api/convert")
def convert():
    need(FFMPEG, "ffmpeg")
    src = resolve("video", (request.json or {}).get("name", ""))
    return jsonify(add_job(f"MP3: {src.name}", lambda job: [step_mp3(job, src)]))


@app.post("/api/transcribe")
def transcribe():
    if "text" not in FORMATS:
        abort(404)
    need(FFMPEG, "ffmpeg")
    data = request.json or {}
    src = resolve(data.get("kind") if data.get("kind") in ("audio", "video") else "audio", data.get("name", ""))
    model, language = text_options(data)
    return jsonify(add_job(f"Tekst: {src.name}", lambda job: [step_text(job, src, model, language)]))


@app.post("/api/upload")
def upload():
    saved = []
    for f in request.files.getlist("file"):
        stem, suffix = os.path.splitext(re.split(r"[\\/]", f.filename or "")[-1].strip(" ."))
        name, ext = safe_name(stem) + suffix, suffix.lower()  # skracamy samą nazwę - inaczej długa gubiła końcówkę .mp4
        kind = "video" if ext in VIDEO_EXTS else "audio" if ext in AUDIO_EXTS else None
        if not name or not kind:
            abort(Response(f"Nieobsługiwany plik: {name or '?'} (wyślij wideo albo audio).", 400))
        # Zapis pod nazwą .part (ukrytą w bibliotece), dopiero potem zmiana nazwy - inaczej duży plik był widoczny
        # w trakcie kopiowania i dało się go przerabiać niedokończonego ("moov atom not found").
        stem, n = Path(name).stem, 2
        while (DIRS[kind] / name).exists():  # ten sam plik drugi raz: "nazwa (2).mp3" zamiast nadpisania
            name, n = f"{stem} ({n}){ext}", n + 1
        part = DIRS["audio" if GALLERY else kind] / (name + ".upload.part")  # inna końcówka niż yt-dlp - sprzątanie po anulowaniu go nie ruszy
        try:
            f.save(part)
            os.replace(part, DIRS[kind] / name)
        finally:
            part.unlink(missing_ok=True)
        saved.append({"kind": kind, "name": name})
    return jsonify(saved)


@app.post("/api/open/<int:job_id>")
def open_folder(job_id):
    """Otwiera folder z wynikami zadania (np. playlistę w Pobranych) - tylko w programie na komputerze."""
    job = next((j for j in jobs if j["id"] == job_id and j.get("folder")), None)
    if not local() or not job:
        abort(404)
    if os.name == "nt":
        os.startfile(job["folder"])
    else:
        subprocess.Popen(["open" if MAC else "xdg-open", job["folder"]])
    return jsonify(ok=True)


def show_in_folder(path):
    if os.name != "nt":
        subprocess.Popen(["open", "-R", path] if MAC else ["xdg-open", path.parent])
        return
    import ctypes  # "explorer /select" w nowym Windows 11 otwiera folder, ale nie zaznacza pliku
    shell, ole = ctypes.windll.shell32, ctypes.windll.ole32
    shell.ILCreateFromPathW.restype = ctypes.c_void_p
    ole.CoInitialize(None)
    item = ctypes.c_void_p(shell.ILCreateFromPathW(ctypes.c_wchar_p(str(path))))
    shell.SHOpenFolderAndSelectItems(item, 0, None, 0)
    shell.ILFree(item)
    ole.CoUninitialize()


@app.post("/api/reveal")
def reveal():
    """Otwiera folder z zaznaczonym plikiem, np. żeby przeciągnąć go do komunikatora - tylko w programie na komputerze."""
    if not local():
        abort(404)
    data = request.json or {}
    show_in_folder(resolve(data.get("kind", ""), data.get("name", "")))
    return jsonify(ok=True)


@app.post("/api/open-extension")
def open_extension():
    """Otwiera folder z rozszerzeniem do przeglądarki (do "Załaduj rozpakowane") - tylko w programie na komputerze."""
    if not local():
        abort(404)
    folder = BASE / "extension"
    if os.name == "nt":
        os.startfile(folder)
    else:
        subprocess.Popen(["open" if MAC else "xdg-open", folder])
    return jsonify(ok=True)


@app.post("/api/delete")
def delete():
    data = request.json or {}
    resolve(data.get("kind", ""), data.get("name", "")).unlink()
    return jsonify(ok=True)


@app.get("/files/<kind>/<path:name>")
def get_file(kind, name):
    resolve(kind, name)  # walidacja
    return send_from_directory(DIRS[kind], name, as_attachment=request.args.get("dl") == "1")


@app.get("/api/cover/<kind>/<path:name>")
def get_cover(kind, name):
    """Okładka płyty z tagów pliku. Tylko gdy plik ma album - sam kadr z filmu (zwykłe MP3 z YouTube) to nie okładka."""
    from mutagen.id3 import ID3
    from mutagen.mp4 import MP4
    path = resolve(kind, name)
    try:
        tags = ID3(path) if path.suffix.lower() == ".mp3" else MP4(path).tags or {}
    except Exception:
        abort(404)
    if path.suffix.lower() == ".mp3":
        pics, album = [(p.data, p.mime) for p in tags.getall("APIC")], tags.get("TALB")
    else:  # M4A
        pics, album = [(bytes(c), "image/png" if c.imageformat == 14 else "image/jpeg") for c in tags.get("covr", [])], tags.get("\xa9alb")
    if not pics or not album:
        abort(404)
    data, mime = pics[0]
    return Response(data, mimetype=mime if mime in ("image/jpeg", "image/png") else "image/jpeg",
                    headers={"Cache-Control": "max-age=86400"})


@app.get("/zip/<kind>/<path:folder>")
def get_zip(kind, folder):
    """Cały folder (np. playlista) jako jeden ZIP - bez kompresji, bo MP3/MP4 już są skompresowane."""
    if kind not in DIRS:
        abort(404)
    root = DIRS[kind].resolve()
    path = (root / folder).resolve()
    if root not in path.parents or not path.is_dir():  # ochrona przed ../
        abort(404)
    tmp = tempfile.TemporaryFile()  # znika sam po wysłaniu (send_file go zamyka)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        for p in sorted(path.rglob("*")):
            # skrót (symlink) wskazujący poza bibliotekę nie trafi do ZIP-a
            if p.is_file() and not p.name.endswith((".part", ".ytdl")) and root in p.resolve().parents:
                z.write(p, p.relative_to(path.parent).as_posix())
    tmp.seek(0)
    return send_file(tmp, as_attachment=True, download_name=f"{path.name}.zip", mimetype="application/zip")


def open_app_window(url):
    """Otwiera stronę jak osobną aplikację (Edge --app = okno bez pasków przeglądarki), a bez Edge w domyślnej przeglądarce."""
    if not MAC and os.name != "nt":  # Linux: okno bez pasków w przeglądarce z rodziny Chrome, jeśli jest
        for b in ("brave-browser", "brave", "google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            if exe := shutil.which(b):
                subprocess.Popen([exe, f"--app={url}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
    try:
        import winreg
        edge = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")
        subprocess.Popen([edge, f"--app={url}"])
    except Exception:
        import webbrowser
        webbrowser.open(url)


def our_server(port):
    """Czy na porcie działa ten sam MULTImediaTOOL (a nie inny program albo stara wersja)."""
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/api/version", timeout=1).read().decode() == version()
    except Exception:
        return False


def notify(title, text):
    """Powiadomienie Windows. Działa dla zainstalowanego programu - jego skrót w menu Start ma ten AppUserModelID."""
    if os.name != "nt":
        return
    ps = ("[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
          "$x=[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime]::new();"
          "$e={[Security.SecurityElement]::Escape($args[0])};"  # tekst z env, nie z polecenia - tytuł filmu nic tu nie wstrzyknie
          "$x.LoadXml(\"<toast><visual><binding template='ToastGeneric'><text>$(& $e $env:MMT_T1)</text>"
          "<text>$(& $e $env:MMT_T2)</text></binding></visual></toast>\");"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('MULTImediaTOOL.App')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], creationflags=NO_WINDOW,
                     env=dict(os.environ, MMT_T1=title, MMT_T2=text[:200]))


def server_running(port):
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    if os.name != "nt":  # yt-dlp i ffmpeg mają własne sesje, więc Ctrl+C i zamknięcie terminala same ich nie kończą
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            if signal.getsignal(s) != signal.SIG_IGN:  # nohup z install.sh każe przeżyć zamknięcie terminala
                signal.signal(s, quit_server)
    # dziennik bez listy zapytań: adresy urządzeń, nazwy plików, klucz z kodu QR
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    if "--app" in sys.argv:
        # tryb aplikacji ze skrótu: tylko ten komputer (bez pytania zapory), logi do pliku, samo otwiera okno
        sys.stdout = sys.stderr = open(DATA / "log.txt", "a", encoding="utf-8", buffering=1)
        # stały port (8000, a gdy zajęty przez inny program - następny), bo przeglądarka pamięta ustawienia per port
        for port in range(port, port + 11):
            if our_server(port):  # program już działa (może schowany przy zegarku) - pokazujemy jego okno
                try:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/show", method="POST"), timeout=5)
                except Exception:  # bez okna programu (Mac, brak pywebview) - nowa karta jak dawniej
                    open_app_window(f"http://localhost:{port}")
                os._exit(0)
            if not server_running(port):
                sys.stdout.truncate(0)  # tylko to uruchomienie; dopiero tu, bo wyżej dziennik może należeć do działającego programu
                threading.Thread(target=app.run, kwargs=dict(host="127.0.0.1", port=port, threaded=True), daemon=True).start()
                break
        url = f"http://localhost:{port}"
        try:
            import webview  # własne okno programu (Windows: WebView2); bez niego - jak dawniej, w przeglądarce
        except ImportError:
            webview = None
        for _ in range(100):  # okno dopiero, gdy serwer odpowiada - inaczej pokazałoby "nie można połączyć"
            if server_running(port):
                break
            time.sleep(0.1)
        if not webview:
            if not os.environ.pop("MMT_NO_WINDOW", None):  # po aktualizacji okno już jest otwarte
                open_app_window(url)
            threading.Event().wait()  # serwer działa, dopóki proces żyje
        if os.name == "nt":  # osobna ikona na pasku zadań zamiast ikony Pythona
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MULTImediaTOOL.App")
        window = window_ref = webview.create_window("MULTImediaTOOL", url, width=1100, height=860, min_size=(400, 560))
        quitting = threading.Event()
        try:  # ikona przy zegarku (Windows); bez niej zamknięcie okna pyta, czy przerwać zadania
            import pystray
            from PIL import Image
        except ImportError:
            pystray = None

        def show(*_):
            window.show()
            window.restore()
            window_hidden.clear()

        def quit_app(*_):
            quitting.set()
            if tray:
                tray.stop()
            window.destroy()

        tray = tray_ref = pystray and pystray.Icon("MULTImediaTOOL", Image.open(BASE / "web" / "static" / "icon.ico"), "MULTImediaTOOL",
                                        pystray.Menu(pystray.MenuItem(lambda _: sys_text("show"), show, default=True),
                                                     pystray.MenuItem(lambda _: sys_text("quit"), quit_app)))

        def on_closing():
            if quitting.is_set() or not any(j["status"] in ACTIVE for j in jobs):
                return True
            if tray:  # okno znika, pobieranie trwa dalej; hide w osobnym wątku - ten handler blokuje okno
                window_hidden.set()
                threading.Thread(target=window.hide, daemon=True).start()
                notify(sys_text("bg_title"), sys_text("bg_text"))
                return False
            return window.create_confirmation_dialog(
                "MULTImediaTOOL", sys_text("ask_close"))

        minimized = threading.Event()
        window.events.closing += on_closing
        window.events.minimized += minimized.set
        window.events.restored += minimized.clear
        window.events.maximized += minimized.clear

        def job_done(job):  # dymek "Gotowe" tylko, gdy okno jest zminimalizowane albo schowane przy zegarku
            if os.name == "nt" and (minimized.is_set() or window_hidden.is_set()) and job["status"] in ("gotowe", "błąd"):
                ok = job["status"] == "gotowe"
                notify(sys_text("done" if ok else "failed"), job["title"].split(": ")[0])  # bez linku: Windows pamięta powiadomienia
        on_job_done = job_done

        def title_progress():  # % trwającego zadania w tytule okna - widać go też na pasku zadań
            shown = None
            while True:
                j = next((j for j in jobs if j["status"] == "w trakcie"), None)
                p = progress(j) if j else -1
                title = f"{round(p)}% · MULTImediaTOOL" if p >= 0 else "MULTImediaTOOL"
                if title != shown:
                    window.set_title(title)
                    if tray:
                        tray.title = title
                    shown = title
                time.sleep(1)

        webview.settings["ALLOW_DOWNLOADS"] = True  # domyślnie okno blokuje "Pobierz" i ZIP
        if tray:
            threading.Thread(target=tray.run, daemon=True).start()
        webview.start(title_progress, icon=str(BASE / "web" / "static" / "icon.ico"))
        if tray:
            tray.stop()
        quit_server()  # zamknięcie okna kończy też serwer
    else:
        if ANDROID:
            # aplikacja trzyma nasze wejście otwarte; gdy zniknie (zamknięta, ubita przez system), kończymy razem z nią
            threading.Thread(target=lambda: (os.read(0, 1), quit_server()), daemon=True).start()
        print(f"MULTImediaTOOL: http://localhost:{port}   (yt-dlp: {YTDLP or 'BRAK'}, ffmpeg: {FFMPEG or 'BRAK'})")
        if not (PASSWORD or ANDROID):  # bez hasła tylko ten komputer - inaczej każdy w sieci Wi-Fi pobierałby i usuwał Twoje pliki
            print("Bez hasła strona działa tylko na tym komputerze. Dla innych urządzeń w sieci ustaw hasło, np.:\n"
                  "       set MMT_PASSWORD=TwojeHaslo  (Mac: export MMT_PASSWORD=TwojeHaslo)")
        app.run(host="0.0.0.0" if PASSWORD else "127.0.0.1", port=port, threaded=True)
