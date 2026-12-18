#!/usr/bin/env python3
r"""
transcribe.py — transkrypcja i podsumowanie audio z linii komend.

Dwa tryby transkrypcji:
  --mode local   -> whisper działający lokalnie na Twoim komputerze (offline, za darmo,
                     wymaga zainstalowania pakietu faster-whisper lub openai-whisper)
  --mode api     -> wysyła audio do chmury (OpenAI lub Groq), wymaga klucza API

Dwa tryby podsumowania:
  --summary-mode local -> proste podsumowanie ekstrakcyjne, offline, bez klucza API
  --summary-mode api    -> podsumowanie przez LLM (OpenAI / Anthropic / Groq), wymaga klucza API

Tryb auto-wykrywania (bez podawania ścieżki):
  python transcribe.py
  -> szuka folderów 'audio' i 'transcribed' JEDEN POZIOM WYŻEJ niż folder ze
     skryptem (np. skrypt w ...\a\b\, foldery w ...\a\audio i ...\a\transcribed),
     tworzy je jeśli ich brak i prosi o wrzucenie nagrań do 'audio'. Dzięki temu
     cały folder ze skryptem można skopiować na inny komputer i po prostu go
     uruchomić.

Przykłady z podaną ścieżką:
  python transcribe.py nagranie.mp3
  python transcribe.py nagranie.mp3 --mode local --model small --summarize
  python transcribe.py nagranie.mp3 --mode api --provider groq --summarize --summary-mode api
  python transcribe.py folder_z_nagraniami/ --mode local --summarize

Klucze API (ustaw jako zmienne środowiskowe, tylko jeśli używasz trybu api):
  OPENAI_API_KEY
  GROQ_API_KEY
  ANTHROPIC_API_KEY
"""

import argparse
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import shutil
from collections import Counter
from pathlib import Path

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".ogg", ".flac", ".aac", ".webm", ".wma"}
OPENAI_SIZE_LIMIT_BYTES = 24 * 1024 * 1024  # API OpenAI/Groq limit to 25 MB, zostawiamy zapas

_SPINNER_FRAMES = ["-", "\\", "|", "/"]

# --------------------------------------------------------------------------
# Narzędzia pomocnicze
# --------------------------------------------------------------------------

def log(msg):
    print(f"[transkrybuj] {msg}", flush=True)


def err(msg):
    print(f"[transkrybuj][BŁĄD] {msg}", file=sys.stderr, flush=True)


def run_with_spinner(label, func, *args, **kwargs):
    """Uruchamia func(*args, **kwargs) w tle i pokazuje w konsoli nazwę działania
    razem z kręcącym się spinnerem (- \\ | /) oraz upływającym czasem, np.:
        [transkrybuj] Transkrybuję audio... /  (12s)
    Po zakończeniu zwraca wynik func albo podnosi wyjątek, który func rzucił."""
    box = {}

    def target():
        try:
            box["value"] = func(*args, **kwargs)
        except BaseException as e:  # przekazujemy dalej, łącznie z SystemExit z sys.exit()
            box["error"] = e

    t = threading.Thread(target=target, daemon=True)
    start = time.time()
    t.start()

    spinner = itertools.cycle(_SPINNER_FRAMES)
    interactive = sys.stdout.isatty()
    while t.is_alive():
        elapsed = time.time() - start
        line = f"[transkrybuj] {label}...  {next(spinner)}  ({elapsed:0.0f}s)"
        if interactive:
            sys.stdout.write("\r" + line.ljust(90))
            sys.stdout.flush()
        t.join(timeout=0.12)

    elapsed = time.time() - start
    done_line = f"[transkrybuj] {label}... gotowe ({elapsed:0.0f}s)"
    if interactive:
        sys.stdout.write("\r" + done_line.ljust(90) + "\n")
    else:
        print(done_line)
    sys.stdout.flush()

    if "error" in box:
        raise box["error"]
    return box.get("value")


