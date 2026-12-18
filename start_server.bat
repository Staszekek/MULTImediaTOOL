@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Pierwsze uruchomienie: doinstaluj biblioteki (Flask + whisper do transkrypcji)
python -c "import flask, faster_whisper" 2>nul || python -m pip install -r web\requirements.txt
rem Haslo do strony (odkomentuj na serwerze):
rem set MMT_PASSWORD=twoje_haslo
start "" http://localhost:8000
python web\app.py
pause
