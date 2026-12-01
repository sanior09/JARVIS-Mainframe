# Stop J.A.R.V.I.S. Cloud Bot background process cleanly
$procs = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like "*jarvis_cloud_bot.py*" }
if (-not $procs) {
    Write-Output "NOT_RUNNING"
    exit 0
}
foreach ($p in $procs) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    Write-Output "STOPPED PID=$($p.ProcessId)"
}
Remove-Item "C:\JARVIS\cloud_bot\data\bot.pid" -Force -ErrorAction SilentlyContinue