def run_with_progress(label, total, func, *args, **kwargs):
    """Jak run_with_spinner, ale func dostaje jako PIERWSZY argument funkcję
    on_progress(current) do zgłaszania rzeczywistego postępu (w tych samych
    jednostkach co `total`, np. sekundy audio już przetworzone). Pokazuje pasek
    postępu w %, np.:
        [transkrybuj] Transkrybuję audio  /  [#############-----------]  54.2%  (37s)
    Gdy total jest None/0 (nieznana długość nagrania), spada z powrotem do
    samego spinnera bez paska %."""
    state = {"current": 0.0}

    def on_progress(value):
        state["current"] = value

    box = {}

    def target():
        try:
            box["value"] = func(on_progress, *args, **kwargs)
        except BaseException as e:
            box["error"] = e

    t = threading.Thread(target=target, daemon=True)
    start = time.time()
    t.start()

    spinner = itertools.cycle(_SPINNER_FRAMES)
    interactive = sys.stdout.isatty()
    bar_width = 24
    while t.is_alive():
        elapsed = time.time() - start
        frame = next(spinner)
        if total:
            current = max(0.0, min(state["current"], total))
            pct = current / total * 100
            filled = int(bar_width * pct / 100)
            bar = "#" * filled + "-" * (bar_width - filled)
            line = f"[transkrybuj] {label}  {frame}  [{bar}] {pct:5.1f}%  ({elapsed:0.0f}s)"
        else:
            line = f"[transkrybuj] {label}...  {frame}  ({elapsed:0.0f}s)"
        if interactive:
            sys.stdout.write("\r" + line.ljust(100))
            sys.stdout.flush()
        t.join(timeout=0.12)

    elapsed = time.time() - start
    if total:
        done_line = f"[transkrybuj] {label}  [{'#' * bar_width}] 100.0%  gotowe ({elapsed:0.0f}s)"
    else:
        done_line = f"[transkrybuj] {label}... gotowe ({elapsed:0.0f}s)"
    if interactive:
        sys.stdout.write("\r" + done_line.ljust(100) + "\n")
    else:
        print(done_line)
    sys.stdout.flush()

    if "error" in box:
        raise box["error"]
    return box.get("value")


def check_ffmpeg():
    if shutil.which("ffmpeg") is None:
        err("Nie znaleziono ffmpeg w systemie. Zainstaluj go i spróbuj ponownie:\n"
            "  Windows: winget install ffmpeg   (albo pobierz z https://ffmpeg.org)\n"
            "  macOS:   brew install ffmpeg\n"
            "  Linux:   sudo apt install ffmpeg")
        sys.exit(1)


def collect_audio_files(path_arg):
    p = Path(path_arg)
    if p.is_file():
        return [p]
    if p.is_dir():
        files = sorted(f for f in p.rglob("*") if f.suffix.lower() in AUDIO_EXTS)
        if not files:
            err(f"Nie znaleziono plików audio w folderze: {p}")
            sys.exit(1)
        return files
    err(f"Nie znaleziono pliku ani folderu: {p}")
    sys.exit(1)


def ffprobe_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, check=True,
        )
        return float(out.stdout.strip())
    except Exception:
        return None


def to_wav16k(src_path, dst_path):
    """Konwertuje dowolny plik audio/wideo do WAV mono 16kHz (format lubiany przez whisper)."""
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src_path), "-ac", "1", "-ar", "16000",
         "-vn", str(dst_path)],
        capture_output=True, check=True,
    )


def to_compressed_mp3(src_path, dst_path, bitrate="64k"):
    """Konwertuje do skompresowanego mp3 (mniejszy rozmiar pliku pod limity API)."""
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src_path), "-ac", "1", "-ar", "16000",
         "-b:a", bitrate, "-vn", str(dst_path)],
        capture_output=True, check=True,
    )


def split_into_chunks(src_wav_path, chunk_seconds, out_dir):
    """Dzieli plik WAV na kawałki po chunk_seconds sekund. Zwraca listę ścieżek."""
    pattern = str(Path(out_dir) / "chunk_%04d.wav")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src_wav_path), "-f", "segment",
         "-segment_time", str(chunk_seconds), "-c", "copy", pattern],
        capture_output=True, check=True,
    )
    return sorted(Path(out_dir).glob("chunk_*.wav"))


# --------------------------------------------------------------------------
# Transkrypcja: tryb lokalny (whisper offline)
# --------------------------------------------------------------------------

_local_model_cache = {}

# Fragmenty komunikatów błędów, po których poznajemy, że problem to brakujące/złe
# biblioteki CUDA (np. cublas64_12.dll), a nie coś innego.
_GPU_ERROR_HINTS = ("cublas", "cudnn", "libcuda", "nvcuda", "cuda driver",
                     "cuda_", "cuda error", "no cuda")


