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

## Setup (Windows, about 10 minutes)

No coding needed. Do the steps in order. On a Mac or Linux? See [the notes below](#mac-and-linux).

### Step 1: Install Python

1. Download Python from [python.org/downloads](https://www.python.org/downloads/) (3.10 or newer).
2. Open the installer and **tick "Add python.exe to PATH"** if you see that box.
3. Click **Install Now**.

### Step 2: Download Kestrel

1. At the top of this page, click the green **Code** button, then **Download ZIP**.
2. Right-click the ZIP and choose **Extract All**.
3. Open the extracted folder until you see `README.md` and `requirements.txt`.

### Step 3: Open a terminal in that folder

1. Click the address bar at the top of the folder window.
2. Type `powershell` and press **Enter**. A blue or black window opens.
3. Paste this and press **Enter**:

   ```powershell
   python -m pip install -r requirements.txt
   ```

Keep this window open. You'll use it again.

### Step 4: Make your Telegram bot

1. In Telegram, open [@BotFather](https://t.me/BotFather) and send `/newbot`.
2. Pick a name and a username.
3. BotFather sends you a **token**, which looks like `123456789:ABCdef...`. Copy it.

Treat the token like a password. Anyone who has it can control your bot.

### Step 5: Get your chat ID

This tells the bot where to send alerts.

1. Open your new bot in Telegram and press **Start**.
2. Put your token into this link, then open it in your browser:

   ```
   https://api.telegram.org/botYOUR_TOKEN/getUpdates
   ```

   Keep the word `bot` right before the token, with no space.
3. Find `"chat":{"id":123456789`. That number is your **chat ID**.

If the page only shows `"result":[]`, send your bot another message and refresh.

### Step 6: Add your token and chat ID

1. In the terminal, run these one at a time:

   ```powershell
   copy .env.example .env
   notepad .env
   ```
2. Notepad opens. Fill in the first two lines:

   ```
   BOT_TOKEN=paste your token here
   CHAT_ID=paste your chat ID here
   ```
3. **Delete the whole line that starts with `SOLANA_RPC_URL`**, unless you have a Helius key (see [Optional extras](#optional-extras)).
4. Save and close Notepad.

### Step 7: Start it

```powershell
python "scanner_v4 (1).py"
```

Telegram should say **"Kestrel started ✅"**. That's it, you're done!

- **To stop it:** press `Ctrl+C` in the terminal.
- **To start it again:** open the terminal (Step 3) and run the Step 7 command.
- **Keep the window open and the PC awake.** Kestrel only scans while it's running.
- No alerts right away is normal. Most coins don't pass the checks.

### Something not working?

| What you see | Fix |
|---|---|
| `python` is not recognized | Run the Python installer again and tick "Add python.exe to PATH". Then open a new terminal. |
| `No such file or directory` | The terminal is in the wrong folder. Redo Step 3 from the folder that has `README.md` in it. |
| `Startup message NOT confirmed delivered` | Your token or chat ID is wrong, or you haven't pressed **Start** in the bot's chat. |
| You changed `.env` and nothing happened | Stop Kestrel with `Ctrl+C` and start it again. |

### Optional extras

Kestrel works without these. To add one, put it on its own line in `.env` and restart.

| Line in `.env` | What it adds |
|---|---|
| `SOLANA_RPC_URL=` | **Recommended.** Makes the bundle and linked-wallet checks reliable. Get a free RPC URL from [Helius](https://www.helius.dev/) and paste the whole URL. |
| `ANTHROPIC_API_KEY=` | Turns on the AI narrative check. This is a paid API key from [console.anthropic.com](https://console.anthropic.com/). |
| `X_BEARER_TOKEN=` | Checks X accounts in more detail. |

**Post to a group instead of a private chat:** add the bot to the group, send `/start` in the group, then repeat Step 5. A group's chat ID starts with a minus sign, so copy that too. For a channel, add the bot as an admin and post any message.

**Restart automatically after a crash:** use this command instead of the one in Step 7. The window stays blank because messages go to `scanner.log`.

```powershell
powershell -ExecutionPolicy Bypass -File run_scanner.ps1
```

### Mac and Linux

Follow the same steps, with these commands:

```bash
python3 -m pip install -r requirements.txt
cp .env.example .env
nano .env
python3 "scanner_v4 (1).py"
```

If `pip` says "externally managed environment", run `python3 -m venv venv && source venv/bin/activate` first. Run that `source` command again each time you open a new terminal.

> 🔒 Never share your `.env` file or upload it anywhere. It holds your keys.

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
