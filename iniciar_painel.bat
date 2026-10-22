@echo off
cd /d "%~dp0"

start "Painel TCC - Servidor" "server_cv\venv\Scripts\python.exe" -m server_cv.painel_web.app

echo Aguardando o servidor iniciar (isso pode levar ate 1 minuto, carregando o modelo)...

:wait
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { Invoke-WebRequest -Uri http://127.0.0.1:5001 -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 goto wait

start "" http://127.0.0.1:5001
