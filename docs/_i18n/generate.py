"""Buduje stronę w 12 językach: en.html (angielski, strona główna) i pl.html to wzory pisane ręcznie,
pozostałe języki = en.html z podmienionymi zdaniami z plików <kod>.txt (numer|tłumaczenie, numery jak w EN poniżej).
Uruchom po każdej zmianie en.html / pl.html / tłumaczeń:  python docs/_i18n/generate.py"""
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
DOCS = HERE.parent
SITE = "https://staszekek.github.io/MULTImediaTOOL/"
LANGS = {"en": "English", "pl": "Polski", "de": "Deutsch", "es": "Español", "fr": "Français", "it": "Italiano",
         "pt": "Português", "uk": "Українська", "cs": "Čeština", "nl": "Nederlands", "tr": "Türkçe", "ja": "日本語"}
EN = [  # zdania z en.html, które tłumaczymy (z otaczającym kodem tam, gdzie słowo jest za krótkie, żeby było jednoznaczne)
    "MULTImediaTOOL – download videos and music, convert to MP3, transcribe speech to text",
    "Free, open source app for Windows and Mac: downloads videos and music from hundreds of sites, converts to MP3 with album art and lyrics, transcribes recordings (speech to text).",
    "Download videos and music, convert to MP3, transcribe recordings to text. Free and open source.",
    ">Features</a>", ">Extension</a>", ">Download</a>", ">Coffee</a>",
    "New: a “Download MP4” button in your browser »",
    "Videos and music from the&nbsp;web – <em>in one click</em>",
    "A free app for Windows and Mac. It downloads videos from hundreds of sites, makes MP3s with album art and lyrics, turns playlists into MP3 files and <strong>transcribes recordings</strong> – turns speech into text.",
    "Download for Windows",
    "<span>Free</span>", "<span>Open source</span>", "<span>No ads, no accounts</span>", "<span>Runs on your computer</span>", "<span>12 languages</span>",
    "MULTImediaTOOL window: a link field, a choice of Video, Audio or Text and a Start button",
    "Everything you need in&nbsp;one window",
    "Paste a link or type a song title, choose what you want and click Start. The app does the rest.",
    "Videos as MP4",
    "Hundreds of video sites. 720p, 1080p or best quality, with subtitles. Downloads in 8 parts at once – faster.",
    "Music as MP3",
    "Best quality and even loudness. Album art, artist, album and lyrics written into the file.",
    "Music playlists",
    "Playlists and albums from music services turned into MP3 files – 3 songs at a time.",
    "Search by title",
    "No link? Type song titles, one per line – the app shows the covers it found before downloading.",
    "Compilations into tracks",
    "Full albums and mixes split into separate, numbered songs. Or download just a part.",
    "Transcription – speech to text",
    "Lectures, interviews, voice notes – written down by Whisper AI. Several times faster on an NVIDIA, AMD or Intel Arc graphics card.",
    "Library with a player",
    "Everything you downloaded in one place, with album covers: play, search, sort, open the folder.",
    "On your phone too",
    "Turn on phone access in Settings, scan the QR code and use the whole app on your phone over home Wi-Fi.",
    "Runs in the background",
    "Close the window during a download – the app hides in the system tray and lets you know when it’s done. Light and dark mode.",
    "> Browser extension</span>",
    "Hover over a video. Click “Download MP4”. Done.",
    "The extension for Chrome, Edge, Brave and Opera adds a download button to every video – no copying links. The video goes straight to MULTImediaTOOL.",
    "In the app, click <b>Show me how</b> on the extension card (or Settings → Browser extension) and <b>Open the extension folder</b>.",
    "In your browser, open <code>chrome://extensions</code> (or <code>edge://</code>, <code>brave://</code>, <code>opera://</code>) and turn on <b>Developer mode</b>.",
    "Click <b>Load unpacked</b> and choose the <b>extension</b> folder. That’s it!",
    "</svg>Download MP4",
    "The button appears when you hover over a video on a website.",
    "Download MULTImediaTOOL",
    "The installer updates an older version by itself – your files and settings stay. The app tells you when a new version is out.",
    "<th>System</th><th>File</th><th>Size</th>",
    "64-bit, everything included – nothing else to install",
    ".exe installer",
    "Apple Silicon and Intel. A small package – the installer fetches Python and ffmpeg on the Mac",
    ".zip package",
    '<span class="os">Extension</span>',
    "Chrome, Edge, Brave, Opera – also included in the installer",
    "Latest version:", "see GitHub", "all versions and changelog",
    "Open and free – forever",
    "The code is public under the GPL v3 license. Nothing is sent to any server – your files stay on your computer.",
    "no paid versions", "supported sites", "ads and accounts", "open code",
    "Try MULTImediaTOOL",
    "Installing takes a minute. And if the app helps you – buy me a coffee, it keeps the updates coming.",
    "Buy me a coffee", "Source code", "Report a problem", "GPL v3 license", ">Buy me a coffee</a>",
    "© 2026 MULTImediaTOOL · only download content you have the rights to",
    # FAQ (71-81)
    "Questions and answers",
    "Is it legal?",
    "The app works like a web browser: it only downloads what you point it at, and it does not break DRM protection – DRM-protected content will not be downloaded. You are responsible for what you download: only download content you have the rights to (your own recordings, free licences or with the author’s permission) and follow the rules of the sites you use. The app is provided “as is”, without any warranty (GPL v3 licence).",
    "Is it safe? Does it have viruses?",
    "The whole code is public on GitHub, so anyone can check what the app does. No ads, no accounts, no tracking: your files and data are not sent anywhere. Download it only from the Releases page on GitHub.",
    "Why does Windows say “Windows protected your PC”?",
    "Windows shows this for apps from small authors without a paid code-signing certificate. It warns about an unknown publisher, not about a virus. Click <b>More info</b> → <b>Run anyway</b>. Want it gone? Support the project on <a href=\"https://buymeacoffee.com/sts_it\">Buy Me a Coffee</a> – the money goes towards a code-signing certificate.",
    "Does it cost anything?",
    "No. Everything is free, with no paid version and no limits. If you want to support development, you can buy me a coffee.",
    "Does it work on Mac?",
    "Yes – Apple Silicon and Intel. Download the Mac package; the installer inside fetches everything it needs.",
    # Linux (82-84)
    'Ubuntu, Debian, Mint, Fedora, Arch, openSUSE. A small package – the installer fetches Python and ffmpeg itself',
    'Does it work on Linux?',
    'Yes – Ubuntu, Debian, Mint, Fedora, Arch and openSUSE. Download the Linux package, unpack it and run <code>bash install.sh</code> in a terminal.',
    # Android (85-88)
    "Android 11 or newer. Videos and MP3s, no transcription. Check this page for new versions",
    "<td>.apk file</td>",
    "Does it work on Android?",
    "Yes – on phones with Android 11 or newer and a 64-bit ARM processor, so almost every current one. Download the .apk file, open it and allow installing from this source when the phone asks. The app downloads videos and MP3s, but it does not transcribe speech to text and does not tell you about new versions – check this page for them.",
]
# strona główna (angielska) przenosi na język przeglądarki - tylko póki ktoś sam nie wybrał języka z menu
REDIRECT = """<script>
try { if (!localStorage.getItem('siteLang')) { const l = (navigator.languages || [navigator.language || '']).map(x => x.slice(0, 2).toLowerCase())
  .find(x => %s.includes(x)); if (l && l !== 'en') location.replace(l + '/'); } } catch {}
</script>
""" % [c for c in LANGS]


