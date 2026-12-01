@echo off
chcp 65001 >nul
title J.A.R.V.I.S. - Minecraft Companion Mode
color 0b

echo ======================================================================
echo           J.A.R.V.I.S. Minecraft Companion Launcher
echo ======================================================================
echo.
echo [วิธีใช้งาน]:
echo  1. เปิดเกม Minecraft เข้าสู่ World ของเจ้านายตามปกติ
echo  2. กดปุ่ม Esc -^> 'Open to LAN' (เปิดสู่แลน) -^> 'Start LAN World'
echo.
echo  * ระบบจะสแกนหาพอร์ต LAN อัตโนมัติ และส่ง J.A.R.V.I.S. เข้าเกมทันที!
echo  * สั่งงานในเกมได้ผ่านช่องแชท (กด T) หรือกดค้างปุ่ม [V] เพื่อพูดสั่งด้วยเสียง!
echo ======================================================================
echo.

cd /d "%~dp0"

REM Close any stale voice PTT bridge window before launching a new one
taskkill /FI "WINDOWTITLE eq J.A.R.V.I.S. - Minecraft Voice PTT Bridge*" /T /F >nul 2>&1

REM Launch Push-to-Talk voice bridge minimized in taskbar alongside the bot
echo [VOICE] กำลังเปิดระบบ Push-to-Talk (กดค้างปุ่ม V เพื่อพูด)...
set PYTHONUTF8=1
if exist "c:\JARVIS\venv\Scripts\python.exe" (
    start "J.A.R.V.I.S. - Minecraft Voice PTT Bridge" /min cmd /c "chcp 65001 >nul & c:\JARVIS\venv\Scripts\python.exe voice_ptt.py || pause"
) else (
    start "J.A.R.V.I.S. - Minecraft Voice PTT Bridge" /min cmd /c "chcp 65001 >nul & python voice_ptt.py || pause"
)

node launch.js %1

echo.
pause
taskkill /FI "WINDOWTITLE eq J.A.R.V.I.S. - Minecraft Voice PTT Bridge*" /T /F >nul 2>&1