def _is_gpu_related_error(exc):
    return any(hint in str(exc).lower() for hint in _GPU_ERROR_HINTS)


def _add_nvidia_dll_paths():
    """Windows: biblioteki CUDA instalowane przez pip (nvidia-cublas-cu12, nvidia-cudnn-cu12)
    nie trafiają same do PATH, więc faster-whisper ich nie widzi i spada na CPU."""
    try:
        import nvidia
    except ImportError:
        return
    for root in nvidia.__path__:
        for bin_dir in Path(root).glob("*/bin"):
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(bin_dir))


# whisper.cpp z Vulkanem: liczy na kartach AMD i Intel (oraz NVIDIA bez bibliotek CUDA), których faster-whisper nie umie.
# Zbudowany program leży obok, w folderze "whisper" (instrukcja budowania w README).
WHISPER_CLI = Path(__file__).resolve().parent.parent / "whisper" / "whisper-cli.exe"


def _cuda_ready():
    """Karta NVIDIA z bibliotekami CUDA z pip - wtedy faster-whisper na GPU jest najszybszy."""
    try:
        import ctranslate2
        import nvidia.cublas  # noqa: F401 - bez tych bibliotek faster-whisper na GPU i tak spada na CPU
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _pick_gpu(lines):
    """Numer pierwszej karty dedykowanej z listy kart whisper.cpp ("ggml_vulkan: 1 = ... | uma: 0 | ...") albo None.
    Zintegrowane (uma: 1, np. Intel UHD) pomijamy - zmierzone: 5 min nagrania 190 s, a procesor 86 s."""
    found = [re.match(r"ggml_vulkan: (\d+) = .*\| uma: (\d)", s) for s in lines]
    return next((int(m[1]) for m in found if m and m[2] == "0"), None)


def _run_whisper_cpp(on_progress, model_path, wav_path, language, duration, dev=None):
    """Zwraca tekst albo None, gdy nie ma karty dedykowanej (wtedy liczy procesor w faster-whisper)."""
    out = Path(wav_path).with_name("whisper-cpp")
    # -nfa: w v1.9.6 flash attention na NVIDIA (coopmat2) daje zapętlony bełkot; bez niego tekst dobry i szybciej
    cmd = [str(WHISPER_CLI), "-m", str(model_path), "-f", str(wav_path), "-l", language or "auto",
           "-t", str(min(8, os.cpu_count() or 4)), "-nfa", "-otxt", "-of", str(out), "-pp",
           *(["-dev", str(dev)] if dev is not None else [])]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace")
    seen, tail = [], []
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-8:]
        if dev is None and len(seen) < 50:
            seen.append(line)
        if "no GPU found" in line:
            proc.kill()
            proc.wait()
            return None
        # lista kart jest już wypisana, a model jeszcze nie trafił na kartę: zła karta = start od nowa na właściwej
        if dev is None and line.startswith("load_backend: loaded Vulkan"):
            dev = _pick_gpu(seen)
            if dev != 0:
                proc.kill()
                proc.wait()
                return None if dev is None else _run_whisper_cpp(on_progress, model_path, wav_path, language, duration, dev)
        if (m := re.search(r"progress =\s*(\d+)%", line)) and duration:
            on_progress(int(m[1]) / 100 * duration)
    if proc.wait() != 0:
        raise RuntimeError("whisper.cpp zakończył się błędem: " + " | ".join(tail))
    lines = out.with_suffix(".txt").read_text(encoding="utf-8").splitlines()
    return " ".join(s.strip() for s in lines if s.strip())


def transcribe_vulkan(wav_path, model_size, language, duration):
    """Transkrypcja na karcie graficznej przez whisper.cpp (Vulkan). None = brak karty, liczymy na CPU."""
    from huggingface_hub import hf_hub_download
    model_path = run_with_spinner(f"Ładowanie modelu whisper.cpp '{model_size}' (pierwsze uruchomienie pobiera model)",
                                  hf_hub_download, "ggerganov/whisper.cpp", f"ggml-{model_size}.bin")
    return run_with_progress("Transkrybuję audio na karcie graficznej (Vulkan)", duration, _run_whisper_cpp,
                             model_path, wav_path, language, duration)