def page(template, code):
    root = code == "en"
    href = lambda c: ("" if root else "../") + ("" if c == "en" else c + "/") or "./"
    alt = "\n".join(f'<link rel="alternate" hreflang="{c}" href="{SITE}{"" if c == "en" else c + "/"}">' for c in LANGS)
    alt += f'\n<link rel="alternate" hreflang="x-default" href="{SITE}">\n<link rel="canonical" href="{SITE}{"" if root else code + "/"}">'
    nav = (f'<details class="lang keep"><summary><svg class=\"ic-line\"><use href=\"#i-globe\"/></svg>{code.upper()}</summary><div>'
           + "".join(f'<a class="keep" href="{href(c)}" hreflang="{c}" lang="{c}"{" aria-current=\"page\"" if c == code else ""}>{n}</a>'
                     for c, n in LANGS.items()) + '</div></details>')
    return (template.replace("{{LANG}}", code).replace("{{P}}", "" if root else "../").replace("{{ALT}}", alt)
            .replace("{{NAV}}", nav).replace("{{REDIRECT}}", REDIRECT if root else ""))


def translated(code):
    rows = {}
    for line in (HERE / f"{code}.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            i, text = line.split("|", 1)
            rows[int(i)] = text
    if sorted(rows) != list(range(len(EN))):
        sys.exit(f"{code}.txt: brakuje albo za dużo numerów: {sorted(set(range(len(EN))) ^ set(rows))}")
    s = (HERE / "en.html").read_text(encoding="utf-8")
    for i in sorted(range(len(EN)), key=lambda i: -len(EN[i])):  # najdłuższe pierwsze - krótkie siedzą w długich
        if EN[i] not in s:
            sys.exit(f"{code}: w en.html nie ma zdania nr {i}: {EN[i]!r}")
        s = s.replace(EN[i], rows[i])
    return s


for code in LANGS:
    src = (HERE / f"{code}.html").read_text(encoding="utf-8") if code in ("en", "pl") else translated(code)
    out = DOCS / ("index.html" if code == "en" else f"{code}/index.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(page(src, code), encoding="utf-8")
# stary adres /en/ (sprzed wersji 1.7.0) - przekierowanie na stronę główną i zapamiętanie wyboru angielskiego
(DOCS / "en").mkdir(exist_ok=True)
(DOCS / "en" / "index.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>MULTImediaTOOL</title>
<link rel="canonical" href="{SITE}"><meta http-equiv="refresh" content="0; url=../">
<script>try {{ localStorage.setItem('siteLang', 'en'); }} catch {{}} location.replace('../');</script>
</head><body><a href="../">MULTImediaTOOL</a></body></html>
""", encoding="utf-8")
print("Strony:", ", ".join(LANGS))
