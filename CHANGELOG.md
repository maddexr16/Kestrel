# Changelog

Plain-English history of what changed and why, so anyone (or any Claude session)
picking this repo back up after a pull can see what happened since they last looked,
without reading raw git log. Newest entries at the top. See also
[research/README.md](research/README.md) for the state of the winners-data research.

## 2026-09-23

- **Rebuilt the narrative/tech check** (still off until an `ANTHROPIC_API_KEY` is set).
  Now uses the official `anthropic` library and Claude Opus 5, and gives Claude much
  more to judge: the website's actual text, every linked URL, the logo image, GitHub
  stats if a repo is linked, and a web search tool (up to 3 searches) to check whether
  the theme is trending right now, whether the product is real, and whether it's a
  copy. Its instructions are built around the owner's winners — SGO, HACKA, STOCKED
  (real working tech) vs. SHIELD (hype mechanic, thin substance, pumped then died).
  Returns a structured verdict (category, score, tech real/vapor, trending, red flags,
  one-line summary) shown on the card; rejects below 50/100. If the check can't run
  (no key, API error) the coin is still sent, marked "not checked". Est. cost
  ~$0.10–0.25 per coin that reaches this step.
- **Fixed repeat alerts after a restart.** Sent/rejected coins are now saved to
  `scanner_state.json` (gitignored, kept 24h) and reloaded on startup, so a restart
  no longer re-sends recent coins or re-pays to re-check rejected ones.
- **Diagnosed a late call: STOCKED** (`CaCu3hzy…`) launched 17:14 at ~$39K and peaked
  at ~$355K by 17:30; the bot alerted around 17:25–17:30. Causes: the bot only
  discovers coins once they have a paid DexScreener profile, checks coins one at a
  time in a slow loop, and the fancy-name crash was hitting right before. Next step:
  add GeckoTerminal's new-pools feed (lists coins within ~1 min of launch) and check
  coins in parallel.

- **Fixed coins being skipped because of fancy characters in a name.** Printing a
  coin name like "C𝕏" to the log crashed that round, so every coin after it in the
  batch went unchecked. The log now writes a "?" for characters it can't store.

- **Added a launch-bundle filter.** The bot now looks at who bought in a coin's
  first 2 blocks (free public Solana RPC, or `SOLANA_RPC_URL` if set) and how much
  of that those wallets still hold. Being bundled isn't a reject by itself —
  bundled coins still run — it rejects only when launch wallets **still hold ≥10%**
  (dump waiting to happen) or **bought ≥30%** at launch. 10–30% that's since spread
  out passes with a ⚠️ on the card. If the check can't finish in 60s the coin is
  still sent, marked "not checked". Calibrated on the user's winners (HACKA 3%,
  SHIELD 0%, SGO 0% launch bundles) vs. BOB (21% bought / 12.5% held → -90% within
  the hour). Card also shows RugCheck's insider count now — informational only,
  since HACKA had 13 insiders and still ran to 365K.
- **Fixed top-10 holder check counting the liquidity pool** as a holder (a log line
  showed "top 10 own 103%"). Pools/bonding curves/lockers are now excluded.
- **Found: the narrative check has never run.** All 45 alerts in `scanner.log` say
  "Narrative check skipped" — no `ANTHROPIC_API_KEY` (or `X_BEARER_TOKEN`) is set in
  `run_scanner.ps1`. Not fixed yet; needs the user's key.
- **User-labeled winners** (called → peak): HACKA `L2pnNX8e…pump` 80K→365K (still
  has volume), SHIELD `3i43bRLK…` 143K→397K (since dumped to ~6K), SGO `BTzHfjKZ…`
  80K→200K (liked for real tech, good X account, working site).

- **Fixed the "was down for X" startup message using a stale timestamp.** Two causes:
  the running scanner had been up since Sep 21, before the heartbeat code existed,
  so it never wrote `heartbeat.json` (it restarted at 5:41 PM and now writes it
  every loop); and `heartbeat.json` was tracked in git, so every pull/branch switch
  restored an old copy, and both machines shared one timestamp. It's now untracked
  and gitignored — each machine keeps its own. (Pulling this deletes the file on the
  other machine once; the bot recreates it, so only that first start skips the
  "was down" note.)
- **Bundle check now uses a free Helius RPC endpoint** (key in `scanner_v4 (1).py`,
  override with `SOLANA_RPC_URL`). On the public RPC every live check had timed out
  (60s) so alerts went out as "not checked"; with Helius each finishes in ~5-13s.
  Spot-checked the "still held" numbers against live on-chain balances — they match
  (e.g. bot said 1.7%, chain said 1.75%).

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
