# Kestrel 🦅

**A Solana memecoin scanner that spots new launches early, filters out the rugs, and posts the survivors to your Telegram.**

A kestrel hovers over a field, watching everything below, and drops the moment it
spots something. Kestrel does that with new Solana tokens: it watches every fresh
launch, runs each one through a stack of market, social and on-chain safety checks,
and only alerts you about the ones that pass, usually while they're still in the
$20K–$180K market-cap range.

> ⚠️ **Not financial advice.** Kestrel is a filter, not a crystal ball. Most
> memecoins go to zero, including ones that pass every check. Always verify for
> yourself, and never trade money you can't afford to lose.

---

## What it does

- **Watches launches in real time** through the pump.fun launch stream, the
  DexScreener profile feed and GeckoTerminal's new pools.
- **Filters on market stats:** liquidity, market cap, 1-hour volume and buys, age,
  holder count, and a wash-trading check (volume far above market cap).
- **Checks socials:** it needs a real X account or website, checks the site loads,
  and looks at the X account's posts and followers.
- **Runs on-chain safety checks:**
  - mint and freeze authority revoked
  - top-10 and single-wallet holdings (liquidity pools excluded)
  - RugCheck warnings, insiders and unlocked liquidity (it falls back to its own
    on-chain check when RugCheck is down)
  - **Launch bundles:** wallets that bought in the first 2 blocks, and how much they still hold
  - **Linked wallets:** top holders sharing a funder, funded through throwaway
    wallets, or handed tokens by another wallet (what Bubblemaps shows)
- **Optional AI narrative check** (Claude): scores the coin's story 0–100, flags
  vapor or red flags, notices what's trending right now, and tells you when a coin
  **looks like a past winner**.
- **Follows up on its calls:** it replies to its own alert when a coin hits 2x, 3x,
  4x… from the call price, for up to 72 hours.
- **Tells you if it goes down:** an hourly "still running" heartbeat, an alert on
  restart after downtime, and a crash alert from the launcher.

## What an alert looks like

Each alert comes as a Telegram post with the coin's logo. This example uses made-up
values:

```
Example Coin ($EXMPL)
└ Scanner | 14m old · new-launch feed ⚡

Stats
├ USD    $0.0000412 (+38%)
├ MC     $41,200
├ Vol    $96,800
├ LP     $18,300
├ 5M     $12,400  🅑84 🅢31
├ 1H     +38%  🅑412 🅢190
└ High   $4.3e-05 (-4% off, since bot started watching)

Narrative 72/100 · animal · 🔥 trending
├ One-line summary of what the coin is about
└ What the score is based on

Socials
├ X   @examplecoin ✅ 41 posts · 2,310 followers
└ Web examplecoin.xyz ✅

Security (free sources only)
├ Top 10        18%
├ Mint/Freeze   revoked ✅
├ RugCheck warn 1
├ Insiders      0
├ Launch bundle none at launch ✅
├ Linked wallets none in top 20 ✅
└ DEX Paid      ✅

DexScreener • Solscan • RugCheck • GMGN • Birdeye
```

…and later, as a reply to that alert:

```
🚀 $EXMPL did 3x since the call
$41.2K → $124K in 52m
```

## Quick start

You need **Python 3.10+** and a **Telegram bot** (free, takes two minutes).

1. **Get the code**
   ```bash
   git clone https://github.com/maddexr16/Kestrel.git
   cd Kestrel
   pip install -r requirements.txt
   ```
2. **Make a Telegram bot.** Message [@BotFather](https://t.me/BotFather), send
   `/newbot`, and copy the token it gives you. Add the bot to your group or channel
   (as an admin for a channel) and get the chat ID. One way: send a message in the
   chat, then open `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. **Add your keys.** Copy `.env.example` to `.env` and fill it in:

   | Setting | Needed? | What it's for |
   |---|---|---|
   | `BOT_TOKEN` | **yes** | your Telegram bot's token |
   | `CHAT_ID` | **yes** | where alerts are posted |
   | `SOLANA_RPC_URL` | recommended | a [Helius](https://www.helius.dev/) RPC URL (free tier works). The public RPC rate-limits so hard that the bundle and linked-wallet checks often time out. |
   | `ANTHROPIC_API_KEY` | optional | turns on the AI narrative check and "looks like a past winner" |
   | `X_BEARER_TOKEN` | optional | richer X account checks |

   `.env` is git-ignored. Never commit it.
4. **Run it**
   - Windows: `./run_scanner.ps1` (restarts the scanner if it ever crashes and
     sends you a Telegram alert when it does)
   - Mac/Linux: `python "scanner_v4 (1).py"` (the scanner reads `.env` itself)

   You'll get a "Kestrel started ✅" message in Telegram when it's live.

## Tuning

All the filters are plain constants near the top of `scanner_v4 (1).py`:

| Setting | Default | Meaning |
|---|---|---|
| `MIN_MCAP` / `MAX_MCAP` | $20K / $180K | the market-cap window to call coins in |
| `MIN_LIQUIDITY` | $10K | minimum liquidity |
| `MIN_HOUR_VOLUME` / `MIN_HOUR_BUYS` | $10K / 20 | minimum activity in the last hour |
| `MAX_AGE_MINUTES` | 60 | ignore coins older than this |
| `MIN_HOLDERS` | 75 | minimum holder count |
| `MAX_SINGLE_HOLDER_PCT` | 15% | reject if one real wallet holds this much |
| `ALERT_ON_BONDING_CURVE` | on | also call coins still on the pump.fun curve |
| `CHECK_EVERY` | 10s | seconds between scans |

[CHANGELOG.md](CHANGELOG.md) explains why each filter is set the way it is.

## How it decides

The cheap checks run first and the expensive ones last, so the bot stays fast and
the paid AI check only runs on coins that already passed everything else:

```
new launch → market stats → socials → security → launch bundle → linked wallets → narrative (AI) → alert
```

## Contributing

Issues and pull requests are welcome, whether it's a new filter, a false positive
you caught, or a rug that got through. Please don't include keys or wallet details
in issues or PRs.

## License

[MIT](LICENSE). Use it, fork it, change it.
