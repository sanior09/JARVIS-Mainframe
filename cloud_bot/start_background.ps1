# Start J.A.R.V.I.S. Cloud All-in-One Bot silently in background on Windows (~40 MB RAM)
$ErrorActionPreference = "Stop"
$BotScript = "C:\JARVIS\cloud_bot\jarvis_cloud_bot.py"
$PythonW = "C:\JARVIS\venv\Scripts\pythonw.exe"
$PidFile = "C:\JARVIS\cloud_bot\data\bot.pid"

New-Item -ItemType Directory -Force -Path "C:\JARVIS\cloud_bot\data" | Out-Null

# Prevent duplicate instances
$existing = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like "*jarvis_cloud_bot.py*" }
if ($existing) {
    $p = $existing | Select-Object -First 1
    $memMb = [math]::Round(($p.WorkingSetSize / 1MB), 1)
    Write-Output "ALREADY_RUNNING PID=$($p.ProcessId) RAM_MB=$memMb"
    exit 0
}

$proc = Start-Process -FilePath $PythonW -ArgumentList "`"$BotScript`"" -WorkingDirectory "C:\JARVIS\cloud_bot" -WindowStyle Hidden -PassThru
$proc.Id | Out-File -FilePath $PidFile -Encoding ascii -Force

Start-Sleep -Seconds 4
$live = Get-Process -Id $proc.Id -ErrorAction SilentlyContinue
if ($live) {
    $memMb = [math]::Round(($live.WorkingSet64 / 1MB), 1)
    Write-Output "STARTED PID=$($live.Id) RAM_MB=$memMb"
} else {
    Write-Error "Bot exited unexpectedly. Check C:\JARVIS\cloud_bot\data\jarvis_cloud_bot.log"
    exit 1
}
