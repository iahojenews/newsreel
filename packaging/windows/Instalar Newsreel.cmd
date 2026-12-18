@echo off
rem Instala ou atualiza o Newsreel (sem administrador) e abre o app.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 pause
