@echo off
chcp 65001 >nul
title J.A.R.V.I.S. Discord Bot - Start
echo ========================================
echo   Starting J.A.R.V.I.S. Discord Bot...
echo ========================================
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\JARVIS\cloud_bot\start_background.ps1"
echo.
ping -n 4 127.0.0.1 >nul
