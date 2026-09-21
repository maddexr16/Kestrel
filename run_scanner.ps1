# Launcher for scanner_v4 (1).py — keeps it running under the TicketScanner
# scheduled task and restarts it if it ever exits/crashes.
# NOTE: contains the live Telegram bot token. Not committed to git (see .gitignore).

$env:BOT_TOKEN = "REDACTED_BOT_TOKEN"
$env:CHAT_ID   = "-REDACTED_CHAT_ID"

Set-Location "C:\Users\rroa7\ticket"

while ($true) {
    "$(Get-Date -Format o) - starting scanner" | Add-Content scanner.log
    & "C:\Python314\python.exe" -u "scanner_v4 (1).py" *>> scanner.log
    "$(Get-Date -Format o) - scanner exited, restarting in 10s" | Add-Content scanner.log
    Start-Sleep -Seconds 10
}
