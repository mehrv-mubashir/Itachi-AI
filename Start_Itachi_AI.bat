@echo off
cd /d "%~dp0"

if exist "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
) else if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
)

start "" /min cmd /c "streamlit run app.py --server.headless false"
timeout /t 3 /nobreak >nul

exit