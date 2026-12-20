@echo off
rem Double-click to open SanRaksha in your browser. The first run installs everything it needs.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Setting up for the first time. This needs internet and takes a few minutes...
    py -3 -m venv .venv || goto :failed
)
.venv\Scripts\python.exe -c "import streamlit, faster_whisper, sanraksha" 2>nul
if errorlevel 1 (
    .venv\Scripts\python.exe -m pip install -e ".[ui,asr]" || goto :failed
)
echo Opening SanRaksha. Keep this window open while you use it; close it to stop.
.venv\Scripts\python.exe -m streamlit run ui\app.py --server.address=localhost
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Something went wrong. The message above says what.
pause
exit /b 1
