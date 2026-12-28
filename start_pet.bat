@echo off
cd /d "%~dp0"
python -c "import PIL" 2>nul
if errorlevel 1 (
    echo Installing required Pillow package...
    python -m pip install -r requirements.txt
)

if "%~1"=="" (
    start "" pythonw main.py --pet kuro-neko-spirit
) else (
    start "" pythonw main.py %*
)
