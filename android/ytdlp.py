"""yt-dlp w telefonie: aplikacja kładzie ten plik jako tools/yt-dlp, a prawdziwy program obok, jako tools/yt-dlp.zip.

Z paczki ZIP Python czyta wszystko od nowa przy każdym starcie (6 s na telefonie). Rozpakowana raz na wersję
startuje w 1,5 s, a przygotowany raz odtwarzacz YouTube skraca kolejne pobrania o 20-40 s."""
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ZIP = Path(__file__).resolve().with_name("yt-dlp.zip")


def folder():
    return ZIP.with_name(f"yt-dlp-{ZIP.stat().st_mtime_ns:x}")


def update():
    """Aktualizujemy kopię: yt-dlp zapisuje swój plik w miejscu, więc przerwany zapis popsułby go na stałe."""
    mark = ZIP.with_name("sprawdzone")
    if mark.exists() and time.time() - mark.stat().st_mtime < 6 * 3600:  # serwer startuje z każdym otwarciem aplikacji
        return 0
    for d in [*ZIP.parent.glob("yt-dlp-*"), *ZIP.parent.glob("tmp-*")]:  # poprzednie wersje; obecnej może używać inne zadanie
        if d != folder():
            shutil.rmtree(d, ignore_errors=True)
    new = ZIP.with_name("yt-dlp.nowy")
    shutil.copy2(ZIP, new)  # z datą pliku - bez nowej wersji folder() się nie zmienia
    code = subprocess.call([sys.executable, str(new), "-U"])
    if code == 0 and zipfile.is_zipfile(new):
        os.replace(new, ZIP)
        mark.touch()
    return code


def unpack():
    d = folder()
    if not d.is_dir():
        tmp = ZIP.with_name(f"tmp-{os.getpid()}")
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(tmp)
        try:
            tmp.rename(d)
        except OSError:  # drugie zadanie rozpakowało szybciej
            shutil.rmtree(tmp, ignore_errors=True)
    return str(d)


if __name__ == "__main__":
    if sys.argv[1:] == ["-U"]:
        sys.exit(update())
    sys.path.insert(0, unpack())
    import yt_dlp
    try:  # wbudowana, ale domyślnie wyłączona pamięć przygotowanego odtwarzacza; 4,7 MB na wersję, trzymamy cztery
        from yt_dlp.extractor.youtube.jsc._builtin.ejs import EJSBaseJCP
        EJSBaseJCP._ENABLE_PREPROCESSED_PLAYER_CACHE = True
        players = Path(os.environ["XDG_CACHE_HOME"], "yt-dlp", "challenge-solver").glob("player*")
        for f in sorted(players, key=lambda f: f.stat().st_mtime)[:-4]:
            f.unlink(missing_ok=True)
    except Exception as e:  # inna budowa w nowej wersji yt-dlp: tylko wolniej
        print(f"[mmt] bez pamięci odtwarzacza: {e!r}")
    sys.argv[1:1] = ["--js-runtimes", "quickjs", "--windows-filenames"]  # pamięć telefonu nie przyjmuje w nazwach : ? "
    yt_dlp.main()
