@echo off
cd /d "%~dp0"
python -c "import PIL" 2>nul
if errorlevel 1 (
    echo Installing required Pillow package...
    python -m pip install -r requirements.txt
)
python main.py --shortcut
if errorlevel 1 (
    pause
    exit /b 1
)
echo.
echo Desktop shortcut created! Look for "Desktop Pet" on your Windows Desktop.
timeout /t 3 >nul
