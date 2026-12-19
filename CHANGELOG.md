# Changelog

Plain-English history of what changed and why, so anyone (or any Claude session)
picking this repo back up after a pull can see what happened since they last looked,
without reading raw git log. Newest entries at the top. See also
[research/README.md](research/README.md) for the state of the winners-data research.

## 2026-12-18

- **Rewrote the README setup for complete beginners.** It's now seven small
  Windows steps near the top (no git needed), with a fix-it table, and the
  optional keys moved out of the way. It also says to delete the sample
  `SOLANA_RPC_URL` line if you have no Helius key, because the placeholder would
  override the working public default. No scanner code changed.
- **Kestrel is public at github.com/maddexr16/Kestrel.** It's a cleaned copy: no
  keys, emails, Telegram export or logs anywhere in its history. This repo stays
  private with everything. Added a full README (features, sample alert, setup,
  tuning, not-financial-advice note), an MIT license and `requirements.txt`.
  The public repo doesn't update by itself: new work has to be copied over.
- **Keys moved out of the code into a local `.env` file.** The Telegram bot
  token, chat ID, Anthropic key and Helius RPC URL used to be written into
  `run_scanner.ps1` and `scanner_v4 (1).py`. They now live in `.env` next to the
  launcher (git ignores it). `run_scanner.ps1` loads it on start, and so does the
  scanner if it's run by hand. **Every machine needs its own `.env`**, copied from
  `.env.example`, or the bot starts with no token (the launcher logs a warning).
  This is the first step before the repo goes public as Kestrel.
- **The bot is now called Kestrel.** Its start/stop messages and the launcher's
  crash alert say "Kestrel", and its Telegram display name was set to Kestrel
  (the @TismTrencherBot username is unchanged). The repo moved to maddexr16.

## 2026-12-17

- **The narrative check has been off for a long time: the Anthropic API key
  in `run_scanner.ps1` is invalid.** Anthropic now answers it with 401
  "invalid x-api-key" (tested today). That's different from the earlier
  "credit balance is too low" outages. The log has ~2,500 "Narrative check
  skipped: Anthropic API key rejected" lines, and every coin below went out
  unscored. None of the owner's winners/losers do anything until a new key
  from console.anthropic.com is put in `run_scanner.ps1` and the scanner is
  restarted. Not fixed yet: it needs the owner's new key.
