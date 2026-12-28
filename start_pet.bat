@echo off
cd /d "%~dp0"
set "PYW=C:\Users\ching\AppData\Local\Programs\Python\Python312\pythonw.exe"
if not exist "%PYW%" set "PYW=pythonw"

if "%~1"=="" (
    start "" "%PYW%" main.py --pet kuro-neko-spirit
) else (
    start "" "%PYW%" main.py %*
)