def _load_local_model(model_size, device):
    """Ładuje (i pobiera przy pierwszym użyciu) model whisper. Zwraca (rodzaj, model)."""
    if device != "cpu":
        _add_nvidia_dll_paths()
    try:
        from faster_whisper import WhisperModel
        key = ("faster", model_size, device)
        if key not in _local_model_cache:
            compute_type = "int8" if device == "cpu" else "float16" if device == "cuda" else "auto"
            _local_model_cache[key] = WhisperModel(model_size, device=device, compute_type=compute_type)
        return "faster", _local_model_cache[key]
    except ImportError:
        pass

    try:
        import whisper
        key = ("openai", model_size, device)
        if key not in _local_model_cache:
            wd = None if device == "auto" else device
            _local_model_cache[key] = whisper.load_model(model_size, device=wd)
        return "openai", _local_model_cache[key]
    except ImportError:
        raise RuntimeError(
            "Tryb lokalny wymaga pakietu 'faster-whisper' albo 'openai-whisper'.\n"
            "Zainstaluj jeden z nich (na swoim komputerze, z pełnym internetem):\n"
            "  pip install faster-whisper\n"
            "lub:\n"
            "  pip install openai-whisper"
        )


def _run_faster_whisper_progress(on_progress, model, wav_path, language):
    """faster-whisper zwraca segmenty jeden po drugim, w miarę jak je dekoduje —
    każdy segment ma seg.end (znacznik czasu w sekundach, dokąd nagranie już
    przetworzono). Dzięki temu możemy zgłaszać rzeczywisty postęp %, a nie
    tylko upływający czas."""
    # Podajemy gotowe próbki zamiast ścieżki: faster-whisper czyta pliki przez PyAV,
    # a nowe PyAV (>=15) nie obsługuje już jego wywołania (metadata_errors). WAV i tak robi ffmpeg.
    import wave
    import numpy as np
    with wave.open(str(wav_path), "rb") as w:
        audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
    segments, info = model.transcribe(audio, language=language, vad_filter=True)
    texts = []
    for seg in segments:
        texts.append(seg.text.strip())
        on_progress(seg.end)
    return " ".join(texts).strip()


def _run_openai_whisper(on_progress, model, wav_path, language):
    # oryginalny pakiet openai-whisper nie zgłasza postępu w trakcie pracy —
    # dostajemy wynik dopiero po zakończeniu całości, więc pasek % nie jest tu możliwy.
    result = model.transcribe(str(wav_path), language=language)
    return result["text"].strip()


def transcribe_local(wav_path, model_size="small", language=None, duration=None, device="cpu"):
    """Transkrybuje lokalnie przy pomocy faster-whisper (preferowane) lub openai-whisper.
    Jeśli device to 'cuda'/'auto' i po drodze zabraknie bibliotek CUDA/cuBLAS
    (typowy problem na komputerach bez poprawnie zainstalowanego CUDA Toolkit),
    automatycznie przełącza się na CPU i próbuje jeszcze raz.
    'auto' bez CUDA (np. karta AMD/Intel) najpierw próbuje karty graficznej przez whisper.cpp (Vulkan)."""
    if device == "vulkan" or (device == "auto" and WHISPER_CLI.exists() and not _cuda_ready()):
        try:
            text = transcribe_vulkan(wav_path, model_size, language, duration)
            if text is not None:
                return text
            log("whisper.cpp nie znalazł karty graficznej - liczę na procesorze.")
        except Exception as e:
            log(f"Karta graficzna (Vulkan) niedostępna ({e}) - liczę na procesorze.")
        device = "cpu"
    already_loaded = any(size == model_size and dev == device for (_kind, size, dev) in _local_model_cache)
    label = (f"Ładowanie modelu whisper '{model_size}' ({device}, pierwsze uruchomienie pobiera model)"
             if not already_loaded else f"Wczytuję model whisper '{model_size}' z pamięci podręcznej")
    try:
        kind, model = run_with_spinner(label, _load_local_model, model_size, device)
    except RuntimeError as e:
        err(str(e))
        sys.exit(1)
    except Exception as e:
        if device != "cpu" and _is_gpu_related_error(e):
            log(f"GPU/CUDA niedostępne ({e}). Przełączam się na CPU i próbuję ponownie...")
            return transcribe_local(wav_path, model_size, language, duration, device="cpu")
        raise

    try:
        if kind == "faster":
            return run_with_progress("Transkrybuję audio", duration, _run_faster_whisper_progress,
                                      model, wav_path, language)
        else:
            # brak realnego % dla tego silnika — patrz komentarz w _run_openai_whisper
            return run_with_progress("Transkrybuję audio (silnik bez podglądu %)", None, _run_openai_whisper,
                                      model, wav_path, language)
    except Exception as e:
        if device != "cpu" and _is_gpu_related_error(e):
            log(f"GPU/CUDA niedostępne w trakcie transkrypcji ({e}). Przełączam się na CPU i próbuję ponownie...")
            # ten model na GPU już się nie nada — usuwamy go z pamięci podręcznej i próbujemy na CPU
            _local_model_cache.pop((kind, model_size, device), None)
            return transcribe_local(wav_path, model_size, language, duration, device="cpu")
        raise


