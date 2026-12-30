"""Szybki test: python web/test_app.py"""
import io
import json
import os
import shutil
import socket
import sys
import threading
import time
import zipfile

import app as mmt
from app import DIRS, TIME_RE, TRACKLISTS, add_job, app, downloads_dir, procs, run, safe_name

c = app.test_client()

# upload trafia do właściwego folderu, ścieżki w nazwie są obcinane
r = c.post("/api/upload", data={"file": (io.BytesIO(b"x"), "..\\..\\zły ąę.mp3")})
assert r.status_code == 200 and r.json == [{"kind": "audio", "name": "zły ąę.mp3"}], r.data
assert (DIRS["audio"] / "zły ąę.mp3").exists()
assert not (DIRS["audio"] / "zły ąę.mp3.upload.part").exists()  # plik tymczasowy uploadu sprzątnięty
assert c.post("/api/upload", data={"file": (io.BytesIO(b"x"), "wirus.exe")}).status_code == 400
# ten sam plik drugi raz nie nadpisuje pierwszego
r = c.post("/api/upload", data={"file": (io.BytesIO(b"y"), "zły ąę.mp3")})
assert r.json == [{"kind": "audio", "name": "zły ąę (2).mp3"}], r.data
assert (DIRS["audio"] / "zły ąę.mp3").read_bytes() == b"x"
(DIRS["audio"] / "zły ąę (2).mp3").unlink()

# nie da się wyjść poza foldery
assert c.get("/files/audio/../web/app.py").status_code == 404
assert c.post("/api/convert", json={"name": "../web/app.py"}).status_code == 404
assert c.post("/api/delete", json={"kind": "audio", "name": "../web/app.py"}).status_code == 404
assert c.post("/api/download", json={"url": "--exec calc"}).status_code == 400

assert c.get("/files/audio/zły ąę.mp3").data == b"x"
assert c.post("/api/delete", json={"kind": "audio", "name": "zły ąę.mp3"}).status_code == 200
# playlisty: rozpoznawanie linków i bezpieczne nazwy plików
def source(url):
    return next(((src, m.groups()) for rx, src, _ in TRACKLISTS if (m := rx.match(url))), None)
assert source("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc") == ("Spotify", ("playlist", "37i9dQZF1DXcBWIGoYBM5M"))
assert source("https://open.spotify.com/intl-pl/album/1ATL5GLyefJaxhQzSPVrLX")[1][0] == "album"
assert source("https://www.deezer.com/pl/playlist/3155776842") == ("Deezer", ("playlist", "3155776842"))
assert source("https://music.apple.com/pl/album/1989/1708308989?l=pl") == ("Apple Music", ("https://music.apple.com/pl/album/1989/1708308989",))
assert not source("https://open.spotify.com/track/abc") and not source("https://www.youtube.com/watch?v=x")
assert safe_name('AC/DC - Back: "In" Black?. ') == "AC_DC - Back_ _In_ Black_"
assert safe_name("...") == "Playlista"
# długa nazwa mieści się w limicie systemu plików: Windows liczy znaki, Linux i Android bajty (cyrylica: 2 na literę)
assert safe_name("я" * 200) == "я" * (150 if os.name == "nt" else 75)

# fragment i jakość sprawdzane na serwerze
assert TIME_RE.match("1:20") and TIME_RE.match("01:02:03") and TIME_RE.match("95")
assert not TIME_RE.match("1:20; calc") and not TIME_RE.match("-1") and not TIME_RE.match("")
yt = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
assert c.post("/api/download", json={"url": yt, "start": "1:00", "end": "x"}).status_code == 400
assert c.post("/api/download", json={"url": yt, "start": "1:00"}).status_code == 400
assert c.post("/api/download", json={"url": yt, "quality": "8k"}).status_code == 400
assert c.get("/api/version").data.decode() == f"MULTImediaTOOL {mmt.VERSION}"

# anulowanie: w kolejce (worker pomija) i w trakcie (proces zabity od razu)
def wait(cond, timeout=10):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        time.sleep(0.05)
    return cond()
