# Launcher for scanner_v4 (1).py — keeps it running under the TicketScanner
# scheduled task and restarts it if it ever exits/crashes.
# Secrets (BOT_TOKEN, CHAT_ID, ANTHROPIC_API_KEY, SOLANA_RPC_URL, ...) live in a
# local .env file next to this script -- never in the repo. See .env.example.
function Import-DotEnv($file) {
    if (-not (Test-Path $file)) { return }
    foreach ($line in Get-Content $file) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            $val = $Matches[2].Trim().Trim('"')
            if ($val) { Set-Item -Path "Env:$($Matches[1])" -Value $val }
        }
    }
}

# Sends straight to the Telegram API, independent of python -- so this still
# works even when python.exe is the thing that just died. Best-effort: if
# even this fails (e.g. no network), it just logs and moves on.
function Send-TelegramAlert($text) {
    try {
        $body = @{ chat_id = $env:CHAT_ID; text = $text } | ConvertTo-Json
        Invoke-RestMethod -Uri "https://api.telegram.org/bot$($env:BOT_TOKEN)/sendMessage" `
            -Method Post -ContentType "application/json" -Body $body -TimeoutSec 10 | Out-Null
    } catch {
        "$(Get-Date -Format o) - failed to send exit alert: $_" | Add-Content scanner.log
    }
}

# Use whichever project folder exists on this computer.
$paths = @("C:\Users\rroa7\ticket", "D:\sekouc\ticket")
$folder = $paths | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $folder) { $folder = $PSScriptRoot }
Set-Location $folder
Import-DotEnv (Join-Path $folder ".env")
if (-not $env:BOT_TOKEN) { "$(Get-Date -Format o) - WARNING: no BOT_TOKEN, is .env missing?" | Add-Content scanner.log }

# Use the known Python 3.14 install if present, otherwise whatever "python" is on PATH.
$python = if (Test-Path "C:\Python314\python.exe") { "C:\Python314\python.exe" } else { "python" }

while ($true) {
    "$(Get-Date -Format o) - starting scanner" | Add-Content scanner.log
    & $python -u "scanner_v4 (1).py" *>> scanner.log
    $exitCode = $LASTEXITCODE
    "$(Get-Date -Format o) - scanner exited (code $exitCode), restarting in 10s" | Add-Content scanner.log
    # The scanner's own code already tries to send its own "stopping" message
    # on a clean shutdown -- this fires regardless, so a crash or something
    # killing just python.exe (not this wrapper) still gets reported.
    Send-TelegramAlert "Kestrel process exited (code $exitCode) -- restarting in 10s. If this repeats, something's wrong."
    Start-Sleep -Seconds 10
}