# --------------------------------------------------------------------------
# Transkrypcja: tryb API (chmura)
# --------------------------------------------------------------------------

def transcribe_api(audio_path, provider="openai", language=None, label=None):
    return run_with_spinner(label or f"Wysyłam do API ({provider})", _transcribe_api_call,
                             audio_path, provider, language)


def _transcribe_api_call(audio_path, provider, language):
    import requests

    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            err("Brak zmiennej środowiskowej OPENAI_API_KEY.")
            sys.exit(1)
        url = "https://api.openai.com/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {api_key}"}
        data = {"model": "whisper-1"}
        if language:
            data["language"] = language
    elif provider == "groq":
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            err("Brak zmiennej środowiskowej GROQ_API_KEY.")
            sys.exit(1)
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {api_key}"}
        data = {"model": "whisper-large-v3"}
        if language:
            data["language"] = language
    else:
        err(f"Nieznany dostawca API: {provider}")
        sys.exit(1)

    with open(audio_path, "rb") as f:
        files = {"file": (Path(audio_path).name, f)}
        resp = requests.post(url, headers=headers, data=data, files=files, timeout=300)

    if resp.status_code != 200:
        err(f"Błąd API ({provider}): {resp.status_code} {resp.text[:500]}")
        sys.exit(1)

    return resp.json().get("text", "").strip()


# --------------------------------------------------------------------------
# Podsumowanie: tryb lokalny (ekstrakcyjny, bez zależności zewnętrznych)
# --------------------------------------------------------------------------

_STOPWORDS_PL_EN = set("""
i w z na do nie że to jest się co jak o ale za od po dla przez u albo lub czy
tak nie już tylko bardzo być był była było byli można trzeba więc ten ta te
tego tej tych mnie mi ci ci go ją je ich im nam was ma ją są był bez pod nad
niż przy między ponad wobec oraz jego jej ich jestem jesteś jesteśmy jesteście
the a an is are was were be been being to of and or in on for with as at by
from that this these those it its i you he she we they them his her our your
their not no so if then than there here what which who whom
""".split())


def summarize_local(text, num_sentences=5):
    """Bardzo prosty, ale skuteczny algorytm ekstrakcyjny (częstość słów -> ranking zdań)."""
    sentences = re.split(r"(?<=[.!?…])\s+", text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    if len(sentences) <= num_sentences:
        return text.strip()

    words = re.findall(r"\b\w+\b", text.lower())
    freq = Counter(w for w in words if w not in _STOPWORDS_PL_EN and len(w) > 2)
    if not freq:
        return " ".join(sentences[:num_sentences])
    max_freq = max(freq.values())
    for w in freq:
        freq[w] /= max_freq

    scores = []
    for idx, sent in enumerate(sentences):
        sent_words = re.findall(r"\b\w+\b", sent.lower())
        if not sent_words:
            score = 0
        else:
            score = sum(freq.get(w, 0) for w in sent_words) / len(sent_words)
        # lekki bonus dla zdań na początku (często niosą kontekst)
        if idx < 3:
            score *= 1.15
        scores.append((score, idx, sent))

    top = sorted(scores, key=lambda x: x[0], reverse=True)[:num_sentences]
    top_sorted_by_position = sorted(top, key=lambda x: x[1])
    return " ".join(s for _, _, s in top_sorted_by_position)


# --------------------------------------------------------------------------
# Podsumowanie: tryb API (LLM)
# --------------------------------------------------------------------------

def summarize_api(text, provider="openai"):
    return run_with_spinner(f"Tworzę podsumowanie przez API ({provider})", _summarize_api_call,
                             text, provider)


def _summarize_api_call(text, provider):
    import requests

    prompt = (
        "Podsumuj poniższą transkrypcję nagrania audio w kilku zwięzłych punktach "
        "(po polsku, chyba że oryginalny tekst jest w innym języku — wtedy podsumuj w tym samym języku). "
        "Wypisz też ewentualne konkretne ustalenia/zadania, jeśli takie się pojawiły.\n\n"
        f"TRANSKRYPCJA:\n{text}"
    )

    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            err("Brak zmiennej środowiskowej OPENAI_API_KEY.")
            sys.exit(1)
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
            },
            timeout=180,
        )
        if resp.status_code != 200:
            err(f"Błąd API (openai): {resp.status_code} {resp.text[:500]}")
            sys.exit(1)
        return resp.json()["choices"][0]["message"]["content"].strip()

    elif provider == "groq":
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            err("Brak zmiennej środowiskowej GROQ_API_KEY.")
            sys.exit(1)
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
            },
            timeout=180,
        )
        if resp.status_code != 200:
            err(f"Błąd API (groq): {resp.status_code} {resp.text[:500]}")
            sys.exit(1)
        return resp.json()["choices"][0]["message"]["content"].strip()

    elif provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            err("Brak zmiennej środowiskowej ANTHROPIC_API_KEY.")
            sys.exit(1)
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-3-5-haiku-latest",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=180,
        )
        if resp.status_code != 200:
            err(f"Błąd API (anthropic): {resp.status_code} {resp.text[:500]}")
            sys.exit(1)
        return resp.json()["content"][0]["text"].strip()

    else:
        err(f"Nieznany dostawca podsumowania: {provider}")
        sys.exit(1)


