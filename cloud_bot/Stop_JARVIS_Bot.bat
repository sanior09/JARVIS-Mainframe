@echo off
chcp 65001 >nul
title J.A.R.V.I.S. Discord Bot - Stop
echo ========================================
echo   Stopping J.A.R.V.I.S. Discord Bot...
echo ========================================
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\JARVIS\cloud_bot\stop_background.ps1"
echo.
ping -n 4 127.0.0.1 >nul