gate = threading.Event()
blockers = [add_job(f"test {i}", lambda job: (gate.wait(10), [])[1]) for i in range(mmt.JOB_WORKERS)]  # zajmują wszystkie miejsca
j2 = add_job("test 2", lambda job: [])
assert wait(lambda: all(b["status"] == "w trakcie" for b in blockers))
assert c.post(f"/api/cancel/{j2['id']}").status_code == 200 and j2["status"] == "anulowane"
gate.set()
assert wait(lambda: all(b["status"] == "gotowe" for b in blockers)) and j2["status"] == "anulowane"
# anulowanie w trakcie: proces zabity, a .part sprząta tylko swoje (drugie zadanie pobierające obok nie traci pliku)
mine, other = DIRS["video"] / "_test.mp4", DIRS["video"] / "_obok.mp4"
# jak prawdziwy yt-dlp: sam uruchamia drugi program (ffmpeg), który też musi się skończyć - inaczej zadanie wisi na jego wyjściu
fake_ytdlp = lambda dst: [sys.executable, "-c", "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                          f"print('[download] Destination: ' + {str(dst)!r}, flush=True); time.sleep(60)"]
j3 = add_job("test 3", lambda job: run(job, fake_ytdlp(mine), "Test") and [])
j4 = add_job("test 4", lambda job: run(job, fake_ytdlp(other), "Test") and [])
assert wait(lambda: mmt.dests.get(j3["id"]) and mmt.dests.get(j4["id"]))
proc, t0 = next(iter(procs[j3["id"]])), time.time()
for f in (mine, other):
    f.with_name(f.name + ".part").write_bytes(b"x")
c.post(f"/api/cancel/{j3['id']}")
assert wait(lambda: j3["status"] == "anulowane") and time.time() - t0 < 5 and proc.poll() is not None
assert not mine.with_name(mine.name + ".part").exists() and other.with_name(other.name + ".part").exists()
c.post(f"/api/cancel/{j4['id']}")
assert wait(lambda: j4["status"] == "anulowane") and not other.with_name(other.name + ".part").exists()
assert c.post("/api/cancel/999999").status_code == 404

# strażnik czasu: zawieszony proces jest zabijany, zadanie idzie dalej; błąd powiadomienia nie zatrzymuje kolejki
def boom(job):
    raise RuntimeError("brak powershell")
mmt.on_job_done = boom
j5 = add_job("test 5", lambda job: [] if run(job, [sys.executable, "-c", "import time; time.sleep(60)"], "Wisi", check=False, timeout=1) else [])
assert wait(lambda: j5["status"] == "gotowe", 15) and "przerwano" in j5["log"][-1], j5
j6 = add_job("test 6", lambda job: [])
assert wait(lambda: j6["status"] == "gotowe")
mmt.on_job_done = None

# tagi, tekst i okładka (MP3 dla Windows, M4A dla Maca) - czytane z powrotem z pliku
import subprocess, tempfile
from pathlib import Path
from mutagen.id3 import COMM, ID3, TDRC, TXXX, WOAF
from mutagen.mp4 import MP4
tmpd = Path(tempfile.mkdtemp())
jpg = tmpd / "c.jpg"
subprocess.run([mmt.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", str(jpg)], check=True)
mmt_fetch, mmt.fetch = mmt.fetch, lambda url, raw=False, headers=None: jpg.read_bytes()
for ext in ("mp3", "m4a"):
    f = tmpd / f"t.{ext}"
    subprocess.run([mmt.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=d=1", *mmt.CODEC[ext], str(f)], check=True)
    mmt.write_tags(f, {"artist": "Sanah", "title": "Szampan", "album": "Królowa dram", "cover": "http://x/c.jpg",
                       "lyrics": "Linia 1 ąę\nLinia 2"}, 3)
    # skąd pobrano: link, komentarz i cudze identyfikatory znikają, rok i reszta zostają
    if ext == "mp3":
        tags = ID3(f)
        for x in (COMM(encoding=3, lang="eng", desc="", text="https://zrodlo.test/x"), TXXX(encoding=3, desc="purl", text="https://zrodlo.test/x"),
                  WOAF(url="https://zrodlo.test/x"), TDRC(encoding=3, text="2005")):
            tags.add(x)
        tags.save(f)
    else:
        tags = MP4(f)
        tags["\xa9cmt"] = tags["desc"] = ["https://zrodlo.test/x"]; tags["\xa9day"] = ["2005"]
        tags.save()
    mmt.clean_tags(f)
    assert b"zrodlo.test" not in f.read_bytes() and str((MP4(f)["\xa9day"] if ext == "m4a" else ID3(f)["TDRC"].text)[0]) == "2005"
    if ext == "mp3":
        tags = ID3(f)
        assert tags.version[:2] == (2, 3) and str(tags["TPE1"]) == "Sanah" and str(tags["TRCK"]) == "3", tags
        assert tags.getall("USLT")[0].text.startswith("Linia 1 ąę") and tags.getall("APIC")[0].data == jpg.read_bytes()
    else:
        tags = MP4(f)
        assert tags["\xa9nam"] == ["Szampan"] and tags["\xa9lyr"][0].startswith("Linia 1") and tags["trkn"] == [(3, 0)] and tags["covr"]
mmt.fetch = mmt_fetch
shutil.rmtree(tmpd)

# telefon: gotowy film trafia do galerii; ten sam drugi raz się nie powiela, inny o tej samej nazwie niczego nie nadpisuje
work, video = Path(tempfile.mkdtemp()), mmt.DIRS["video"]
mmt.DIRS["video"] = work / "galeria"
for data, name in ((b"a", "f.mp4"), (b"a", "f.mp4"), (b"bb", "f (2).mp4")):
    (work / "f.mp4").write_bytes(data)
    dst = mmt.to_gallery(work / "f.mp4", work)
    assert dst.name == name and dst.read_bytes() == data
mmt.DIRS["video"] = video
shutil.rmtree(work)

# wycinek nie niesie napisów ani rozdziałów całego nagrania (telefon pokazywał przez nie złą długość)
calls = []
mmt_run, mmt.run, mmt_upd, mmt.update_ytdlp = mmt.run, lambda job, cmd, *a, **k: calls.append(cmd), mmt.update_ytdlp, lambda job: None
for fmt, section in (("video", "0:10-0:14"), ("video", ""), ("audio", "0:10-0:14"), ("audio", "")):
    try:
        mmt.step_download({"log": []}, "https://example.com/x", fmt, section=section); assert False, "brak plików powinien być błędem"
    except mmt.JobFailed:
        pass
mmt.run, mmt.update_ytdlp = mmt_run, mmt_upd
clip, film, clip_mp3, music = calls
assert "--no-embed-chapters" in clip and "--no-embed-chapters" in clip_mp3 and "--write-subs" not in clip and "--split-chapters" not in clip_mp3
assert "--write-subs" in film and "--no-embed-chapters" not in film
assert "--split-chapters" in music and "SplitChapters:-map_chapters -1" in music

# szukanie po tytułach i rozpoznawanie składanek
assert mmt.search_tracks(["Sanah - Szampan (Official Video)", "Nostalgia"])[1] == [
    {"artist": "Sanah", "title": "Szampan", "seconds": 0, "album": "", "cover": ""},
    {"artist": "", "title": "Nostalgia", "seconds": 0, "album": "", "cover": ""}]
assert c.post("/api/search", json={"queries": ["  "]}).status_code == 400
ch = [{"start_time": 0, "end_time": 200}, {"start_time": 200, "end_time": 400}]
assert mmt.is_compilation({"title": "X || FULL ALBUM", "categories": ["Entertainment"], "chapters": ch})
assert not mmt.is_compilation({"title": "Wywiad odc. 5", "categories": ["People & Blogs"], "chapters": ch})
assert not mmt.is_compilation({"title": "mix", "categories": ["Music"], "chapters": ch[:1]})

# ustawienia: na serwerze zablokowane; w programie zmieniają folder biblioteki
assert c.post("/api/settings", json={"video": "C:\\"}).status_code == 403
assert c.post("/api/reveal", json={"kind": "video", "name": "x.mp4"}).status_code == 404
assert c.post("/api/open-extension").status_code == 404  # serwer dla telefonów nie otwiera folderów na dysku
assert c.get("/api/settings").json["extension"].endswith("extension")
mmt.LOCAL_APP, old = True, dict(mmt.settings)
other = Path(tempfile.mkdtemp())
try:
    assert c.post("/api/settings", json={"video": "wzgledna"}).status_code == 400
    (other / "film.mp4").write_bytes(b"v")
    assert c.post("/api/settings", json={"video": str(other)}).json["video"] == str(other)
    assert [f["name"] for f in c.get("/api/files").json["video"]] == ["film.mp4"]
    # "Otwórz folder" przy pliku: tylko pliki z biblioteki
    opened, show = [], mmt.show_in_folder
    mmt.show_in_folder = opened.append
    try:
        assert c.post("/api/reveal", json={"kind": "video", "name": "film.mp4"}).status_code == 200
        assert c.post("/api/reveal", json={"kind": "video", "name": "../app.py"}).status_code == 404
    finally:
        mmt.show_in_folder = show
    assert opened == [(other / "film.mp4").resolve()]
    assert c.post("/api/settings", json={"video": ""}).json["video"] == str(mmt.DEFAULT_DIRS["video"])
    # równa głośność (domyślnie tak), nazwy piosenek, numery w playlistach
    v = c.get("/api/settings").json
    assert (v["loudnorm"], v["name_order"], v["track_numbers"]) == (True, "artist_title", True)
    assert "loudnorm" in " ".join(mmt.audio_args("mp3"))
    v = c.post("/api/settings", json={"loudnorm": False, "name_order": "title_artist", "track_numbers": False}).json
    assert (v["loudnorm"], v["name_order"], v["track_numbers"]) == (False, "title_artist", False)
    assert "loudnorm" not in " ".join(mmt.audio_args("mp3"))
    assert mmt.song_name({"artist": "A", "title": "T"}) == "T - A" and mmt.song_name({"artist": "", "title": "T"}) == "T"
    v = c.post("/api/settings", json={"loudnorm": "nie", "name_order": "zle"}).json  # złe wartości ignorowane
    assert (v["loudnorm"], v["name_order"]) == (False, "title_artist")
    # język okienek przy zegarku: wybrany w programie, "" = jak system, nieznany ignorowany
    assert c.post("/api/settings", json={"uilang": "de"}).json["uilang"] == "de" and mmt.sys_text("quit") == "Beenden"
    assert c.post("/api/settings", json={"uilang": "xx"}).json["uilang"] == "de"
    assert c.post("/api/settings", json={"uilang": ""}).json["uilang"] == "" and mmt.sys_text("quit") == mmt.SYS_TEXT[mmt.SYS_LANG][1]
    # proxy: zły adres odrzucony; dobry trafia do yt-dlp i programów; SOCKS blokuje bezpośrednie połączenia; puste = bez proxy
    assert c.post("/api/settings", json={"proxy": "--exec calc"}).status_code == 400
    assert c.post("/api/settings", json={"proxy": "socks5h://127.0.0.1:9050"}).json["proxy"] == "socks5h://127.0.0.1:9050"
    assert mmt.proxy_args()[:2] == ["--proxy", "socks5h://127.0.0.1:9050"] and mmt.ENV["HTTPS_PROXY"] == "socks5h://127.0.0.1:9050"
    try:
        mmt.fetch("https://example.com"); assert False, "SOCKS: połączenie poszło bez proxy"
    except mmt.urllib.error.URLError:
        pass
    # ffmpeg pomija każde proxy oprócz http:// i łączy się wprost: wtedy jest zatrzymany, a fragment odrzucony od razu
    for p, leaks in (("socks5h://127.0.0.1:9050", True), ("https://127.0.0.1:9", True), ("http://127.0.0.1:9", False)):
        c.post("/api/settings", json={"proxy": p})
        assert ("ffmpeg_i:-http_proxy http://127.0.0.1:9" in mmt.proxy_args()) == leaks
    c.post("/api/settings", json={"proxy": "socks5h://127.0.0.1:9050"})
    try:
        mmt.step_download({}, "https://example.com/x", section="0:01-0:02"); assert False, "fragment poszedł bez proxy"
    except mmt.JobFailed as e:
        assert "proxy" in str(e)
    assert c.post("/api/settings", json={"proxy": ""}).json["proxy"] == "" and mmt.proxy_args() == []
    assert mmt.ENV.get("HTTPS_PROXY") == mmt.os.environ.get("HTTPS_PROXY")
finally:
    mmt.LOCAL_APP = False
    mmt.settings.clear(); mmt.settings.update(old)
    mmt.SETTINGS.write_text(json.dumps(old), encoding="utf-8") if old else mmt.SETTINGS.unlink(missing_ok=True)
    mmt.apply_settings()
    shutil.rmtree(other)

# CORS tylko dla rozszerzeń przeglądarki, nie dla stron WWW
ext = {"Origin": "chrome-extension://abc"}
assert c.options("/api/download", headers={**ext, "Access-Control-Request-Method": "POST"}).headers["Access-Control-Allow-Origin"] == "chrome-extension://abc"
assert c.get("/api/version", headers=ext).headers["Access-Control-Allow-Origin"] == "chrome-extension://abc"
assert "Access-Control-Allow-Origin" not in c.get("/api/version", headers={"Origin": "https://zla-strona.pl"}).headers
assert "Access-Control-Allow-Origin" not in c.get("/api/files", headers=ext).headers

# lista zadań (linki, dziennik) nie trafia na dysk; numery zadań się nie powtarzają
assert not list(mmt.DATA.glob("histor*"))
j4 = add_job("test 4", lambda job: (gate.wait(0), [])[1])
assert j4["id"] > j3["id"]
assert c.post("/api/jobs/clear").status_code == 200
assert wait(lambda: j4["status"] == "gotowe") and c.post("/api/jobs/clear") and not c.get("/api/jobs").json

# stare polskie nazwy plików danych (sprzed 1.8.0) przechodzą na nowe
(mmt.DATA / "_stary.json").write_text("x")
assert mmt.data_file("_nowy.json", "_stary.json").read_text() == "x" and not (mmt.DATA / "_stary.json").exists()
(mmt.DATA / "_nowy.json").unlink()

# 31+ linków naraz: lista przycina tylko zakończone, czekające zostają widoczne (i da się je anulować)
hold = threading.Event()
many = [add_job(f"lista {i}", lambda job: (hold.wait(10), [])[1]) for i in range(35)]
assert all(j in mmt.jobs for j in many)
hold.set()
assert wait(lambda: all(j["status"] == "gotowe" for j in many), 30)
add_job("po liście", lambda job: [])
assert len(mmt.jobs) <= 31 and c.post("/api/jobs/clear")
few = [add_job(f"krótka {i}", lambda job: []) for i in range(20)]
assert wait(lambda: all(j["status"] == "gotowe" for j in few))
add_job("jeszcze jedna", lambda job: [])
assert all(j in mmt.jobs for j in few) and c.post("/api/jobs/clear")  # krótka lista: nic nie znika

# ZIP całego folderu (playlisty) i ochrona przed ../
d = DIRS["audio"] / "_test playlista"
d.mkdir(exist_ok=True)
(d / "001 - a.mp3").write_bytes(b"a"); (d / "002 - b.mp3").write_bytes(b"bb"); (d / "x.mp3.part").write_bytes(b"?")
try:
    r = c.get("/zip/audio/_test playlista")
    assert r.status_code == 200 and "_test playlista.zip" in r.headers["Content-Disposition"], r.status_code
    z = zipfile.ZipFile(io.BytesIO(r.data))
    assert z.namelist() == ["_test playlista/001 - a.mp3", "_test playlista/002 - b.mp3"], z.namelist()
    r.close()
finally:
    shutil.rmtree(d)
assert c.get("/zip/audio/..").status_code == 404
assert c.get("/zip/audio/../web").status_code == 404
assert c.get("/zip/nope/x").status_code == 404

# serwer (nie program na komputerze) nie otwiera folderów na dysku; Pobrane są wykrywane
assert c.post("/api/open/1").status_code == 404
assert downloads_dir().is_dir(), downloads_dir()

# transkrypcja przez whisper.cpp: tylko karta dedykowana (uma: 0), zintegrowana jest wolniejsza od procesora
sys.path.insert(0, str(mmt.BASE / "transcription"))
import transcribe
intel = "ggml_vulkan: 0 = Intel(R) UHD Graphics (Intel Corporation) | uma: 1 | rebar: 1 | fp16: 1\n"
nvidia = "ggml_vulkan: 1 = Quadro RTX 3000 (NVIDIA) | uma: 0 | rebar: 0 | fp16: 1\n"
assert transcribe._pick_gpu(["ggml_vulkan: Found 2 Vulkan devices:\n", intel, nvidia]) == 1
assert transcribe._pick_gpu([intel]) is None
assert transcribe._pick_gpu(["ggml_vulkan: 0 = AMD Radeon RX 7600 (AMD proprietary driver) | uma: 0 | fp16: 1\n"]) == 0

# obca strona nie steruje programem: DNS rebinding (nazwa domeny jako Host) i CSRF (obcy Origin przy POST)
assert c.get("/api/settings", headers={"Host": "zly-serwis.example:8000"}).status_code == 403
assert c.get("/api/settings", headers={"Host": "192.168.1.20:8000"}).status_code == 200  # telefon w sieci
assert c.get("/api/settings", headers={"Host": "[::1]:8000"}).status_code == 200
evil = {"Origin": "https://zly-serwis.example"}
assert c.post("/api/jobs/clear", headers=evil).status_code == 403
assert c.post("/api/upload", headers=evil, data={"file": (io.BytesIO(b"x"), "a.mp3")}).status_code == 403
assert c.post("/api/delete", headers={"Origin": "null"}, json={}).status_code == 403
assert c.post("/api/jobs/clear", headers={"Origin": "http://localhost"}).status_code == 200  # nasza strona
assert c.post("/api/download", headers={"Origin": "chrome-extension://abc"}, json={"url": "x"}).status_code == 400  # rozszerzenie wpuszczone
assert c.post("/api/jobs/clear", headers={"Origin": "chrome-extension://abc"}).status_code == 403
# nagłówki: bez ramek na obcych stronach, bez zgadywania typu pliku
h = c.get("/").headers
assert h["X-Frame-Options"] == "DENY" and "frame-ancestors 'none'" in h["Content-Security-Policy"], h
assert c.get("/api/version").headers["X-Content-Type-Options"] == "nosniff"
# wgrywanie: nazwa z dyskiem albo strumieniem NTFS nie wychodzi poza bibliotekę
for trick, safe in (("d:zly.mp3", "d_zly.mp3"), ("a.txt:ukryty.mp3", "a.txt_ukryty.mp3")):
    r = c.post("/api/upload", data={"file": (io.BytesIO(b"x"), trick)})
    assert r.json == [{"kind": "audio", "name": safe}], (trick, r.data)
    (DIRS["audio"] / safe).unlink()
r = c.post("/api/upload", data={"file": (io.BytesIO(b"x"), "a" * 300 + ".mp3")})  # długa nazwa nie gubi końcówki
assert r.json == [{"kind": "audio", "name": "a" * 150 + ".mp3"}], r.data
(DIRS["audio"] / r.json[0]["name"]).unlink()
# pliki z biblioteki w piaskownicy (sandbox), strona programu bez
(DIRS["audio"] / "_sb.mp3").write_bytes(b"x")
assert "sandbox" not in c.get("/files/audio/_sb.mp3").headers["Content-Security-Policy"]  # inaczej nie gra w nowej karcie
(DIRS["audio"] / "_sb.mp3").unlink()
(DIRS["text"] / "_sb.html").write_bytes(b"<script>alert(1)</script>")
assert c.get("/files/text/_sb.html").headers["Content-Security-Policy"].startswith("sandbox")
(DIRS["text"] / "_sb.html").unlink()
assert "sandbox" not in c.get("/").headers["Content-Security-Policy"]
# zarezerwowane nazwy Windows (urządzenia) dostają "_" z przodu, zwykłe zostają
assert safe_name("CON") == "_CON" and safe_name("nul.mp3") == "_nul.mp3" and safe_name("Com1.txt") == "_Com1.txt"
assert safe_name("Console") == "Console" and safe_name("CONTROL.mp3") == "CONTROL.mp3"
# nowa wersja: liczby, nie tekst (1.4.10 > 1.4.9); śmieci z sieci ignorowane
from app import newer
assert newer("v1.4.10", "1.4.9") == "1.4.10" and newer("1.5.0", "1.4.1") == "1.5.0"
assert newer("v1.4.1", "1.4.1") is None and newer("v1.3.9", "1.4.1") is None
assert newer("<script>", "1.0.0") is None and newer(None, "1.0.0") is None and newer("v2.0.0-beta", "1.0.0") is None
# okładka: tylko z albumem; bez albumu (kadr z filmu) albo bez obrazka - 404 i ikonka; ../ nie wychodzi z biblioteki
from mutagen.id3 import ID3, APIC, TALB
cov = DIRS["audio"] / "_cover.mp3"
cov.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 400)
tags = ID3(); tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=b"JPEGDATA")); tags.save(cov)
assert c.get("/api/cover/audio/_cover.mp3").status_code == 404  # kadr bez albumu
tags.add(TALB(encoding=3, text="Album")); tags.save(cov)
r = c.get("/api/cover/audio/_cover.mp3")
assert r.status_code == 200 and r.data == b"JPEGDATA" and r.mimetype == "image/jpeg", r.status_code
cov.unlink()
assert c.get("/api/cover/audio/../app.py").status_code == 404 and c.get("/api/cover/zle/x.mp3").status_code == 404
# "Dostęp z telefonu": tylko z kluczem z QR, telefon nie zmienia folderów ani nie otwiera niczego na komputerze
mmt.LOCAL_APP = True
tel = {"REMOTE_ADDR": "192.168.1.50"}
phone_c = app.test_client()
assert c.get("/api/phone").json == {"on": False}
assert phone_c.get("/api/files", environ_base=tel).status_code == 403  # wyłączone - nic
assert phone_c.post("/api/phone", json={"on": True}, environ_base=tel, headers={"Origin": "http://localhost"}).status_code == 403
busy = socket.socket()  # pierwszy port zajęty przez inny program - bierzemy następny
try:
    busy.bind(("0.0.0.0", 8100)); busy.listen()
except OSError:
    pass  # już jest zajęty
p = c.post("/api/phone", json={"on": True}).json
busy.close()
assert ":8100/" not in p["url"], p["url"]
key = p["url"].split("?k=")[1]
assert p["on"] and p["qr"].startswith("data:image/svg+xml") and ":81" in p["url"], p["url"]
assert phone_c.get("/api/files", environ_base=tel).status_code == 401  # bez klucza
t0 = time.time()
assert phone_c.get("/?k=zly", environ_base=tel).status_code == 401 and time.time() - t0 >= 1
r = phone_c.get("/?k=" + key, environ_base=tel)
assert r.status_code == 302 and r.location == "/" and "mmt_k=" in r.headers["Set-Cookie"] and "HttpOnly" in r.headers["Set-Cookie"]
assert phone_c.get("/api/files", environ_base=tel).status_code == 200  # ciasteczko
page = phone_c.get("/", environ_base=tel).data.decode()
assert "const LOCAL = '' === '1'" in page  # telefon dostaje stronę jak na serwerze
assert phone_c.get("/api/settings", environ_base=tel).json["local"] is False
assert phone_c.post("/api/settings", json={"video": "C:\\"}, environ_base=tel).status_code == 403
assert phone_c.post("/api/open-extension", environ_base=tel).status_code == 404
assert phone_c.post("/api/reveal", json={"kind": "video", "name": "x.mp4"}, environ_base=tel).status_code == 404
assert phone_c.get("/api/phone", environ_base=tel).status_code == 403
assert c.get("/").data.decode().count("const LOCAL = '1' === '1'") == 1  # okno programu dalej lokalne
c.post("/api/phone", json={"on": False})
assert phone_c.get("/api/files", environ_base=tel).status_code == 403  # wyłączone - ciasteczko już nic nie daje
mmt.LOCAL_APP = False

# aplikacja na telefon: bez klucza nic (127.0.0.1 widzą wszystkie aplikacje), nie ma transkrypcji, ustawienia działają
old = mmt.KEY, mmt.ANDROID, mmt.FORMATS
mmt.KEY, mmt.ANDROID, mmt.FORMATS = "klucz", "/sdcard/x", ("video", "audio")
apk = app.test_client()
assert apk.get("/api/files").status_code == apk.post("/api/delete", json={}).status_code == 401
assert apk.get("/?k=klucz").status_code == 302 and apk.get("/api/files").status_code == 200
assert '<body class="android">' in apk.get("/").data.decode()
assert apk.post("/api/download", json={"url": yt, "format": "text"}).status_code == 400
assert apk.post("/api/transcribe", json={}).status_code == 404
mmt._latest[:] = ["99.0.0", mmt.time.time()]
assert apk.get("/api/update").json == {"version": "99.0.0", "self_update": False}  # tylko powiadamia; paczka z Linuksa nie dla telefonu
assert apk.post("/api/update/install").status_code == 404
# po 6 godzinach pyta znowu (na telefonie program działa w tle całymi dniami); bez internetu zostaje to, co wiedział
mmt_fetch = mmt.fetch
mmt._latest[:] = [None, mmt.time.time()]
mmt.fetch = lambda *a, **k: '{"tag_name": "v99.0.1"}'
assert apk.get("/api/update").json["version"] is None
mmt._latest[1] -= 7 * 3600
assert apk.get("/api/update").json["version"] == "99.0.1"
mmt._latest[1] -= 7 * 3600
mmt.fetch = lambda *a, **k: 1 / 0
assert apk.get("/api/update").json["version"] == "99.0.1"
mmt.fetch = mmt_fetch
mmt._latest.clear()
assert apk.post("/api/settings", json={"video": "wzgledna"}).status_code == 400  # wpuszczone, tylko zła ścieżka
mmt.KEY, mmt.ANDROID, mmt.FORMATS = old
assert "<body>" in c.get("/").data.decode()

# podgląd szukania po tytule: dane z Deezera i mała okładka tylko z CDN Deezera (bez internetu w teście)
calls = []
def fake_fetch(url, raw=False, headers=None):
    calls.append(url)
    if "api.deezer.com/search" in url:
        hits = [{"artist": {"name": "Travis Scott"}, "title": "Nightcrawler", "duration": 321, "album": {"title": "Rodeo", "cover_xl": "https://x.dzcdn.net/c/1000x1000-0.jpg"}},
                {"artist": {"name": "Travis Scott"}, "title": "FE!N (feat. Playboi Carti)", "duration": 191, "album": {"title": "UTOPIA", "cover_xl": "https://x.dzcdn.net/c/1000x1000-0.jpg"}}]
        return json.dumps({"data": [] if "nic" in url else hits})
    return b"JPG" if raw else "JPG"
mmt_fetch, mmt.fetch = mmt.fetch, fake_fetch
try:
    a, b = c.post("/api/preview", json={"queries": ["Travis Scott - FE!N", "nic takiego"]}).json
    assert a["found"] and a["title"].startswith("FE!N") and a["album"] == "UTOPIA" and a["cover"] == "data:image/jpeg;base64,SlBH", a  # nie Nightcrawler
    assert any("/120x120-" in u for u in calls)
    assert not b["found"] and b["cover"] == "" and b["query"] == "nic takiego"
finally:
    mmt.fetch = mmt_fetch
assert mmt.text_options({"model": "small", "language": "de"}) == ("small", "de")  # języki programu = języki transkrypcji

# okienka systemowe (zegarek, powiadomienia) mają komplet tekstów w każdym języku programu
assert set(mmt.SYS_TEXT) == set(mmt.LANGUAGES[1:]) and all(len(t) == 7 and all(t) for t in mmt.SYS_TEXT.values())
assert set(mmt.WIN_LANG.values()) == set(mmt.SYS_TEXT) and mmt.system_lang() in mmt.SYS_TEXT


# aktualizacja Mac/Linux: paczka z "../" albo spoza MULTImediaTOOL/ odrzucona, dobra rozpakowana; z serwera niedostępna
def zip_of(*files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n in files:
            z.writestr(n, b"ok")
    return b.getvalue()
d = Path(tempfile.mkdtemp())
for bad in (zip_of("MULTImediaTOOL/web/app.py", "MULTImediaTOOL/../zly"), zip_of("inny/a"), zip_of("/MULTImediaTOOL/a"), zip_of()):
    try:
        mmt.unpack_update(bad, d)
        raise AssertionError("przyjęta zła paczka")
    except ValueError:
        pass
assert not any(d.iterdir()) and not (d.parent / "zly").exists()
mmt.unpack_update(zip_of("MULTImediaTOOL/web/a.txt"), d)
assert (d / "web" / "a.txt").read_bytes() == b"ok"
shutil.rmtree(d)
assert c.post("/api/update/install").status_code == 404

# yt-dlp w telefonie (android/ytdlp.py): działa z rozpakowanej paczki, a przerwana aktualizacja nie psuje obecnej wersji
def ytdlp_zip(path, version):  # udawana paczka: "-U" podmienia własny plik na ten z sieci, a bez sieci urywa zapis
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("yt_dlp/__init__.py", f"def main():\n    import sys\n    print({version!r}, __file__, sys.argv[1:])")
        z.writestr("__main__.py", "import pathlib, sys\nme = pathlib.Path(sys.argv[0]); net = me.with_name('siec')\n"
                                  "me.write_bytes(net.read_bytes() if net.exists() else b'urwane'); sys.exit(not net.exists())")
d = Path(tempfile.mkdtemp())
shutil.copy(Path(__file__).parent.parent / "android" / "ytdlp.py", d / "yt-dlp")
ytdlp = lambda *args: subprocess.run([sys.executable, d / "yt-dlp", *args], capture_output=True, text=True)
ytdlp_zip(d / "yt-dlp.zip", "v1")
assert ytdlp("-U").returncode == 1 and "v1" in ytdlp("link").stdout
ytdlp_zip(d / "siec", "v2")
assert ytdlp("-U").returncode == 0
r = ytdlp("link")
assert "v2" in r.stdout and "tmp-" not in r.stdout and "'--windows-filenames', 'link']" in r.stdout, r
assert str(mmt.BASE) not in r.stdout and len(list(d.glob("yt-dlp-*"))) == 2  # stara wersja znika dopiero przy następnej aktualizacji
shutil.rmtree(d)

# hasło: złe próby naraz idą po kolei (sekunda każda), dobre przechodzi od razu
import base64 as b64
mmt.PASSWORD = "tajne"
basic = lambda pw: {"Authorization": "Basic " + b64.b64encode(f"x:{pw}".encode()).decode()}
t0 = time.time()
bad = [threading.Thread(target=lambda: app.test_client().get("/api/version", headers=basic("zle"))) for _ in range(3)]
[t.start() for t in bad]; [t.join() for t in bad]
assert time.time() - t0 >= 2.9, "równoległe złe hasła nie czekają w kolejce"
assert c.get("/api/version", headers=basic("tajne")).status_code == 200
assert c.get("/api/version").status_code == 401
mmt.PASSWORD = None
print("OK")