# --------------------------------------------------------------------------
# Główna logika przetwarzania jednego pliku
# --------------------------------------------------------------------------

def process_file(audio_path, args, out_dir):
    log(f"Przetwarzam: {audio_path.name}")
    stem = audio_path.stem
    transcript_path = out_dir / f"{stem}.transkrypcja.txt"
    summary_path = out_dir / f"{stem}.podsumowanie.txt"

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        if args.mode == "local":
            wav_path = tmp / "input16k.wav"
            run_with_spinner("Konwertuję do WAV 16kHz", to_wav16k, audio_path, wav_path)
            duration = ffprobe_duration(wav_path)
            if not duration:
                log("Nie udało się odczytać długości nagrania — pasek % będzie niedostępny, zostaje spinner.")
            text = transcribe_local(wav_path, model_size=args.model, language=args.language,
                                     duration=duration, device=args.device)

        else:  # api
            duration = ffprobe_duration(audio_path)
            size = audio_path.stat().st_size

            if size <= OPENAI_SIZE_LIMIT_BYTES:
                # Plik wystarczająco mały — wysyłamy bezpośrednio (skonwertowany do mp3 dla pewności formatu)
                mp3_path = tmp / "input.mp3"
                run_with_spinner("Kompresuję audio do MP3", to_compressed_mp3, audio_path, mp3_path)
                if mp3_path.stat().st_size <= OPENAI_SIZE_LIMIT_BYTES:
                    text = transcribe_api(mp3_path, provider=args.provider, language=args.language)
                else:
                    text = _transcribe_api_chunked(audio_path, tmp, args)
            else:
                text = _transcribe_api_chunked(audio_path, tmp, args)

    transcript_path.write_text(text, encoding="utf-8")
    log(f"Zapisano transkrypcję: {transcript_path}")

    if args.summarize:
        if args.summary_mode == "local":
            summary = run_with_spinner("Tworzę podsumowanie (lokalnie)", summarize_local,
                                        text, args.summary_sentences)
        else:
            summary = summarize_api(text, provider=args.summary_provider)
        summary_path.write_text(summary, encoding="utf-8")
        log(f"Zapisano podsumowanie: {summary_path}")


