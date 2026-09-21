# Research notes: "winners" channel export

Context for anyone picking this up. Written 2026-09-21 from a first read of the data; no model has been trained yet.

## What is in `research/winners/`
- `result.json` (75 MB): Telegram Desktop JSON export of the public channel **DERAVERT GAMBLES**.
- The channel's photos were removed to save space. `result.json` still has a `photo` path on some messages, but the images are not in the repo (they are not needed for the analysis).

## What the export contains
- 10,636 messages, 2025-07-31 to 2026-09-21.
- 3,107 unique Solana token addresses.
- Address posts come in three shapes:
  - **Layout A** ("Token Stats"), 361 cards, Aug to early Sep 2025.
  - **Layout B** ("Stats"), 2,408 cards, Sep 2025 onward.
  - **Bare addresses**, 842 posts, sometimes with a one-line comment.
- Cards include: mint, venue (Pump / PumpSwap / Raydium), token age, price, market cap, volume, liquidity,
  1h buys/sells, ATH at post time, top-10 holder %, fresh-wallet %, dev-sold flag, dex-paid flag,
  and the caller's entry market cap.
- 186 "Leaderboard" posts with aggregate hit rate / median multiple.

## Limits to keep in mind
1. **Survivorship bias.** The channel only posts tokens that have already run. In a check of the 361 layout-A cards,
   99% were already at least 1.5x from the caller's entry (median about 2.1x, 58% at 2x or more) by the time of posting.
   So this data has **no losers**, and winners-vs-losers cannot be learned from it alone.
2. **No result after the post.** Each card is a snapshot taken when it was posted. Comments like "6x in private" are
   unverifiable, and the channel promotes a paid group, so treat them as marketing, not ground truth.
3. **Only layout A has been parsed so far** (in a throwaway script). Layout B needs its own parser.

## Suggested next steps
1. Parse both layouts into one table (mint, timestamp, and the stats above).
2. Test whether a price-history source (for example GeckoTerminal OHLCV) still has data for these older tokens.
3. Label outcomes from real post-call price history (for example "hit 2x within N hours", "max multiple", "rugged").
4. Have the scanner log every candidate it sees, with its stats, so there are negative examples to compare against.
5. Compare winners and losers, test on a time-based split, and backtest against the current scanner filters before
   changing any thresholds.

## Bot (scanner) quick notes
- Script: `scanner_v4 (1).py`. Launcher: `run_scanner.ps1` (uses whichever project folder exists on the machine).
- It reads `BOT_TOKEN`, `CHAT_ID` and optional `X_BEARER_TOKEN` from environment variables.
- Python reads the script once at start, so after pulling changes the bot must be **stopped and restarted** to use them.
- Only run one copy at a time, or Telegram alerts will be duplicated.
