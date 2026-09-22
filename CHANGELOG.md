# Changelog

Plain-English history of what changed and why, so anyone (or any Claude session)
picking this repo back up after a pull can see what happened since they last looked,
without reading raw git log. Newest entries at the top. See also
[research/README.md](research/README.md) for the state of the winners-data research.

## 2026-09-22

- **Fixed a real bug: "Sent" in the log didn't mean Telegram actually got the message.**
  `send()` never checked Telegram's response, so a bad token or the bot losing access to
  the chat would still print `Sent: <mint>`. Restored real delivery verification
  (checks the API's response, logs the real error when delivery fails).
- **Added start/stop/heartbeat alerts.** The bot now: reports how long it was down on
  startup (survives crashes/reboots/sleep via a local `heartbeat.json`), pings
  "still running" every hour, and sends a best-effort "stopping" message on a clean
  shutdown. Point of this: a silent outage is now visible in the Telegram chat itself
  instead of only being caught if someone happens to check.

## 2026-09-21

- **Built the scanner.** `scanner_v4 (1).py` — filters Solana tokens by market cap,
  liquidity, volume, buys/sells, social checks (Twitter/website legitimacy, no
  copycat names), RugCheck security, and (optional, needs `ANTHROPIC_API_KEY`) a
  narrative/virality score. Alerts go to Telegram. `run_scanner.ps1` runs it as a
  restart-on-crash loop and works from either machine's project path.
- **Tuned filters for catching tokens earlier:** added 5-minute volume/buy filters,
  lowered `MAX_AGE_MINUTES` (180 → 60) and `MIN_HOUR_BUYS` (50 → 20), made
  website/Twitter optional instead of required.
- **Started the winners-data research effort.** Exported the "DERAVERT GAMBLES"
  Telegram channel (`research/winners/result.json`, 10,636 messages, 3,107 unique
  token addresses) as training/reference data. Its photos were pulled in too but
  later deleted (not needed, just took up space) — the JSON is what matters.
  See `research/README.md` for the data's shape and known limits (it's *only*
  already-pumped tokens, no losers, so it can't teach winners-vs-losers on its own).
- **Target example:** SATOSHINU — scanner caught it around $170K mcap, peaked near
  $900K (user's observation, not yet independently verified). Treated as a labeled
  data point for future tuning, not yet acted on.
- Housekeeping: secrets policy set to "this repo is private, commit them as-is"
  (see `CLAUDE.md`); local Claude Code settings and `scanner.log` are tracked in
  git on purpose so both machines share them.

## 2026-09-19 / 2026-09-20

- Repo created.

## Next up (not started yet)

- Parse the full winners export (two card layouts) into one table.
- Test whether real price history exists for these tokens (e.g. GeckoTerminal) so
  outcomes can be labeled properly, instead of relying on the channel's own claims.
- Have the scanner log every candidate it checks (not just the ones it sends), so
  there's negative examples to compare winners against.
- Only after the above: consider actually tuning the scanner's filters/scoring
  off this data. Nothing has been changed based on it yet.