- **Added five owner winners (#45–#49). The bot called all five**, early, while
  the narrative check was down. Best multiples are from the bot's own 2x/3x
  replies in the log:
  - Impeach ($Impeach, `F2xQeTCT…`), ~44x. "Good political catch." Launched
    11-03, US midterm election day, as "The Peach of Impeachment".
  - A Meme Dog ($AMD, `DDmGnuvr…`), ~144x. Owner: "a 100x+", "such a good
    narrative". A meme dog on AMD's stock ticker, paired against tokenized
    AMD stock, riding the stocks-vs-tokenization story.
  - Anakin Skywalker ($Anakin, `ExxzYBTt…`), ~117x, paired against $PUMP.
  - Warren Currency ($Warren, `F48FcVZS…`), ~86x. Named after a clip of
    Buffett saying he'd make "Warren Currency", with a deadpan
    Berkshire-letter site, paired against tokenized BRK.B.
  - paws at you ($paws, `Fp4JkqEc…`), ~27x, later ~$1.6M. A viral cat meme
    that ordinary X users were already posting.
- **Wrote the common pattern into the narrative check, as the owner asked.**
  The name is something people are already saying or seeing right then, and
  it needs no explanation ("would someone who saw today's timeline get it in
  one second?"). It applies to these five and to CHONK, JOLLY, Super Inu,
  mucron and Glow. Pairing against a stock or $PUMP is noted as a plus, not
  the reason.

## 2026-10-18

- **RugCheck went down, so the bot now runs the security check itself until
  it's back.** Late on 10-18, `rugcheck.xyz` stopped resolving everywhere, not
  just on our PC. Every coin got stuck at "RugCheck error" and no alerts went out.
  Now, when RugCheck can't be reached or returns a 5xx error, the bot builds the
  same report from the Helius RPC plus DexScreener (`chain_report`). That report
  covers mint/freeze authority, holder count, top-10 and single-wallet %
  (pools/bonding curve left out using DexScreener's pair address), and
  dangerous Token-2022 settings. Bundle and linked-wallet checks still run.
  The fallback can't see RugCheck's own flags (LP unlocked, insiders,
  copycat), so alerts sent this way say "RugCheck ❓ down, checked on-chain".
  When RugCheck answers again, the bot uses it again automatically. We looked
  at Solana Tracker (needs a paid API key for this volume; its website blocks
  bots) and GoPlus (free, but leaves out holders on graduated coins) and went
  with the on-chain check instead.
- **Two temporary failures now get rechecked instead of rejecting a coin for good:**
  - **RugCheck "Large Amount of LP Unlocked".** This flag tends to appear right
    as a coin graduates and then clear. El Gato was rejected for it and ran to
    ~$650K. It caused 503 of the 1,458 rejections since 10-15. The bot now
    rechecks every minute and only rejects if the flag is still there after 15
    minutes (`LP_UNLOCKED_RETRY_MIN`). Every other RugCheck danger still rejects
    straight away.
  - **Website returning 403 or 429** (blocked or rate-limited). FTR was rejected
    this way and ran to ~$1.7M. These now get 3 tries, 2 minutes apart, like
    "website did not load". Other 4xx errors still reject.
- **The multiple-check fix (PR #82) was closed at the owner's request.**
- **Added three owner winners the bot missed (#42–#44), all rated "really good
  narrative":**
  - Flying Tesla Roadster ($FTR, `DFMt2FyL…`), ~$1.7M. Rejected because its
    website returned 403 when checked; the same page loads fine now.
  - El Gato ($Gato, `55A3VxMB…`), ~$650K. Rejected because RugCheck flagged
    "Large Amount of LP Unlocked" right as it graduated. RugCheck shows no risks
    for it now.
  - catonboard ($onboard, `5ubruMYp…`), ~$580K. The narrative check gave it
    37/100 minutes after launch, while the dev's post was still small. That post
    later reached 41K views.

  Both the RugCheck flag and the website error turned out to be temporary, but
  either one rejects a coin for good. "LP Unlocked" alone caused 503 of the 1,458
  rejections since 10-15. Both are now rechecked (see the entry above).
- **Added four owner winners (#38–#41), all called by the bot:**
  - mucron (`3A3qjns3…`): a cartoon Macron over a burning Paris during the live
    France riots, with "live real attention especially on twitter". Called at
    ~$21K, best ~38x.
  - Tetsuo Super Intelligence ($TSI, `AcV6CcpM…`): named after an AI project's
    own "TETSUO SI" music video. Called at ~$75K, best ~10x.
  - HeyGrok (`81a4zMdX…`): a "Hey Grok, launch a coin" voice launchpad. Called
    at ~$24K, best ~22x.
  - Glow (`9KDhovVA…`): Solana's new mascot, which the chain switched its own
    profile picture to. Called early at ~$31K, best ~29x.

  The owner rated TSI and HeyGrok as "really good tech". The Anthropic credit
  balance had run out, so mucron's narrative check was skipped and it went out
  without a score.
- **The scanner was found stopped on 10-18 at ~7:55 AM, 72 hours after the last
  boot.** The likely cause is the scheduled task's default "stop after 3 days"
  limit. The owner was given the elevated command that removes the limit.

## 2026-10-14

- **Added Quantum Inu ($QI, `8TiMkgvs…`) and Space Inu ($SI, `HfpLdX35…`) to
  the owner's winners (#36, #37), and noted on Doge Pepe (#35) that it was
  "called a little late".** Owner: all three had "really good narratives that
  got the attention they deserved" and fit the main meta. Space Inu: the bot
  called it at ~$32K on the curve, 2 minutes after a post spotted an "inu" in a
  SpaceX Falcon 9 launch, and it ran ~19x (~$600K). Quantum Inu launched on PQC
  Market instead of pump.fun, so the bot never saw it; it went ~$39K to ~$5.8M
  in about a day. For DOPE, the owner's only complaint was timing: the ~$175K
  call left less room than an earlier one would have.

## 2026-10-13

- **Added Doge Pepe ($DOPE, `33jENUQn…`) to the owner's winners (#35).** Owner:
  "such a good narrative that got so much attention". Its site sells it as "Wrong
  API. Right face. The most expensive accident in meme history", a coin launched
  by mistake with a Doge-Pepe mashup face. The bot called it on 10-11 at ~$175K,
  about 3 minutes after its PumpSwap pool opened, and its best was ~12x (~$2.1M).
  The "Rejected DOPE: narrative 24/100" line in the log is a different $DOPE (a
  drug-dealer-themed launchpad), not this one.

## 2026-10-08

- **Added Smack Cat ($SMACK, `CjZNMqjb…`) to the owner's losers (#25).** Owner: "had a
  huge bundle at the very beginning". On-chain, three wallets bought ~15% of supply in
  the coin's creation block. The dev bought ~10.9% of that inside the create
  transaction itself, and the other two bought 2.6% and 1.4%. All three had sold out
  within five minutes. The bot called it at 13:21, about four minutes after it
  graduated, at ~$115–145K. It was ~$34K two minutes later. Only the owner's call and
  this evidence went into the prompt, with no lesson drawn.
  - **Why the bundle check passed it:** the card said "2 wallets bought 3.9%". The
    check counts a buy only when tokens leave a pool in the same transaction. In the
    create transaction the supply is freshly minted, so nothing leaves a pool, and the
    dev's ~10.9% buy is skipped. Counting it gives ~15%, which still passes: the limits
    are 30% bought or 10% still held, and they held 0%. Not changed.

## 2026-10-07

- **Added Harmful Slot Machine ($HSM, `2856wfnQ…`) to the owner's winners
  (#34).** Owner: "great narrative". Vitalik Buterin called pump.fun a "harmful
  slot machine", it trended on X, and this coin took the exact phrase. The bot
  called it ~30 seconds after it graduated at ~$38K, and it was ~8x (~$300K)
  within the hour.

- **Added fly-42 project ($FLY, `AHmD5jaF…`) to the owner's winners (#33).**
  The owner ranks it with Agency and NPCs: "the tech works", and it's
  "something separate from the current meta". The bot called it today at ~$23K
  on the curve, and it ran ~32x (~$730K) within hours on ~$2.2M of volume. The
  coin is run by a simulation of a real fruit fly's fully mapped brain, with no
  AI. When its feeding neurons fire, it buys back and burns its own token.

- **The bot's own winners in the live-trend list no longer need to be "still
  holding at least half their peak".** Owner's call: a coin that did 10x+ and
  isn't on the losers list counts, even after it pulls back. The losers-list
  check still keeps known rugs like ARMY out.

- **Added phubber ($phubber, `CBcjQNdt…`) to the owner's winners (#32).** Owner:
  "such a good narrative with all the attention needed". The bot called it on
  10-05 at ~$31K, just before it graduated, and it ran ~76x (~$2.4M). The name
  is the real word for someone always on their phone, and the coin makes fun
  of its own holders checking the chart.

## 2026-10-05

- **The narrative check now sees what's trending right now, not just past
  examples.** Each check gets a short live "Trending right now" list built from
  free, keyless sources: top US Google searches (with a headline each),
  GeckoTerminal's trending Solana pools, CoinGecko trending coins and categories,
  and the bot's own recent calls that look like real winners: 10x or more, still
  holding at least half their peak, and not on the owner's losers list (so
  pump-and-dumps like the 09-30 batch and bundled coins like ARMY are left out). It refreshes at most
  every 15 minutes (`TREND_REFRESH_MIN`), adds ~700 tokens per check, and a source
  that's down is just left out. Claude is told a match helps, but a theme missing
  from the list isn't held against a coin. Reddit was tried and blocks keyless
  requests.

- **Added Team Human ($Human, `8nPoBHiB…`), SpaceXSI ($SXSI, `DQysBW79…`) and
  Self-Aware Meme ($SAM, `JCsKWhEL…`) to the owner's winners (#29–#31), and updated
  Agency (#27) to its ~637x (~$28.5M), the bot's best call yet.** Human was called
  ~$92K three minutes after graduating and ran ~61x on the brand-new #TeamHuman
  anti-AI movement. SXSI was called ~$28K and ran ~34x on the "Super Intelligence"
  meta: Elon posted "SpaceX is a super intelligence company" and Nikita Bier replied
  "SXSI". SAM ran ~17x as an early coin launched on Agency's launchpad.

## 2026-10-02

- **Added PUMPFUN ARMY ($ARMY, `29REVVLF…`) to the owner's losers (#24).** Owner: "a rug
  pull", "the chart is clearly bundled". It was added *before* any dump, at the
  owner's choice: at 17:58 it was at its high (~$2M), and the bot's tracker showed
  43x from the ~$28K call at 17:33. The case: ~$27K to ~$2M in 25 minutes on only
  ~$10–20K of volume a minute. Buys outnumbered sells about 7 to 1, and the chart
  was a straight staircase. The pool held only ~4% of supply (~$130K liquidity).
  ~20 wallets each held an even 1–2.4%, so every holder and bundle check passed.
  The pitch was "I rented humans to hold signs in SF". Only the owner's call and
  this evidence went into the prompt, with no lesson drawn. Many winners ran off
  someone else's X post, so the linking isn't held against it. Possible filter, not built: reject when the pool holds a
  tiny share of supply relative to market cap.

- **Added Agency ($Agency, `7VertkgF…`) and Quest ($Quest, `AV9TkfXb…`) to the owner's
  winners (#27, #28).** Owner: both had "very good tech and attention". Agency was
  called at ~$44K about 7 minutes after graduating and ran ~93x (~$4M), and was
  still ~$1.9M a day later. It's a launchpad where each coin gets an AI "mind", and
  its site showed real usage (135 coins, $50K fees, a live feed of each AI's
  decisions). That's the line between it and losers SEND and Launch On Si, which
  pitched the same "launch coins with our tool" idea with nothing working. Quest
  ("The Aethra Quest") was called at ~$20K on the curve and peaked ~15x (~$370K). It's
  an open-world fantasy game that runs in the browser.
- **Merged the loser PRs #70–#72** (GENESI, SEND, Clippy, Launch On Si). The owner
  chose not to build the graduation fixes discussed below (real market cap after
  graduation, a 2-minute wait). They stay as notes only.

- **Added Launch On Si ($SI, `6yQbxMKU…`) to the owner's losers (#23).** Owner: "just
  went to zero when the bot sent it". It was called at 15:43, 42 seconds after it
  graduated from pump.fun. That was the top: its price was ~$47K–81K in that minute,
  ~$11K two minutes later and ~$3K by 15:55. Its pitch was another "launch a coin
  with our tool" site (launchon.si: a .si domain, a server and an AI-built site for one
  payment), with nothing actually launched through it. It also uses Super Inu's SI
  ticker. The narrative check ran and passed it; the Anthropic credits had come back
  around 15:43. Two notes, nothing built:
  - The bot saved the call price as ~$20K, but the real price was ~$40–80K. Right
    after graduation, DexScreener's new PumpSwap pair can show a stale market cap. So
    the "SI 3x" multiple it posted was really the price it was called at, not a gain.
  - This is the same timing gap as SEND: it was called seconds after graduating, at
    the peak.

## 2026-10-01

- **Added SEND ($SEND, `DgAsgSp9…`) and Clippy ($CLIPPY, `4Vo1Kymb…`) to the owner's
  losers (#21, #22).** Both were rated ~80 with a winner match and dropped 80–90% within
  minutes. SEND was called at ~$43K eight seconds after it graduated from pump.fun.
  Clippy was called at ~$39K two minutes after launch, as a StonkFun news coin on a
  Microsoft post. Neither was a dev rug or a launch bundle: the bot's own bundle and
  linked-wallet checks still pass both. Old, busy trading-bot wallets sold into the
  spike right after each alert. Lessons written in: an unproven "launch coins from
  ChatGPT" tool pitch (its site was gone within the hour) gets no winner match, and a
  big brand's post about its old mascot isn't fresh news. The bigger gap is timing.
  The market filter has no limit on how far a coin has just spiked or how recently it
  graduated. A "don't chase" rule was discussed but not built.
- **Added GENESI ($GENESI, `BAnD9jxn…`) to the owner's losers (#20).** Owner: "a
  rug". It was called at ~$22K three minutes after launch and was ~$3.6K soon after.
  An AI-lore coin on the "Super Intelligence" phrase, posted only by the dev's
  15-follower X as "my first project". The creator wallet had actually launched 37
  coins, almost all dead at ~$2.8K. RugCheck now flags "Creator history of rugged
  tokens", which the bot rejects on. That flag evidently wasn't there yet at 15:14,
  when the bot checked: RugCheck seems to add it some time after launch.
- **Added Charles Ponzi Coin ($PONZI, `jKvwyqXT…`) to the owner's losers (#19).**
  Owner: "horrible, the narrative is terrible". The narrative check passed it, and
  the bot called it at ~$22K three minutes after launch. It's a self-aware "ponzi"
  joke with flywheel buzzwords. Its site promises S&P 500 airdrops that aren't live
  ("CA soon"), and its linked X couldn't be found. Lesson written in: "this is a
  ponzi" jokes and "rewards coming soon" tokenomics score low.
- **Added Copium ($COPE, `87S4PyQa…`) to the owner's losers (#18).** Owner: "the
  twitter account did not post the ca for this coin, I think it's fake". Its X
  (@useCopium, made the night before, 7 followers) and site (copium.rip) never
  mention this address. The bot called it at ~$26K and it was ~$12K soon after.
  Lesson written in: a coin claiming to be a product's official token needs that
  product's own X or site to name this exact CA.

## 2026-09-30

- **Fixed: StonkFun coins paired with tokenized stocks were found late.** Owner asked
  why ARCHY (`9k1N3yh1…`) was sent at ~$150K at 15:33, after its run from ~$60K to
  $359K (15:15–15:20). GeckoTerminal's new-pools feed lists these pools stock-first
  ("MCDx / ARCHY"), and the bot only took the first token. It picked up MCDx (old, so
  ignored) and never watched ARCHY. It only found ARCHY when a side ARCHY/SOL pool
  opened on Meteora at 15:22, after the peak.
  - Now both tokens in each new pool are watched. SOL, USDC and USDT are skipped.
  - No filter changed. Old tokens like MCDx still fail the 60-minute age rule.
  - CROOK was *not* affected: its pool is listed CROOK-first. It was held back until
    ~$104K by the "1h volume > market cap" rule, which stays as it is.

- **Added today's Solana 5x+ coins to the winners, and the ones that crashed to the
  losers.** Owner asked for this. Robinhood coins were left out, since Robinhood is
  being removed.
  - **Winners #23-26:** The Torture Chamber ($Saw, ~61x, from a viral "AI torture
    chamber" story), Pump Inu ($PI, ~18x), Mr Crookshanks ($CROOK, ~7x, a cat found
    in NVIDIA's AI training data) and Gingitsune ($Gingitsune, 5x, a viral rare fox
    in Japan).
  - **Losers #10-17:** WNBA, BOAT, QRCAT, FZ1073, Octopus, DotPaid, BMI and Neko.
    Each did 5-16x, then crashed below its call price. All were generic names with
    no fresh news, and all were sent while the narrative check was off.
  - These only matter once the Anthropic credits are topped up. Until then, the
    narrative check doesn't run at all.

- **Removed Robinhood Chain scanning (undoes PRs #64 and #65).** Owner: "remove the
  robinhood chain so its back to how it was yesterday". The scanner is back to
  Solana only, exactly as it was before PR #63. The only thing kept from 09-29 is Super
  Inu as winner #22. The Blockscout key is gone from `run_scanner.ps1`. The old
  `rh_called` list in `scanner_state.json` is dropped the next time the state is saved.
  In its ~18 hours it sent 30 Robinhood cards. OCTCAT did ~20x and PAIR ~7x. tit had
  its liquidity pulled, and Dots fell to 0.2x.
- **Why so many alerts today: the Anthropic credits ran out again.** Since ~20:05 on
  09-29 (PC time) every narrative check fails with "Your credit balance is too low".
  195 coins skipped the check and were all sent. Earlier on 09-29, while it worked, it
  rejected 77 of 103 coins (75%). So 09-30 had 129 Solana calls by 12:38, against
  100 in all of 09-29, plus 19 Robinhood cards. Topping up at console.anthropic.com
  fixes it without a restart.

## 2026-09-29

- **Removed the "🔁 waking up" feature (PR #63, see below).** Owner: "I don't want
  it". It never went live (the scanner wasn't restarted in between). The bot is back
  to only calling coins under 60 minutes old and under $180K. Super Inu stays in the
  winners list as #22. Robinhood scanning is unaffected.
- **Robinhood holder checks are on.** The owner's free Blockscout key is committed in
  `run_scanner.ps1` as `BLOCKSCOUT_API_KEY`. Robinhood coins now get the same holder
  rules as Solana:
  - reject if one wallet holds ≥15%
  - reject if the top 10 hold >50% (pool, launchpad and other contracts left out)
  - wait until the coin has 75 holders

  Blockscout leaves total supply empty on brand-new coins, so it's worked out from
  market cap ÷ price. Tested: SIF (the 72/100 test card) is now rejected because one
  ordinary wallet holds 79%. On Pons coins the launchpad's curve contract (~57%) is
  correctly left out.
- **Robinhood Chain coins are now scanned too, alongside Solana.** Owner asked for it
  "doing the best you can", and said it must not mix with or affect the Solana coins.
  So it's a separate scan:
  - its own step in the loop (its errors are caught there)
  - its own 2 worker threads
  - its own called-coin list for 2x/3x replies (`rh_called` in the state file)

  The only changes to existing code are an optional `chain` argument on
  `social_check`/`is_copycat` (default Solana), one extra narrative-input line that
  appears only for Robinhood coins, and saving `rh_called`. Old and new code give
  identical results on Solana coins.
  - **Finding coins:** GeckoTerminal new pools + 5-minute trending pools, every 30 s.
    DexScreener doesn't list the Pons launchpad at all. It backs off for a minute if
    GeckoTerminal rate-limits it, so Solana keeps its share of that limit. DexScreener
    profiles/boosts on Robinhood are also picked up.
  - **Filters:** the same market rules as Solana, the same socials rules, and the
    same narrative check (told the coin is on Robinhood Chain).
  - **Safety:** GoPlus rejects honeypots, can't-buy/can't-sell, >10% tax, creators
    with past honeypots, owner-changeable balances, hidden owners and pausable
    transfers. GoPlus has no data on most coins in their first minutes (1 of 12 in a
    test). A coin made by a launchpad (Pons, Bankr, Clanker…) passes with a ⚠️. A
    hand-deployed contract with no data is retried for 3 minutes, then rejected.
  - **Not covered at first:** holder counts, top 10 % and bundles. Holder data needs a free
    Blockscout key (dev.blockscout.com) set as `BLOCKSCOUT_API_KEY` in
    `run_scanner.ps1`; the code uses it if present (untested without a key).
    Bundle/linked-wallet checks are Solana-only.
  - **Tested live:** 4 minutes saw 63 Robinhood coins (29 Pons, 30 Uniswap, 4 Bankr).
    2 passed the market filters. One full card built: SIF, a Jensen Huang "SI
    factories" news coin, scored 72/100 with a JOLLY match. The other had no socials
    and was dropped. Cards start with 🟢 ROBINHOOD CHAIN.
- **New: "🔁 waking up" alerts for older coins.** Owner asked why the bot never
  found Super Inu ($SI, `DEW9dSN6…`) early. It launched 09-21 at ~15:45 UTC and hit
  $3.5M within 35 minutes, before the scanner was even set up (first commit 16:26 UTC
  that day). It then ran again from ~$21M to ~$59M today, 8 days later. DOTS (launched
  09-28) ran 11 hours after launch. The bot only looks at coins under 60 minutes old
  and $180K, so it could never see either run. Now:
  - Every 60 s the bot pulls GeckoTerminal's trending pools (5-minute window), plus
    DexScreener's boosted coins and older coins among new profiles.
  - An older coin (1 hour to 30 days, $40K–$30M) counts as waking up when:
    - its 1h volume (all pools) is ≥$50K and ≥4x its usual hourly volume,
    - its price is up ≥25% in 1h (or ≥60% in 6h and still rising),
    - and it's still moving: more buys than sells in the last 5 minutes.
  - It gets every normal check except the launch bundle (meaningless days later). The
    narrative check is told it's an old coin waking up and has to find the fresh news
    behind it, and that this is the original coin for that news.
  - Backtest on hourly data: DOTS would have been flagged at ~$150–450K (peaked
    ~$2.8M). Super Inu would have been flagged at 14:00 UTC today (34x volume, +72%)
    and again at 19:00, before $53M. On live feeds for 5 minutes nothing qualified:
    older trending coins were flat or falling. A forced test card for SI scored
    86/100 with a winner match.
- **Added Super Inu ($SI) to the owner's winners (#22):** named after Trump's
  "Super Intelligence" rename of AI. The original coin pumps each time he repeats it,
  while copies launched on the later posts go nowhere.
- **Bundles that hand their tokens to fresh wallets are now caught.** Owner: top 10 at
  25–30% is fine if the coin isn't heavily bundled, but PAYR (`2R8L9V36…`) shouldn't
  have been sent. (A 25–30% top 10 already passes; the limit is 50%.) Bubblemaps showed
  one 219-wallet cluster holding 64%. The bot called it at ~$20K 5 minutes after launch
  with a 🎯 winner match, and it was ~$4K 15 minutes later. Rebuilt from its first 1,787
  successful transactions: 7 launch wallets bought 16.5%, then **three of them handed
  their tokens to fresh wallets** instead of selling. So the bundle check saw them
  "still holding" only 4.5%, under its 10% limit. The linked-wallet check saw nothing,
  because the holders were aged 1000+-transaction or Binance-funded wallets, which it
  skips on purpose. Changes:
  - For each top holder, the linked-wallet check now looks at who signed the
    transaction that first gave it the coin. If that was a launch wallet or a small
    wallet (<1000 txns, so not a busy relay or trading-bot service), the holder is
    linked.
  - Tokens the launch wallets handed on count toward the bundle's 10% "still holds"
    limit. PAYR: 2.9% + 7.6% = 10.5%, now rejected.
  - Bug fix: the funding lookup asked Solana for version-0 transactions only. Newer
    wallets send version-1 transactions, which were silently skipped (1,203 of PAYR's
    1,787 were v1).
  - The check's time limit went from 30 s to 45 s (it takes ~15–30 s on live coins).
  - Tested on 9 live coins 12–81 minutes old: none rejected by the new rule. Still not
    caught: wallets that buy from the curve on behalf of many others (PAYR had two).
    They look the same as trading-bot relay wallets.
- **New "Linked wallets" check (what Bubblemaps shows).** The launch-bundle check
  only sees the first 2 blocks. Bundlers also buy later from wallets they funded
  beforehand. At alert time, the bot now traces who first funded each of the top 20
  holders. It counts a holder as "linked" if that first SOL came from a throwaway wallet
  (≤5 transactions ever), from the same small wallet as another top holder, or in the
  exact same odd amount as another top holder. Busy funders (1000+ transactions, such as
  exchange hot wallets) are never used to link wallets. The coin is **rejected at ≥15%
  of supply** in linked wallets and gets a ⚠️ at ≥5%. The alert card has a new "Linked
  wallets" line. Found on `4U6n3SPm…` (sent 09-28, dumped in 10 minutes): at +3 minutes
  all top 20 holders were funded by 1–4-transaction hop wallets (33% of supply). 10 other
  live coins scored 0–9%. It was running uncommitted on the always-on PC from 09-29 12:41
  and blocked one coin in that time (TSUKI: 11 of the top 19 holders, 22%). Now committed.
- **Fixed: freshly graduated coins were called late (PR #43, made 09-24, merged
  today).** DexScreener counts volume per pool. Right after a pump.fun coin graduates,
  its new pool shows only a few minutes of "1h volume", so the coin failed "1h volume >
  market cap". The rule now uses the coin's 1h volume across all its pools. POLAR
  (`3MPMS79f…pump`) at 01:21 (~$53K) had ~$69K total vs ~$19K in the new pool. With the
  fix it passes then, instead of being called ~25 min later at ~$75K. The rule is no
  stricter or looser, but a few more just-graduated coins will get through. The PR's
  POLAR and NPCs winner entries were dropped in the merge, because both were already
  added to `main` separately.
- **The narrative check keeps going down because the Anthropic API credits run out.**
  Every call then fails with "Your credit balance is too low". The scanner logs
  "Narrative check skipped" and sends the coin anyway. The log shows three outages
  (times are the PC's local time): 09-26 18:31 to 09-27 14:06, 09-27 23:25 to 09-28
  17:40, and 09-29 ~09:46 until the owner topped up that afternoon. That's 268 skipped checks and 331
  coins sent with no check. Whenever the credits at console.anthropic.com run out,
  none of the owner's good/bad labels do anything.
- **Added Dotsbook ($DOTSBOOK, `BLfojWur…`) to the owner's bad list:** "rugged". OpenAI
  posted "Your dot is ready to meet you." at 17:03 UTC. Between 17:11 and 17:20 the bot
  sent four coins about it: Dots (`4oXRvXwW…`), dots. (`6r3BXkte…`), DOTSBOOK and Dot
  (`HvB4QcpU…`). None went above its alert price (~$21–47K), and all were ~$4K an hour
  later. All four went out during the credit outage. None had its own X or site. Their
  names were all different, so the same-name copycat filter didn't catch them.
  Lesson (corrected after the owner pointed out a dots coin that did well): the theme
  was fine. These were late copies of a name an older coin already owned, launched after
  the news was already public. Same lesson as the YAP copy.
- **Added dots ($DOTS, `7MYpDaZ1…`) to the owner's winners:** "the dot coin that did
  good", and the owner wished the bot had called it early. It launched 09-28 17:57 UTC on
  stonkfun.xyz on a leak that OpenAI's next product would be called "Dots". It sat at
  ~$40–80K overnight, jumped to ~$450K on @ChrisGPT's "Exclusive: Tomorrow OpenAI will
  unveil 'Dots'" post (05:07 UTC), and peaked ~$2.8M when OpenAI posted at 17:03 UTC.
  **The bot never looked at it.** It was quiet during its first hour, and it only took
  off 11 hours after launch, while the scanner ignores anything older than
  `MAX_AGE_MINUTES = 60`. Writing it in teaches the narrative check that a credible leak
  about a named product counts as news. That only helps a coin that runs within its
  first hour. Catching a coin that wakes up later would take a new "old coin waking
  up" feed, which hasn't been built.
- **Added Parasite ($PARASITE, `3kmygWKZ…`) to the owner's winners:** "did so good",
  "such creative and new tech". Called ~$48K (it passed the narrative check), peaked
  ~89x (~$4M), and was still ~$2M a day later. It's a launchpad for coins that trade
  against another coin (the "host") instead of SOL, and every trade burns the host
  token. Written in next to NPCs, YAP and launchdap as the top tech pattern.

## 2026-09-28

- **Anthropic API key now committed in `run_scanner.ps1`** (owner's call; repo is
  private). Until now it only lived on the always-on PC, so a fresh clone or pull on
  another machine ran with the narrative check and winner matches off.
- **"DEX Paid" was always ❓ unknown; fixed.** DexScreener changed its orders API to
  return `{"orders": [...], "boosts": [...]}` instead of a bare list, and the scanner
  treated anything that wasn't a list as "unknown". It now reads the `orders` list and
  shows ✅/❌ again (checked on live coins: paid → ✅, unpaid → ❌).
- **Looked at capitoday.com/dex-status as a replacement and decided against it.** It
  checks the same DexScreener order data ("tokenProfile" + "approved"). Its only open
  endpoint (`/api/dex-events`) returned nothing even for coins paid 45 minutes earlier,
  and the endpoint that actually answers is locked to their own website ("Only the
  official frontend can access this endpoint"). Going to DexScreener directly is the
  same answer without the middleman.

## 2026-09-25

- **Added Muse Academy ($MUSE+, `5CF7TGQZ…`) to the owner's bad list:** "crashed as soon
  as the bot sent it" (~$20K to ~$4K in minutes). It passed the narrative check. An add-on
  ("learning layer") for Meta's Muse AI agent, with a 5-follower X made an hour before
  launch, on a day with dozens of Muse spinoffs. Lesson written in: a late "X for <trend>"
  spinoff with no audience of its own scores low.
- **Added PAPOI ($PAPOI, `DFx7Rww2…`) to the owner's winners:** "a really good viral meme
  coin", "I like the narrative". A viral TikTok brainrot character, with the TikTok video
  as its website link. Called ~$21K at launch, 6x (~$125K) within the hour. Lesson written
  in: judge the character's reach, not the follower count of whoever posted about it.
- **Added tunepad ($tune, `4JyWBXRA…`) to the owner's bad list:** didn't perform, tech
  "isn't that interesting/cool or beneficial", nothing to laugh at or use. A launchpad that
  turns a drawn token image into a song. Called ~$24K, never went higher, ~$4K an hour
  later. Lesson written in: live tech isn't enough. It has to be clever and matter to
  traders (like YAP, launchdap, NPCs), or be funny enough to share.
- **Added The Hero ($Cassie, `BdiEj3wn…`) to the owner's bad list: "a rug".** News coin on
  a Daily Mail post about a bulldog killed protecting her owners from a bear. The bot sent
  a first Cassie (`1i52VY1M…`, 2x) and, 4 minutes later, this exact clone, both with a winner
  match. The clone reused the first coin's metadata file and even its community link pointed
  to the first coin's address. The narrative check can't see that metadata, so this entry
  alone may not stop the next clone.
- **YAP ($YAP, `jLz71QZf…`) added as the owner's second-best winner:** "the tech is
  genius". Called before it trended, ran to ~$1M. A pump.fun launcher where creator fees
  pay the people who post about the coin on X (posts scored from the X API, fees split to
  wallets). Written in next to NPCs and launchdap as the strongest tech pattern.
- **Scam YAP copy (`HC2LS6bU…pump`) added to the bad list.** Launched ~4.5 hours after
  the real YAP was already trending, same name/ticker, no real links, died to ~$2K. The bot
  alerted it too. Lesson written in: a same-name coin launched hours after the original
  already ran is a copycat, unless the official project posts its CA (contrast Wumpus,
  where both launched minutes apart).
- **NPCs ($NPC, `7GUnr7kr…`) is now the owner's best winner:** "my best coin yet". The
  bot found it at ~$20K and it ran to ~$4M (~120x). It was already winner #8; the entry in
  the narrative check was updated with the new peak, the correct site (wenpc.family, not
  wenpc.fun), and what the site actually does: creator fees spawn LLM-run "NPC" wallets
  that trade pump.fun coins, buy $NPC and never sell, and burn half of it. Written in as the
  top pattern: a classic meme plus a working mechanism that feeds buys back into the coin.

## 2026-09-24

- **Added two coins to the owner's winners** (owner chose to take only these from the draft
  that also had a price re-check, a >$180K volume rule and a young-coin rule; those were
  dropped):
  - **Wumpus (`36FbaZEe…`)**, Discord's viral mascot: called ~$27K with a winner match, did
    4x. A scam Wumpus (`J8M6qnK6…`) with the exact same links was dumped by its dev minutes
    earlier, and the bot had sent it too. The narrative was fine; the rug was a launch problem.
  - **GoCollect (`nDZknLvf…`)**: real-world graded-card treasure hunt powered by Collector
    Crypt, like SGO. $11K → $340K in 6 minutes, $600K+ later. The bot never alerted it:
    "1h volume > market cap" blocked it at minutes 1–2 and the $180K cap after that.

- **Added Rare Candy | PokeFi ($CANDY, `46SPdAZq…`) to the owner's bad list:** "I do not
  like this coin at all". It passed the narrative check. The pitch was loans against graded
  Pokémon cards: a polished site whose "offers" are just Collector Crypt listings, with 10 X
  followers on a recycled 2010 account. Called ~$20K, now ~$6K. Lesson written in: a polished
  site isn't working tech, and no audience means score it low.
- **First confirmed winner match: Xi The Pooh ($Xi, `7c67PJmH…`), added to the owner's
  winners.** The owner called it "the best one the bot sent yet" and said the narrative and
  rating were accurate. Launched within a minute of a Polymarket "JUST IN" post about
  protesters dressed as Winnie the Pooh at Xi Jinping's D.C. state visit. The bot called it
  ~$23K at 3 minutes old with the 🎯 winner-match line, and it peaked ~$180K with ~$690K
  first-hour volume. Written in as the best example of the news play.
- **Added Pickz.Fun ($PICKZ, `ANGDgBZc…`) to the owner's bad list:** little volume or
  attention, didn't perform. It was the first coin to pass the newly enabled narrative check.
  "Humans vs AI NFL pick'em, coming soon", 64 X followers after a year, no live product.
  Called ~$56K after it had already peaked at ~$140K, now ~$35K. Lesson written in: a
  "coming soon" idea is not tech; ZOP and launchdap were live with real attention on day one.
- **Added launchdap ($dap, `8LHgAXXP…`) to the owner's winners:** "good tech", huge
  volume, lots of attention. Called ~$88K, peaked ~$465K, ~$1.2M first-hour volume. A
  working "backwards launchpad" (buyers queue first, coin created and bought in one
  transaction, dev last, so no snipers), with full docs and an on-chain program.
- **Narrative check turned on** (Anthropic API key added to `run_scanner.ps1` on the
  always-on PC; not committed). Two fixes from its first live coins:
  - **Logos labeled with the wrong image type broke the whole check.** gmgn.ai served a JPEG
    labeled `image/webp`, the API refused it (400), and the coin went out unchecked. The
    image type is now read from the file's own bytes.
  - **First winner match was a false alarm, now fixed.** "Anonymous Kangaroo" linked an
    @Zcash post and Claude called it CHONK-like without being able to read the post, which
    only said "The fight that made Zcash possible". The coin fell 34% in its first hour.
    Claude can't open x.com, so the bot now fetches the text of any linked X post (author,
    followers, time, likes/views, text) through fxtwitter's free API and hands it over. The
    rules now say a news match needs the news confirmed to be about the coin's exact
    subject, otherwise "none". Re-run: 12/100, no match.
  - Measured cost: ~$0.12 per checked coin (Opus 5, 3 web searches); 8–160 s per check.
- **Added Louis ($LOUIS, `0x7e84eee1…`) to the owner's winners:** a Meta-related news coin
  with a linked X post, ~$675K volume in its first hour, peaked ~$125-165K. Owner wants coins
  like this found around $50K. **It's on Robinhood Chain, not Solana**, so the scanner
  (Solana-only) could never have seen it. It's added for the narrative lesson: JOLLY was
  also Meta news the same day, during Meta Connect. Big-company event news, with a coin named
  exactly after the fresh thing announced, is the strongest news play. The exact post it
  linked couldn't be found (DexScreener lists no socials for it).
- **Added Gwojak ($gwojak, `BCKMZZth…`) to the owner's bad list: "a scam coin".** Alerted
  at ~$39K. Its only social was a two-word X reply ("gwojak") from the @wojakcto community
  account to a random user; the coin launched 2 minutes later to look endorsed. No site, no
  description, and ~1,100 holders nearly all at the same ~0.3% on only ~$40K volume (looks
  manufactured). The prompt now tells Claude this fake news play is not a CHONK/JOLLY-style
  real news coin.
- **Added Zop ($ZOP, `5WpdKV43…`) to the owner's winners.** Called by the bot at ~$58K, did 6x
  (~$350K). Owner: good tech, legit, creative, good volume, verified X, "the type of coins I'm
  looking forward to that succeed". A live app (zop.family): launch a Claude-powered AI
  trading agent that trades stonkfun coins and posts every trade to a public feed. Same class
  as SGO/HACKA/STOCKED: a creative, working product on a hot theme. It also feeds the
  winner-match flag.
- **New: "🎯 Looks like a past winner: $X" line on alerts** (owner's request: flag only the
  coins with a real chance of running like the owner's own winners, and rarely, so seeing it
  often means it's broken). The narrative check now also says which winner, if any, a coin
  closely matches and why, with instructions to answer "none" on roughly 9 in 10 coins or
  more. Only tickers actually in the winners list count. The hourly 💓 heartbeat now shows
  "winner matches: N of M alerts since start", so the rate is easy to watch.
  **Needs `ANTHROPIC_API_KEY`**, like the rest of the narrative check (still off). Until
  then the heartbeat says "off".
  - **Why not a stats-based match:** first tested a no-API version that compared each alert's
    market cap, age, 5-minute and 1-hour volume, and 5-minute price climb against the
    winners at their call time, on the bot's last 137 alerts (minute history from pump.fun's
    candle API). Alerts that looked like winners did no better than the rest (median peak
    1.4x either way). None of those numbers changed the odds of a 3x (~20% overall), since
    every alert already passed the same volume filters. What separated the winners was the
    narrative, so the match lives in the narrative check.
  - **Winners list grew** with the coins the owner had labeled but that weren't written in
    yet: Agripepe, NPCs ($NPC, `7GUnr7kr…`), POLAR (`3MPMS79f…`), Baryx ($BYX), plus
    **Jolly ($JOLLY, `B2udtJeS…`)**, today's news coin: named after Meta's new AI mascot,
    launched ~1 min after Mashable's post about it, linked the post, ~$360K volume in its
    first hour, called ~$27K and peaked ~$100K (owner caught a 3x). Second CHONK-style
    news play.
- **The bot now replies to its own alerts when a coin does 2x, 3x, 4x, …** (owner's
  request). It remembers each alert's market cap. Every ~10s loop it checks the called
  coins' current market cap and replies under the original alert the first time the coin
  reaches each new whole multiple, e.g. "🚀 $CHONK did 3x since the call — $50.0K → $150.0K
  in 42m". If a coin jumps from 2x to 4x between checks, only the 4x reply is posted. Dips and
  re-pumps don't repeat a level. Coins are followed for 72 hours
  (`MULTIPLE_TRACK_HOURS`) and survive restarts (saved in `scanner_state.json`).
  Alerts sent before this update aren't followed, because their message ids weren't saved.
- **Added Honky Chonk Beardonkadonk ($CHONK, `5pSEZw1i…`) to the owner's winners** in
  the narrative instructions. The bot alerted it early; owner: "really good", legit, a
  quick in-and-out scalp. A news coin named after a bear from a National Park Service
  post (via @Interior), launched ~8 min after the post and linked straight to it. It
  did ~$520K volume in its first hour and reached ~$150K market cap. Pattern: a fresh
  official or viral post, the coin named exactly after it, the post linked, and strong
  early volume. That makes a good scalp, not a hold.
- **Curve coins allowed again** (owner's call, after liking Baryx `GNAgBwuw…pump`: still on
  its pump.fun curve, 463 holders, biggest wallet 4%, 1.8% launch bundle). Curve coins
  still need 75+ holders and no wallet at 15%+; FOMO will show "pre-bonded" on them.
- **Minimum holders lowered to 75** (owner's pick; was 200). The other FOMO-warning rules
  stay: no alerts on bonding-curve coins, no wallet at 15%+.

## 2026-09-23

- **No coins that FOMO would warn about** (owner, after SLABS showed "Few holders",
  "Low liquidity: pre-bonded" and "Unverified token" on FOMO). Now:
  - **No alerts while a coin is still on its bonding curve** (FOMO flags every
    pre-bonded coin). Curve coins stay on the watchlist and get alerted once they
    graduate with ≥$10K liquidity — so pump.fun coins are now called after graduating
    (~$55–70K), not on the curve. All six "(early)" alerts since the last restart,
    SLABS included, were still on the curve.
  - **At least 200 holders** (FOMO doesn't publish its cutoff; SLABS had 73). Too few is
    "check again in a minute", not a permanent reject.
  - **No single wallet at 15%+** — FOMO's own published warning level.
  - FOMO's "Unverified token" (its manual approval) can't be checked from here.
  Live 4-min test: 0 alerts (none graduated with enough volume in that window).

- **Sharing a name with an older coin no longer blocks a coin** (owner: let it through
  if it has volume, is trending, the top 10 isn't crazy, and it isn't bundled enough to
  get nuked). Those conditions are exactly the existing volume/5-minute, top-10 and
  bundle filters, so a same-name coin now just has to pass them like any other; the
  card notes "shares its name with an older coin" (doesn't count as a warning).
  Prompted by "number go up" ($up), rejected twice over a small July coin with the
  same name before running to ~$300K.
- **Added "number go up" ($up, `J8xTWu6r…`) to the owner's winners** in the narrative
  instructions: classic NGU crypto meme, the one of ~20 same-name launches that held
  volume; curve $16K–56K, graduated ~$60K, ~$300K within minutes. Owner wanted it
  called before $90K. The bot **rejected it twice as a "copy of an older token"** (a
  July 16 "number go up" still has ~$13K liquidity), so it could never have been
  called. **Warning:** the website it lists (aktionary.com) is a wallet-drainer "airdrop,
  connect your wallet" page disguised with look-alike letters that slipped past the
  scam-phrase check; the example tells Claude to treat such sites as a red flag.

- **5-minute volume must show the coin still has room to run** (owner's request; the
  only filter change on top of the pre-Agripepe state). Besides the existing $15K
  minimum, the last 5 minutes must be ≥25% of market cap (a flat $15K meant nothing on
  a $170K coin) and at least the coin's average 5-minute pace over the past hour
  (1h volume ÷ 12), so fading coins are skipped. Checked on the winners' minute data:
  STOCKED and Agripepe pass early and mid-run; STOCKED after its peak and both coins
  once dead are blocked.

- **Started an owner-labeled "bad narrative" list** in the narrative check's
  instructions, alongside the winners list. First entry: The FomoPay
  (`4GjpLDMZ…pump`) — "terrible narrative", borrows the FOMO app's name with no
  product and only 1 holder on FOMO → pattern: name-jacking a known app/brand without
  substance. The owner is labeling coins to teach narrative taste; a FOMO-holders
  filter was considered and explicitly not wanted. Takes effect once an
  `ANTHROPIC_API_KEY` is set (the narrative check is still off).
- **Every alert now carries its photo** (owner: "I always want it to have a photo").
  3 of 71 alerts had arrived without one, all today, for three reasons: a logo host
  served a web page (fixed earlier by #31), the card outgrew Telegram's 1024-char
  photo-caption limit, and Telegram's servers couldn't download from the image host.
  `send()` now downloads the logo and uploads it itself (falls back to the URL), and
  trims long cards to fit the caption — footer note, then description, then flags —
  continuing in a reply under the photo only if it's still too long. Filters are
  untouched. A labeled "TEST ALERT" sample (CHROME) was posted to the group to confirm.

- **Reverted to the pre-Agripepe scanner (owner's call).** `scanner_v4 (1).py` is
  restored byte-for-byte to commit `566a7bd` (the state when the owner sent the
  Agripepe address), which keeps the DexScreener-logo change (#31). Undone from #32:
  HIGH RISK labels instead of rejecting heavy bundles, alert-first/narrative-after,
  the young-coin 5-minute volume rule, and bonding-curve bundle tracing. The bundle
  filter rejects again at ≥30% bought or ≥10% still held. The #33 rug guards (built
  on #32) were not merged. The entries below describing #32 are kept as history.

- **Faster alerts, prompted by Agripepe** (`AyYcWNth…pump`): launched 18:24:55,
  filled its pump.fun curve in 8s, ~$48K at 18:25, $99K at 18:26, peaked $539K at
  18:51, now ~$3K. The bot alerted around $110–180K; the owner wanted ~$50K.
  - **Young coins no longer need "1h volume > market cap"** — impossible for a
    1-minute-old coin (Agripepe: $46K vol vs $48K cap). Under 10 min old, 5-minute
    volume must be ≥30% of market cap instead.
  - **Alert first, narrative after (owner's choice).** The alert goes out as soon as
    the safety checks finish, showing "Narrative: checking…"; the Claude score is
    edited into the same message when it arrives (or posted as a reply if the photo
    caption is too long). A weak narrative is marked ❌ instead of blocking the alert.
  - **Heavy launch bundles are flagged, not blocked (owner's choice).** Agripepe had
    80.3% bought by 9 wallets in its launch block and still ran 10x, then died. Coins
    with ≥30% bought or ≥10% still held now get a "🚨 HIGH RISK … fast flip only" line
    under the name instead of being rejected.
  - **Bundle check traces pump.fun launches through the bonding-curve account**, whose
    history is only the launch era — so it works on busy coins that used to fail with
    "too many trades" (Agripepe: now measured in ~5s).

- **Alert logos prefer DexScreener's copy.** Order: the coin's DexScreener profile
  image → DexScreener's own logo store → the launch-metadata logo via a Pinata IPFS
  gateway. Each is checked to really return an image first; PFP's alert lost its logo
  because ipfs.io served Telegram a web page instead of the picture.

- **Catching coins earlier.** Three changes, prompted by STOCKED being called late:
  - **Fixed: pump.fun coins were invisible until they graduated.** Bonding-curve pairs
    (pump.fun, Meteora DBC, Bags…) report no "liquidity" on DexScreener, so
    `MIN_LIQUIDITY` silently blocked every one of them until it moved to a normal pool —
    usually after most of the early run. The liquidity rule is now skipped on bonding
    curves (the dev can't pull curve liquidity anyway).
  - **New launch sources.** Besides the DexScreener paid-profile feed, the bot now
    watches every new pump.fun coin the second it's created (PumpPortal's free
    real-time stream; needs `websocket-client`) plus GeckoTerminal's new-pools feed
    (all launchpads, but lags ~1–7 min). Watched coins are re-checked in bulk every
    loop (30 per DexScreener call) and dropped if still under $7K after 5 min. Coins
    found this way read their X/website from launch metadata, and must have at least
    one (`REQUIRE_SOCIALS_FOR_EARLY`). Cards say which feed found the coin.
  - **Coins are fully checked in parallel** (4 at a time) instead of one by one, so a
    slow bundle/narrative check on one coin no longer delays the rest. A full scan pass
    now takes ~1s instead of minutes.
  Live 5-min test (sending disabled): early pump.fun coins reached full checks within
  minutes; two were correctly rejected by the bundle filter (36% / 53% bought at
  launch). ~37 DexScreener calls/min (limit 300).
- **Fixed two RugCheck handling bugs found along the way:** the coin's *creator* was
  being excluded from the top-10 and bundle counts (it's labeled in the same list as
  pools), and RugCheck's "single holder" danger fired on young bonding-curve coins
  because the curve itself holds 50%+ — now ignored when the biggest holder is a pool.
- **Stopped penalizing coins for having an X account.** "Not verified (no X API key)"
  counted as a warning, so a coin with X + a JS-only site got rejected while a coin
  with no socials passed. Our missing key no longer counts against the coin.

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
