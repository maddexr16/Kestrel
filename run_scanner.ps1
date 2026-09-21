# Launcher for scanner_v4 (1).py — keeps it running under the TicketScanner
# scheduled task and restarts it if it ever exits/crashes.
# NOTE: contains the live Telegram bot token. Not committed to git (see .gitignore).

$env:BOT_TOKEN = "REDACTED_BOT_TOKEN"
$env:CHAT_ID   = "-REDACTED_CHAT_ID"

# Use whichever project folder exists on this computer.
$paths = @("C:\Users\rroa7\ticket", "D:\sekouc\ticket")
$folder = $paths | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $folder) { $folder = $PSScriptRoot }
Set-Location $folder

# Use the known Python 3.14 install if present, otherwise whatever "python" is on PATH.
$python = if (Test-Path "C:\Python314\python.exe") { "C:\Python314\python.exe" } else { "python" }

while ($true) {
    "$(Get-Date -Format o) - starting scanner" | Add-Content scanner.log
    & $python -u "scanner_v4 (1).py" *>> scanner.log
    "$(Get-Date -Format o) - scanner exited, restarting in 10s" | Add-Content scanner.log
    Start-Sleep -Seconds 10
}