def _transcribe_api_chunked(audio_path, tmp, args):
    log("Plik jest duży — dzielę na kawałki po ~10 minut przed wysłaniem do API.")
    wav_path = tmp / "full.wav"
    run_with_spinner("Konwertuję do WAV 16kHz", to_wav16k, audio_path, wav_path)
    chunks_dir = tmp / "chunks"
    chunks_dir.mkdir()
    chunks = run_with_spinner("Dzielę plik na kawałki", split_into_chunks,
                               wav_path, 600, chunks_dir)
    texts = []
    for i, chunk in enumerate(chunks, 1):
        mp3_chunk = chunks_dir / f"{chunk.stem}.mp3"
        pct_before = (i - 1) / len(chunks) * 100
        run_with_spinner(f"Kompresuję kawałek {i}/{len(chunks)} ({pct_before:0.0f}% całości)",
                          to_compressed_mp3, chunk, mp3_chunk)
        pct_after = i / len(chunks) * 100
        text = transcribe_api(
            mp3_chunk, provider=args.provider, language=args.language,
            label=f"Wysyłam kawałek {i}/{len(chunks)} do API ({args.provider}) — cel {pct_after:0.0f}% całości")
        texts.append(text)
    return " ".join(texts)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_arg_parser():
    p = argparse.ArgumentParser(
        description="Transkrybuje i (opcjonalnie) podsumowuje pliki audio z linii komend.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("input", nargs="?", default=None,
                    help="Plik audio/wideo albo folder z nagraniami. Jeśli pominięty, skrypt sam szuka "
                         "folderów 'audio' i 'transcribed' jeden poziom wyżej niż skrypt "
                         "(i tworzy je, jeśli ich brak).")
    p.add_argument("--mode", choices=["local", "api"], default="local",
                    help="local = whisper offline na Twoim komputerze (domyślne); api = chmura (OpenAI/Groq)")
    p.add_argument("--model", default="small",
                    help="Rozmiar modelu whisper w trybie local: tiny/base/small/medium/large-v3 (domyślnie: small)")
    p.add_argument("--device", choices=["cpu", "cuda", "vulkan", "auto"], default="cpu",
                    help="Na czym liczyć transkrypcję lokalną: cpu (domyślnie, działa wszędzie), "
                         "cuda (szybciej, ale wymaga poprawnie zainstalowanego CUDA Toolkit + cuBLAS "
                         "na karcie NVIDIA), vulkan (dowolna karta graficzna przez whisper.cpp) "
                         "albo auto (CUDA, potem Vulkan, potem CPU). Przy błędzie karty skrypt sam wraca do CPU.")
    p.add_argument("--provider", choices=["openai", "groq"], default="openai",
                    help="Dostawca API do transkrypcji w trybie api (domyślnie: openai)")
    p.add_argument("--language", default=None,
                    help="Kod języka nagrania, np. 'pl' lub 'en' (domyślnie: autodetekcja)")
    p.add_argument("--summarize", action="store_true",
                    help="Dodatkowo utwórz podsumowanie transkrypcji")
    p.add_argument("--summary-mode", choices=["local", "api"], default="local",
                    help="local = proste podsumowanie offline (domyślne); api = podsumowanie przez LLM")
    p.add_argument("--summary-provider", choices=["openai", "groq", "anthropic"], default="openai",
                    help="Dostawca LLM do podsumowania w trybie api (domyślnie: openai)")
    p.add_argument("--summary-sentences", type=int, default=5,
                    help="Liczba zdań w podsumowaniu lokalnym (domyślnie: 5)")
    p.add_argument("--output-dir", default=None,
                    help="Folder na wyniki (domyślnie: obok pliku wejściowego, "
                         "albo folder 'transcribed' w trybie auto-wykrywania)")
    p.add_argument("--if-exists", choices=["ask", "overwrite", "skip"], default="ask",
                    help="Co robić, gdy plik wynikowy już istnieje: ask = pytaj za każdym razem "
                         "(domyślnie, klawisze t/w/n/p), overwrite = zawsze nadpisuj bez pytania, "
                         "skip = zawsze pomijaj bez pytania")
    return p


def _resolve_base_dir():
    """Folder NADRZĘDNY względem folderu ze skryptem — czyli jeśli skrypt leży
    w np. ...\\a\\b\\transcribe.py, to bazą jest ...\\a\\. Tam właśnie szukamy
    (i ewentualnie tworzymy) foldery 'audio' i 'transcribed', jeden poziom nad
    samym skryptem."""
    return Path(__file__).resolve().parent.parent


