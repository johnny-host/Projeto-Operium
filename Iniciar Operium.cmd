@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo      #O ambiente .venv ainda precisa ser Instalado para rodar na maquina de vocês.
    pause    #Vejam a instalação do Manual README.md
    exit /b 1
)

".venv\Scripts\python.exe" -B app.py --recarregar
if errorlevel 1 (
    pause
    exit /b 1
)