def _auto_detect_input(args):
    """Gdy nie podano żadnej ścieżki, szuka folderów 'audio' i 'transcribed' jeden
    poziom wyżej niż folder ze skryptem. Tworzy je, jeśli brakuje, i mówi
    użytkownikowi co zrobić dalej."""
    base_dir = _resolve_base_dir()
    audio_dir = base_dir / "audio"
    transcribed_dir = base_dir / "transcribed"

    created_any = False
    if not audio_dir.exists():
        audio_dir.mkdir(parents=True, exist_ok=True)
        created_any = True
    if not transcribed_dir.exists():
        transcribed_dir.mkdir(parents=True, exist_ok=True)
        created_any = True

    existing_audio = [f for f in audio_dir.rglob("*") if f.suffix.lower() in AUDIO_EXTS]

    if created_any or not existing_audio:
        log(f"Folder na nagrania:  {audio_dir}")
        log(f"Folder na wyniki:    {transcribed_dir}")
        if created_any:
            log("Nie znalazłem tych folderów jeden poziom nad skryptem, więc je utworzyłem.")
        log("Nie ma tam jeszcze żadnych plików audio do przetworzenia.")
        log(f"Przenieś swoje nagrania (mp3, wav, m4a, mp4...) do folderu 'audio' powyżej "
            f"i uruchom skrypt ponownie.")
        sys.exit(0)

    args.input = str(audio_dir)
    if args.output_dir is None:
        args.output_dir = str(transcribed_dir)


def _existing_outputs(audio_file, out_dir, summarize):
    """Zwraca listę plików wynikowych, które już istnieją dla danego nagrania."""
    stem = audio_file.stem
    candidates = [out_dir / f"{stem}.transkrypcja.txt"]
    if summarize:
        candidates.append(out_dir / f"{stem}.podsumowanie.txt")
    return [p for p in candidates if p.exists()]


def _ask_overwrite(audio_file, existing):
    names = ", ".join(p.name for p in existing)
    print(f"[transkrybuj] '{audio_file.name}' ma już gotowy wynik: {names}")
    while True:
        answer = input(
            "  Nadpisać? [t]ak / [w]tak dla wszystkich / [n]ie / [p]nie dla wszystkich: "
        ).strip().lower()
        if answer in ("t", "w", "n", "p"):
            return answer
        print("  Nie zrozumiałem — wpisz t, w, n albo p.")


def main():
    args = build_arg_parser().parse_args()
    check_ffmpeg()

    if args.input is None:
        _auto_detect_input(args)

    files = collect_audio_files(args.input)
    log(f"Znaleziono {len(files)} plik(ów) do przetworzenia.")

    # Sprawdzamy z góry, ile plików ma już gotowe wyniki w folderze docelowym.
    plan = []
    for f in files:
        out_dir = Path(args.output_dir) if args.output_dir else f.parent
        existing = _existing_outputs(f, out_dir, args.summarize)
        plan.append((f, out_dir, existing))
    already_done = [f for f, _, existing in plan if existing]

    if already_done:
        log(f"{len(already_done)} z {len(files)} plik(ów) ma już gotową transkrypcję "
            f"w folderze docelowym.")

    # policy: None = pytaj za każdym razem, "overwrite" = nadpisuj bez pytania,
    # "skip" = pomijaj bez pytania. --if-exists overwrite/skip ustawia to raz na starcie.
    policy = None
    if args.if_exists == "overwrite":
        policy = "overwrite"
    elif args.if_exists == "skip":
        policy = "skip"

    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    failed = 0

    for f, out_dir, existing in plan:
        out_dir.mkdir(parents=True, exist_ok=True)

        if existing and policy != "overwrite":
            if policy == "skip":
                log(f"Pomijam (już istnieje): {f.name}")
                continue
            if not interactive:
                log(f"Pomijam (już istnieje, konsola nieinteraktywna — użyj "
                    f"--if-exists overwrite albo --if-exists skip): {f.name}")
                continue
            answer = _ask_overwrite(f, existing)
            if answer == "w":
                policy = "overwrite"
            elif answer == "n":
                log(f"Pomijam: {f.name}")
                continue
            elif answer == "p":
                policy = "skip"
                log(f"Pomijam: {f.name}")
                continue
            # answer == "t" -> nadpisujemy tylko ten jeden plik, lecimy dalej

        try:
            process_file(f, args, out_dir)
        except subprocess.CalledProcessError as e:
            failed += 1
            err(f"Błąd ffmpeg przy przetwarzaniu {f.name}: {e}")
        except Exception as e:
            failed += 1
            err(f"Nieoczekiwany błąd przy przetwarzaniu {f.name}: {e}")

    log("Gotowe." if not failed else f"Koniec, nieudane pliki: {failed}.")
    sys.exit(1 if failed else 0)  # strona WWW rozpoznaje po tym kodzie, że zadanie się nie udało


if __name__ == "__main__":
    main()
