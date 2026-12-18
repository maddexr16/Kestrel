import base64
import html
import json
import os
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

try:  # optional: only needed for the narrative/tech check
    import anthropic
except ImportError:
    anthropic = None
try:  # optional: only needed for the real-time pump.fun launch stream
    import websocket
except ImportError:
    websocket = None

# Coin names can contain characters the Windows log file can't store (e.g. the
# fancy "𝕏" in "C𝕏"). Without this, printing one raised an error that made the
# bot abandon the rest of that batch of coins. Now they print as "?" instead.
sys.stdout.reconfigure(errors="replace")
sys.stderr.reconfigure(errors="replace")

# ====== EDIT THESE ======
def _load_dotenv(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    """Read KEY=value lines from a local .env (never committed) into os.environ."""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip().strip('"')
                if v:
                    os.environ.setdefault(k.strip(), v)
    except FileNotFoundError:
        pass


_load_dotenv()

# Best practice: set these as environment variables instead of typing them here.
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "")
# Optional: X (Twitter) API bearer token. Without it the bot can only check
# that the Twitter link is a real profile link, not what the account looks like,
# and the narrative check below won't have real tweet text to read.
X_BEARER_TOKEN = os.environ.get("X_BEARER_TOKEN", "")
# Required for narrative scoring: your own Anthropic API key from
# console.anthropic.com. Without it, narrative scoring is skipped entirely
# (tokens pass through without a narrative check, they're never rejected for
# lacking one) so the bot still runs, just without that filter.
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5")
# ========================

# ---- Market filters ----
MIN_LIQUIDITY = 10000      # minimum $ liquidity
MIN_MCAP = 20000           # minimum market cap in $
MAX_MCAP = 180000          # maximum market cap in $
MIN_HOUR_VOLUME = 10000    # minimum $ volume in the last hour
MIN_HOUR_BUYS = 20         # minimum buys in the last hour (lowered from 50 -- a
                           # token caught early won't have accumulated 50 buys yet)
MAX_VOL_TO_MCAP = 8        # 1h volume above 8x market cap looks like wash trading
MAX_AGE_MINUTES = 60       # lowered from 180 -- being early is the point
MAX_TOP10_PERCENT = 50     # reject if top 10 holders own more than this %
                           # (pools/bonding curves are excluded from this count)
# ---- Nothing FOMO would warn about (owner, 2026-09-23) ----
# FOMO shows "Low liquidity: this token is pre-bonded" on every coin still on its
# bonding curve, "Few holders" on thin coins (SLABS: 73 holders), and warns when
# one wallet holds 15%+ (FOMO's own published rule). Its "Unverified token"
# label is FOMO's manual approval and can't be checked from here.
ALERT_ON_BONDING_CURVE = True   # owner: allow curve coins (BYX: 463 holders, 4% top wallet) -- FOMO shows "pre-bonded" on these
MIN_HOLDERS = 75           # owner's pick; FOMO doesn't publish its "few holders" cutoff
MAX_SINGLE_HOLDER_PCT = 15 # reject if one real (non-pool) wallet owns this much
LP_UNLOCKED_RETRY_MIN = 15 # RugCheck "LP Unlocked": recheck every minute, reject if still there after this
CHECK_EVERY = 10           # seconds between checks

# ---- Early discovery ----
# Besides DexScreener's "new profiles" feed (which only lists a coin once its
# dev pays for a profile, often minutes after launch), the bot watches brand-new
# launches and re-checks all of them in bulk every loop; the moment one crosses
# the market filters it gets the full checks. Launch sources:
#  - PumpPortal's free real-time stream: every pump.fun coin the second it's
#    created (needs the websocket-client package).
#  - GeckoTerminal's new-pools feed: all launchpads, but it can lag ~1-7 min.
PUMPPORTAL_WS = "wss://pumpportal.fun/api/data"
COMMON_QUOTE_MINTS = {"So11111111111111111111111111111111111111112",   # SOL
                      "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
                      "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}  # USDT
NEW_POOL_PAGES = 2         # GeckoTerminal pages per loop (~20 launches each; it 429s past a few)
WATCH_DROP_AFTER_MIN = 5    # stop watching a coin still under WATCH_MIN_MCAP after this
WATCH_MIN_MCAP = 7000       # (pump.fun coins start around $4-5K)
CHECK_WORKERS = 4           # coins fully checked at the same time
REQUIRE_SOCIALS_FOR_EARLY = True  # early-feed coins need an X or website in
                                  # their launch metadata (cuts pure junk)
# Bonding-curve pairs (pump.fun etc.) report no "liquidity" -- the curve itself
# is the liquidity and the dev can't pull it -- so MIN_LIQUIDITY is skipped there.
BONDING_CURVE_DEXES = {"pumpfun", "meteoradbc", "bags", "raydiumlaunchlab", "launchlab", "moonshot", "boop"}

# ---- Uptime alerts ----
# A "still running" ping every HEARTBEAT_MINUTES (0 disables it), plus a
# start message that flags how long the bot was down for, and a best-effort
# stop message on a clean shutdown (Ctrl+C). The gap detection survives
# crashes/reboots/sleep because it's based on a timestamp file, not memory.
HEARTBEAT_MINUTES = 60
# Multiple alerts: after the bot calls a coin, it replies to that alert each
# time the market cap reaches a new whole multiple of the called market cap
# (2x, 3x, 4x, ...). Checked every loop with the other DexScreener lookups;
# a spike that starts and ends between two checks (~10s) can be missed.
MULTIPLE_TRACK_HOURS = 72  # stop watching a called coin after this long
HEARTBEAT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heartbeat.json")

# ---- Early / 5-minute filters ----
# These are what actually make the bot "early" -- they look at the last 5
# minutes of trading instead of waiting for an hour of history to build up.
MIN_5M_VOLUME = 15000       # minimum $ volume in the last 5 minutes
MIN_5M_BUYS = 15           # minimum buys in the last 5 minutes
# "Still has room to run" (owner, 2026-09-23): a flat $15K means nothing on a
# $170K coin, so the last 5 minutes must also be busy relative to the coin's
# size, and at least as busy as its average 5 minutes over the past hour
# (i.e. not fading). Checked on the winners: STOCKED and Agripepe pass early
# and mid-run; STOCKED after its peak and both coins once dead are blocked.
MIN_5M_VOL_TO_MCAP = 0.25  # 5m volume must be >= 25% of market cap
REQUIRE_5M_ABOVE_HOURLY_PACE = True  # 5m volume >= (1h volume / 12)

# ---- Launch-bundle filter ----
# Looks at who bought in the coin's very first blocks. Being bundled at launch
# is NOT a reject on its own -- plenty of bundled coins still run. What gets a
# coin rejected is the bundle wallets STILL holding a big chunk of supply,
# i.e. a dump waiting to happen. A bundle that's already spread out is only
# shown as a warning on the card.
# Put your Helius endpoint (with its api-key) in SOLANA_RPC_URL in .env. The free public RPC
# (https://api.mainnet-beta.solana.com) also works but rate-limits so hard the
# check usually times out. Override with the SOLANA_RPC_URL env var.
SOLANA_RPC_URL = os.environ.get(
    "SOLANA_RPC_URL",
    "https://api.mainnet-beta.solana.com")
PUBLIC_RPC = "api.mainnet-beta.solana.com" in SOLANA_RPC_URL
BUNDLE_LAUNCH_SLOTS = 2         # "launch" = the first 2 blocks the coin traded in
BUNDLE_MAX_HELD_PCT = 10        # reject if launch wallets still hold >= this % of supply
BUNDLE_MAX_BOUGHT_PCT = 30      # reject if launch wallets bought >= this %, even if sold
BUNDLE_WARN_PCT = 10            # show a warning if launch wallets bought >= this %
# Calibrated 2026-09-23: winners HACKA/SHIELD/SGO had 0-3% launch bundles;
# BOB (21% bought, 12.5% still held) dumped -90% within the hour.
BUNDLE_MAX_PAGES = 50           # give up past 50k txns (~0.2s per 1k, so ~10s worst case)
BUNDLE_TIME_BUDGET = 60         # seconds; if it can't finish, flag it, don't reject

# ---- Linked-wallet filter (what Bubblemaps shows) ----
# The launch-bundle check only sees the first 2 blocks. Bundlers also buy
# later from wallets they funded beforehand, so this looks at who funded the
# top holders AT ALERT TIME. A holder counts as "linked" if its first SOL came
# from (a) a throwaway wallet with only a handful of txns ever (a one-shot hop),
# (b) the same small wallet that funded another top holder, or (c) the exact
# same odd amount as another top holder. Busy funders (1000+ txns) are never
# used to link wallets: exchange hot wallets (Binance 5tzFkiKs..., etc.) fund
# thousands of unrelated buyers, and there's no free way to tell them apart
# from a busy bundler wallet. Found on 4U6n3SPm (sent 2026-09-28, dumped in 10
# minutes; Bubblemaps showed it clustered): at +3 min all top 20 holders were
# funded by 1-4-txn hop wallets (33% of supply), 4 of them with exactly
# 0.00089088 SOL. 10 other live coins: 0-9%.
LINKED_TOP_HOLDERS = 20         # how many top holders to trace
LINKED_MAX_PCT = 15             # reject if linked holders hold >= this % of supply
LINKED_WARN_PCT = 5             # show a warning at >= this %
LINKED_HOP_MAX_TXNS = 5         # a funder with <= this many txns ever is a throwaway hop
LINKED_OLD_WALLET_TXNS = 1000   # holders with this many txns are established traders; skipped
LINKED_TIME_BUDGET = 45         # seconds (~15-30 used on live coins); if it can't finish, flag it, don't reject

# ---- Narrative filter (needs ANTHROPIC_API_KEY) ----
# Claude reads the description, website text, every link, the logo, GitHub
# stats (if linked), and can web-search whether the theme is trending or the
# product is real. It's tuned on the owner's winners (SGO, HACKA, SHIELD,
# STOCKED) -- see NARRATIVE_SYSTEM below. Costs roughly $0.10-0.25 per coin on
# Opus 5; it only runs on coins that already passed every other filter.
NARRATIVE_MIN_SCORE = 50   # 0-100; reject below this (most junk scores <50)
NARRATIVE_EFFORT = "medium"  # low | medium | high -- more = deeper but slower/pricier
NARRATIVE_MAX_SEARCHES = 3   # web searches per coin
NARRATIVE_SITE_CHARS = 4000  # how much website text Claude gets to read
NARRATIVE_MAX_TWEETS = 5   # how many recent tweets to read, if the X API is set
# Live trends: every narrative check also gets a short "what's hot right now"
# list, so Claude can tell if a coin rides today's story instead of judging
# only from the past winners/losers. All sources are free and need no key
# (Google Trends US searches, GeckoTerminal's trending Solana pools, CoinGecko
# trending, and the bot's own calls that are running). Fetched at most once
# per TREND_REFRESH_MIN; if a source is down it's just left out.
TREND_REFRESH_MIN = 15
TREND_ITEMS = 10           # how many entries to take from each source
# The bot's own calls only count as "running" once they're real winners
# (owner, 2026-10-05): RUNNER_MIN_MULTIPLE+ since the call and not on the
# owner's losers list.
RUNNER_MIN_MULTIPLE = 10

# ---- Social / legitimacy filters ----
# Socials are optional -- a token with no website/Twitter at all is not rejected
# for that alone (plenty of legit early runners don't have one yet). But if a
# token *does* have a website or Twitter link, it still has to hold up: no
# squatting on a handle/domain another token already used, no copycat name,
# no scam phrases, no placeholder site, account not suspended/protected, etc.
MAX_SOFT_FLAGS = 2         # reject if a token collects more than this many warnings
MIN_TWEETS = 3             # (X API only) account must have at least this many posts

# ---- Quick-link row ----
# Telegram-bot deep links (GMGN/Axiom/BullX/Maestro/Trojan/Banana/Sigma/Covert/
# Blocksmith etc.) need YOUR OWN referral start-payload to be worth including,
# so they're left blank here on purpose rather than pointing at someone else's
# default bot. Fill in the ones you use, e.g.:
#   "Trojan": "https://t.me/paris_trojanbot?start=r-YOURCODE-{mint}"
# Leave a value blank ("") to skip that button.
TRADE_BOT_LINKS = {
    "Trojan": "",
    "BullX": "",
    "Maestro": "",
    "Banana": "",
    "Axiom": "",
}

UA = {"User-Agent": "Mozilla/5.0 (compatible; ScannerBot/1.0)"}
TWITTER_HOSTS = {"twitter.com", "x.com", "mobile.twitter.com"}
NON_SITE_HOSTS = {
    "t.me", "telegram.me", "discord.gg", "discord.com", "pump.fun",
    "dexscreener.com", "solscan.io", "github.com", "youtube.com",
    "tiktok.com", "instagram.com", "facebook.com", "reddit.com",
} | TWITTER_HOSTS
RESERVED_HANDLES = {"i", "home", "search", "intent", "share", "hashtag", "explore", "settings"}
SCAM_PHRASES = [
    "guaranteed profit", "guaranteed returns", "guaranteed 100x", "double your",
    "send sol", "seed phrase", "private key", "connect wallet to claim",
    "claim your airdrop", "presale", "next 100x", "next 1000x",
]
PLACEHOLDER_PHRASES = [
    "lorem ipsum", "domain for sale", "buy this domain", "domain is parked", "parked free",
]

seen = set()        # tokens already sent to you
rejected = set()    # tokens that failed a check (not rechecked)
# seen/rejected are saved to disk so a restart doesn't re-send (or re-pay to
# re-check) coins it already handled. Entries expire after a day -- by then a
# coin is far past MAX_AGE_MINUTES and could never pass again anyway.
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scanner_state.json")
STATE_KEEP_HOURS = 24
_state_times = {}   # mint -> when it was first added to seen/rejected
attempts = {}       # temporary failures per token (rejected after 3)
handle_owner = {}   # twitter handle -> token that used it first
site_owner = {}     # website host -> token that used it first
high_since_seen = {}  # mint -> highest USD price this bot has personally observed
watch = {}          # mint -> when the new-launch feed first showed it
early_no_socials = set()  # early-feed coins with no X/website in their metadata
in_flight = set()   # coins currently being fully checked by a worker
retry_at = {}       # mint -> don't recheck before this time (e.g. too few holders yet)
lp_unlocked_since = {}  # mint -> when RugCheck first said "LP Unlocked" for it
called = {}         # mint -> {mcap, msg_id, symbol, at, best}: alerts to follow for 2x/3x/...
alert_counts = {"sent": 0, "winner": 0}  # since start, shown in the hourly heartbeat


CAPTION_LIMIT = 1024  # Telegram's max photo caption (visible characters)


def tg_len(text):
    """Caption length the way Telegram counts it: visible text, UTF-16 units."""
    visible = html.unescape(re.sub(r"<[^>]+>", "", text))
    return len(visible.encode("utf-16-le")) // 2


def fit_caption(text):
    """Makes the card fit a photo caption. Drops the least important parts
    first (footer note, description, warning flags); if it's still too long,
    splits it at a line break and returns the remainder for a reply.
    Returns (caption, rest_or_None)."""
    if tg_len(text) <= CAPTION_LIMIT:
        return text, None
    trims = [
        r"\n\n<i>[^\n]*</i>$",                     # footer note at the very end
        r"\n<i>[^\n]*</i>(?=\n\n<b>Stats</b>)",      # description under the title
        r"\n<b>Flags</b>(?:\n⚠️[^\n]*)+",            # warning flags block
    ]
    for pattern in trims:
        text = re.sub(pattern, "", text, count=1)
        if tg_len(text) <= CAPTION_LIMIT:
            return text, None
    lines, caption = text.split("\n"), []
    while lines and tg_len("\n".join(caption + [lines[0]])) <= CAPTION_LIMIT:
        caption.append(lines.pop(0))
    return "\n".join(caption), "\n".join(lines).strip() or None


def download_image(url):
    """(bytes, mime) for an image URL, or None. The bot uploads the logo
    itself instead of handing Telegram a link -- Telegram's servers sometimes
    can't fetch from the image host ("failed to get HTTP URL content")."""
    try:
        r = requests.get(url, headers=UA, timeout=10)
    except Exception:
        return None
    mime = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if r.status_code != 200 or not mime.startswith("image/") or len(r.content) > 9_000_000:
        return None
    return r.content, mime


def _telegram(method, **kw):
    try:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}", timeout=20, **kw)
    except Exception as e:
        print(f"{method} request failed:", e)
        return None
    if r.status_code == 200 and r.json().get("ok"):
        return r.json()["result"]
    print(f"{method} did not confirm delivery:", r.status_code, "-", r.text[:300])
    return None


def send(text, photo_url=None):
    """Sends an alert. With a logo, it's always a photo: the bot downloads the
    image and uploads it (falling back to letting Telegram fetch the URL),
    with the card as the caption -- trimmed to fit, or continued in a reply
    right under the photo if it's too long.
    Returns the alert's message id only if Telegram actually confirmed
    delivery (None otherwise) -- callers should not assume a call to this
    function means the message landed."""
    if photo_url:
        caption, rest = fit_caption(text)
        base = {"chat_id": CHAT_ID, "caption": caption, "parse_mode": "HTML"}
        img = download_image(photo_url)
        msg = None
        if img:
            ext = img[1].split("/")[-1].replace("jpeg", "jpg")
            msg = _telegram("sendPhoto", data=base, files={"photo": (f"logo.{ext}", img[0], img[1])})
        if msg is None:  # upload failed (odd format?) -> let Telegram fetch it
            msg = _telegram("sendPhoto", json=dict(base, photo=photo_url))
        if msg is not None:
            if rest:
                _telegram("sendMessage", json={
                    "chat_id": CHAT_ID, "text": rest, "parse_mode": "HTML",
                    "reply_to_message_id": msg["message_id"], "disable_web_page_preview": True})
            return msg["message_id"]
        # No photo possible -> never drop the alert, send it as text.
    msg = _telegram("sendMessage", json={
        "chat_id": CHAT_ID, "text": text, "parse_mode": "HTML",
        "disable_web_page_preview": True})
    return msg["message_id"] if msg else None


def check_multiples():
    """Replies to a called coin's alert when its market cap reaches a new
    whole multiple of the market cap it was called at. If it jumps several
    levels between checks (2x -> 4x), only the highest one is posted."""
    now = time.time()
    for mint in [m for m, c in list(called.items()) if now - c["at"] > MULTIPLE_TRACK_HOURS * 3600]:
        called.pop(mint, None)
    if not called:
        return
    for mint, p in fetch_pairs_batch(list(called)).items():
        c = called.get(mint)
        mcap = p.get("marketCap") or 0
        if not c or not c["mcap"] or not mcap:
            continue
        multiple = int(mcap // c["mcap"])
        if multiple < 2 or multiple <= c["best"]:
            continue
        text = (f"🚀 <b>${html.escape(c['symbol'])}</b> did <b>{multiple}x</b> since the call\n"
                f"${fmt_num(c['mcap'])} → ${fmt_num(mcap)} in {fmt_duration(now - c['at'])}")
        msg = _telegram("sendMessage", json={
            "chat_id": CHAT_ID, "text": text, "parse_mode": "HTML",
            "reply_to_message_id": c["msg_id"], "allow_sending_without_reply": True,
            "disable_web_page_preview": True})
        if msg:
            c["best"] = multiple
            print(f"Multiple: {c['symbol']} {multiple}x ({mint})")


# ---------------------------------------------------------------- security
def security_check(mint):
    """Ask RugCheck about the token.
    Returns (True, info) if it passes, (False, reason) if it fails,
    or (None, reason) if the check could not run."""
    try:
        r = requests.get(
            f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15
        )
    except Exception:
        r = None
    if r is None or r.status_code >= 500:
        # RugCheck itself is down (10-18: its domain stopped resolving and
        # every coin sat in "RugCheck error") -- build the same report from
        # the chain meanwhile. Back to RugCheck as soon as it answers again.
        d = chain_report(mint)
        if d is None:
            return None, "RugCheck down, on-chain check failed"
    elif r.status_code != 200:
        return None, "RugCheck unavailable"
    else:
        try:
            d = r.json()
        except Exception:
            return None, "RugCheck error"

    if d.get("mintAuthority"):
        return False, "mint authority not revoked"
    if d.get("freezeAuthority"):
        return False, "freeze authority not revoked"

    # Liquidity pools / bonding curves show up as "holders" too -- counting
    # them made fresh coins look 100%+ concentrated. Leave them out.
    pools = pool_accounts(d)
    all_holders = d.get("topHolders") or []
    holders = [h for h in all_holders
               if h.get("owner") not in pools and h.get("address") not in pools]
    biggest_is_pool = bool(all_holders) and (all_holders[0].get("owner") in pools
                                             or all_holders[0].get("address") in pools)

    warnings = 0
    lp_unlocked = False
    for risk in d.get("risks") or []:
        level = risk.get("level")
        name = str(risk.get("name"))
        # On a young bonding-curve coin the curve itself holds 50%+ of supply,
        # which RugCheck reports as a "single holder". Our own top-10 check
        # below measures real holders with pools removed, so skip those.
        if biggest_is_pool and name in ("Single holder ownership", "High holder concentration"):
            continue
        # Shows up around graduation and often clears minutes later (El Gato,
        # 10-16: flagged as it graduated, clean since, ran to ~$650K). It was
        # a third of all rejections, so recheck instead -- see LP_UNLOCKED_RETRY_MIN.
        if level == "danger" and name == "Large Amount of LP Unlocked":
            lp_unlocked = True
            continue
        if level == "danger":
            return False, "RugCheck danger: " + name
        if level == "warn":
            warnings += 1

    top10 = sum(h.get("pct", 0) for h in holders[:10])
    if top10 > MAX_TOP10_PERCENT:
        return False, f"top 10 holders own {top10:.0f}%"
    if holders and holders[0].get("pct", 0) >= MAX_SINGLE_HOLDER_PCT:
        return False, f"one wallet owns {holders[0]['pct']:.0f}%"
    total_holders = d.get("totalHolders") or 0
    if total_holders < MIN_HOLDERS:
        # not permanent: holder counts grow, so recheck instead of rejecting
        return None, f"only {total_holders} holders (need {MIN_HOLDERS})"
    if lp_unlocked:
        first = lp_unlocked_since.setdefault(mint, time.time())
        if time.time() - first >= LP_UNLOCKED_RETRY_MIN * 60:
            return False, "RugCheck danger: Large Amount of LP Unlocked"
        return None, "RugCheck: Large Amount of LP Unlocked (rechecking)"

    return True,{"top10": top10, "warnings": warnings, "report": d}


def chain_report(mint):
    """A RugCheck-shaped report built from our own RPC + DexScreener, used only
    while RugCheck is down. Covers authorities, holders and Token-2022 traps;
    RugCheck's own risk flags (LP unlocked, insiders, copycat...) aren't
    available. None if any part couldn't be fetched."""
    acct = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    info = ((((acct or {}).get("value") or {}).get("data") or {}).get("parsed") or {}).get("info")
    supply = int((info or {}).get("supply") or 0)
    if not supply:
        return None
    largest = rpc("getTokenLargestAccounts", [mint])
    accts = rpc("getTokenAccounts", {"mint": mint, "limit": 1000})
    if largest is None or accts is None:
        return None
    big = [a for a in largest.get("value") or [] if int(a.get("amount") or 0) > 0]
    owners = rpc("getMultipleAccounts", [[a["address"] for a in big], {"encoding": "jsonParsed"}])
    if big and owners is None:
        return None
    top = []
    for a, o in zip(big, (owners or {}).get("value") or []):
        owner = ((((o or {}).get("data") or {}).get("parsed") or {}).get("info") or {}).get("owner")
        top.append({"address": a["address"], "owner": owner, "pct": int(a["amount"]) / supply * 100})

    # The pool/bonding curve is the biggest "holder" -- its owner is the
    # DexScreener pair address. Without it every coin would look concentrated.
    try:
        pairs = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}",
                             timeout=10).json().get("pairs") or []
    except Exception:
        return None
    if not pairs:
        return None

    risks = []
    for ext in info.get("extensions") or []:
        kind, state = ext.get("extension"), ext.get("state") or {}
        fee = any((state.get(k) or {}).get("transferFeeBasisPoints")
                  for k in ("olderTransferFee", "newerTransferFee"))
        if ((kind == "permanentDelegate" and state.get("delegate"))
                or (kind == "transferHook" and state.get("programId"))
                or (kind == "transferFeeConfig" and fee)
                or (kind == "defaultAccountState" and state.get("accountState") == "frozen")
                or kind == "nonTransferable"):
            risks.append({"level": "danger", "name": f"Token-2022 {kind}"})

    return {
        "source": "chain",
        "mintAuthority": info.get("mintAuthority"),
        "freezeAuthority": info.get("freezeAuthority"),
        "token": {"supply": supply, "decimals": info.get("decimals") or 0},
        "topHolders": top,
        "totalHolders": sum(1 for t in accts.get("token_accounts") or [] if int(t.get("amount") or 0) > 0),
        "markets": [{"pubkey": p["pairAddress"]} for p in pairs if p.get("pairAddress")],
        "risks": risks,
    }


def pool_accounts(report):
    """Addresses in a RugCheck report that belong to pools/AMMs/bonding
    curves/lockers rather than real holders. The creator is labeled in the
    same list but is very much a real holder, so it's kept."""
    pools = {addr for addr, acct in (report.get("knownAccounts") or {}).items()
             if (acct or {}).get("type") != "CREATOR"}
    for m in report.get("markets") or []:
        pools.add(m.get("pubkey"))
        for side in ("liquidityAAccount", "liquidityBAccount"):
            acct = m.get(side) or {}
            pools.add(acct.get("owner"))
            pools.add(acct.get("pubkey"))
    pools.discard(None)
    return pools


def rpc(method, params):
    """One Solana JSON-RPC call with a few backoff retries (the free public
    endpoint rate-limits hard). Returns the result, or None on failure."""
    for i in range(5):
        try:
            j = requests.post(SOLANA_RPC_URL, json={
                "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
            }, timeout=20).json()
        except Exception:
            time.sleep(1.5 * (i + 1))
            continue
        err = j.get("error")
        if err:
            if err.get("code") == 429:  # rate-limited: back off and retry
                time.sleep(1.5 * (i + 1))
                continue
            return None  # a real error won't fix itself on retry
        return j.get("result")
    return None


def launch_bundle_check(mint, report):
    """Who bought in the coin's first BUNDLE_LAUNCH_SLOTS blocks, and how much
    of it they still hold.
    (True, info) passes (info may carry a warning), (False, reason) rejects,
    (None, reason) means it couldn't be measured -- the coin is NOT rejected
    for that, the card just says the bundle check didn't finish."""
    deadline = time.time() + BUNDLE_TIME_BUDGET
    token = report.get("token") or {}
    supply = (token.get("supply") or 0) / 10 ** (token.get("decimals") or 0)
    if not supply:
        return None, "no supply info"
    pools = pool_accounts(report)

    # Signatures come newest-first; page back to the very first one.
    sigs, before = [], None
    for _ in range(BUNDLE_MAX_PAGES):
        params = {"limit": 1000}
        if before:
            params["before"] = before
        page = rpc("getSignaturesForAddress", [mint, params])
        if page is None:
            return None, "Solana RPC unavailable"
        if time.time() > deadline:
            return None, "bundle check timed out"
        sigs += page
        if len(page) < 1000:
            break
        before = page[-1]["signature"]
    else:
        return None, "too many trades to trace launch"
    if not sigs:
        return None, "no trades found"

    first_slot = min(s["slot"] for s in sigs)
    launch = [s for s in sigs
              if s["slot"] < first_slot + BUNDLE_LAUNCH_SLOTS and not s.get("err")]

    bought = {}
    for s in launch[:60]:
        if time.time() > deadline:
            return None, "bundle check timed out"
        tx = rpc("getTransaction", [s["signature"], {
            "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
        time.sleep(0.4 if PUBLIC_RPC else 0.05)  # public RPC 429s after ~10 quick calls
        if not tx:
            continue
        meta = tx.get("meta") or {}
        def balances(key):
            return {b["owner"]: float(b["uiTokenAmount"]["uiAmount"] or 0)
                    for b in meta.get(key) or [] if b.get("mint") == mint}
        pre, post = balances("preTokenBalances"), balances("postTokenBalances")
        delta = {o: post.get(o, 0) - pre.get(o, 0) for o in set(pre) | set(post)}
        # A buy means tokens flowed OUT of a pool/curve in the same tx. Freshly
        # minted supply or the dev adding liquidity has no outflow -> not a buy.
        if not any(v < 0 for v in delta.values()):
            continue
        for owner, v in delta.items():
            if v > 0 and owner not in pools:
                bought[owner] = bought.get(owner, 0) + v

    bought_pct = sum(bought.values()) / supply * 100
    held = {h["owner"]: h.get("pct", 0) for h in report.get("topHolders") or []}
    held_pct = sum(held.get(o, 0) for o in bought)
    info = {"wallets": len(bought), "bought_pct": bought_pct, "held_pct": held_pct,
            "buyers": {o: v / supply * 100 for o, v in bought.items()}}

    if held_pct >= BUNDLE_MAX_HELD_PCT:
        return False, (f"launch bundle: {len(bought)} wallets bought {bought_pct:.0f}% "
                       f"at launch and still hold {held_pct:.0f}%")
    if bought_pct >= BUNDLE_MAX_BOUGHT_PCT:
        return False, f"launch bundle: {len(bought)} wallets bought {bought_pct:.0f}% at launch"
    return True, info


def first_funding(wallet):
    """(funder, lamports) of the SOL transfer that created/funded `wallet`,
    ("old", None) if it has too much history to be a fresh wallet, or
    (None, None) if it can't be told."""
    sigs = rpc("getSignaturesForAddress", [wallet, {"limit": LINKED_OLD_WALLET_TXNS}])
    if not sigs:
        return None, None
    if len(sigs) >= LINKED_OLD_WALLET_TXNS:
        return "old", None
    tx = rpc("getTransaction", [sigs[-1]["signature"], {
        "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
    if not tx:
        return None, None
    inner = [i for x in (tx.get("meta") or {}).get("innerInstructions") or [] for i in x["instructions"]]
    for ins in tx["transaction"]["message"]["instructions"] + inner:
        p = ins.get("parsed")
        if ins.get("program") != "system" or not isinstance(p, dict):
            continue
        info = p.get("info") or {}
        if wallet in (info.get("destination"), info.get("newAccount")):
            return info.get("source"), info.get("lamports")
    return None, None


def token_sender(token_account):
    """Who signed the transaction that first put this coin in a holder's
    token account: the holder itself for a normal buy, someone else when the
    tokens were bought for it or sent to it. None if it can't be told."""
    if not token_account:
        return None
    sigs = rpc("getSignaturesForAddress", [token_account, {"limit": 1000}])
    if not sigs:
        return None
    tx = rpc("getTransaction", [sigs[-1]["signature"], {
        "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
    if not tx:
        return None
    keys = tx["transaction"]["message"]["accountKeys"]
    return keys[0]["pubkey"] if isinstance(keys[0], dict) else keys[0]


def linked_wallet_check(mint, report, launch_buyers=()):
    """How much supply the top holders hold that were funded by throwaway hop
    wallets, a shared funder, or an identical odd amount, or that got their
    tokens from a launch wallet or another small wallet -- the clusters
    Bubblemaps draws. Same (True/False/None, info/reason) shape as
    launch_bundle_check."""
    deadline = time.time() + LINKED_TIME_BUDGET
    pools = pool_accounts(report)
    holders = [h for h in report.get("topHolders") or []
               if h.get("owner") and h["owner"] not in pools][:LINKED_TOP_HOLDERS]
    if not holders:
        return None, "no holder info"

    with ThreadPoolExecutor(6) as ex:
        funding = list(ex.map(lambda h: first_funding(h["owner"]), holders))
        senders = list(ex.map(lambda h: token_sender(h.get("address")), holders))
    if time.time() > deadline:
        return None, "linked-wallet check timed out"
    funders = {f for f, _ in funding if f and f != "old"}
    funders |= {s for h, s in zip(holders, senders) if s and s != h["owner"]}
    with ThreadPoolExecutor(6) as ex:
        txns = dict(zip(funders, ex.map(
            lambda f: len(rpc("getSignaturesForAddress", [f, {"limit": LINKED_OLD_WALLET_TXNS}]) or []),
            funders)))
    if time.time() > deadline:
        return None, "linked-wallet check timed out"

    by_funder, by_amount = {}, {}
    for h, (f, lam) in zip(holders, funding):
        if f and f != "old" and 0 < txns[f] < LINKED_OLD_WALLET_TXNS:
            by_funder.setdefault(f, []).append(h["owner"])
        # Round amounts (0.1 SOL steps) are too common to link wallets by.
        if lam and lam % 100_000_000:
            by_amount.setdefault(lam, []).append(h["owner"])
    linked = set()
    for group in list(by_funder.values()) + list(by_amount.values()):
        if len(group) > 1:
            linked.update(group)
    hops = {h["owner"] for h, (f, _) in zip(holders, funding)
            if f and f != "old" and 0 < txns[f] <= LINKED_HOP_MAX_TXNS}
    linked |= hops

    # Tokens a holder didn't buy itself: a launch wallet, or a small wallet
    # (not a busy relayer/service), paid for them or sent them over. Found on
    # PAYR (2R8L9V36, sent 2026-09-29, -80% in 15 min): the launch wallets
    # handed their tokens to fresh wallets, so the bundle check saw them
    # "still holding" only 4.5%, and the holders were aged 1000+-txn or
    # Binance-funded wallets the funding check can't link.
    fed = {h["owner"] for h, s in zip(holders, senders)
           if s and s != h["owner"]
           and (s in launch_buyers or 0 < txns.get(s, 0) < LINKED_OLD_WALLET_TXNS)}
    linked |= fed
    # Once the launch wallets are seen passing tokens on, the ones still
    # holding are part of the same cluster.
    if any(s in launch_buyers for s in senders):
        linked |= {h["owner"] for h in holders if h["owner"] in launch_buyers}

    pct = {h["owner"]: h.get("pct", 0) for h in holders}
    # Tokens the launch wallets moved to other wallets are still the bundle's,
    # so they count toward the bundle check's own "still hold" limit. PAYR:
    # 2.9% left in launch wallets + 7.6% handed to 3 fresh ones = 10.5%.
    handed = [h["owner"] for h, s in zip(holders, senders)
              if s in launch_buyers and s != h["owner"]]
    if handed:
        bundle_pct = sum(p for o, p in pct.items() if o in launch_buyers or o in handed)
        if bundle_pct >= BUNDLE_MAX_HELD_PCT:
            return False, (f"launch bundle handed tokens to {len(handed)} other wallets; "
                           f"bundle still holds {bundle_pct:.0f}% counting them")

    linked_pct = sum(pct[o] for o in linked)
    info = {"wallets": len(linked), "pct": linked_pct, "hops": len(hops), "fed": len(fed),
            "checked": len(holders)}
    if linked_pct >= LINKED_MAX_PCT:
        why = [f"{len(hops)} via throwaway wallets" if hops else "",
               f"{len(fed)} got their tokens from another wallet" if fed else ""]
        return False, (f"linked wallets: {len(linked)} of the top {len(holders)} holders "
                       f"({linked_pct:.0f}% of supply) share funding"
                       + "".join(", " + w for w in why if w))
    return True, info


def dex_paid_check(mint):
    """True/False/None (unknown) — checks DexScreener's own order history for
    an approved paid listing/ad, rather than guessing from unrelated fields."""
    try:
        r = requests.get(
            f"https://api.dexscreener.com/orders/v1/solana/{mint}", timeout=10
        )
        if r.status_code != 200:
            return None
        orders = r.json()
    except Exception:
        return None
    # DexScreener now wraps this as {"orders": [...], "boosts": [...]}; older
    # responses were a bare list.
    if isinstance(orders, dict):
        orders = orders.get("orders")
    if not isinstance(orders, list):
        return None
    return any(o.get("status") == "approved" for o in orders)


# ------------------------------------------------------------------ socials
def host_of(url):
    host = urlparse(url if "://" in url else "https://" + url).netloc.lower()
    return re.sub(r"^www\.", "", host)


def parse_handle(url):
    """Return the handle if url is a direct Twitter/X profile link, else None."""
    u = urlparse(url if "://" in url else "https://" + url)
    if host_of(url) not in TWITTER_HOSTS:
        return None
    parts = [x for x in u.path.split("/") if x]
    if len(parts) != 1:  # rejects /status/, /i/communities/, empty paths
        return None
    handle = parts[0]
    if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", handle) or handle.lower() in RESERVED_HANDLES:
        return None
    return handle


def parse_links(p, profile):
    """Returns (website, twitter_handle, problem)."""
    candidates = []
    info = p.get("info") or {}
    for w in info.get("websites") or []:
        candidates.append(("website", w.get("url")))
    for s in info.get("socials") or []:
        candidates.append((s.get("type") or "", s.get("url")))
    for l in (profile or {}).get("links") or []:
        candidates.append(((l.get("type") or l.get("label") or "").lower(), l.get("url")))

    website = None
    handle = None
    saw_twitter_link = False
    for kind, url in candidates:
        if not url:
            continue
        host = host_of(url)
        if kind == "twitter" or host in TWITTER_HOSTS:
            saw_twitter_link = True
            handle = handle or parse_handle(url)
        elif kind == "website" and host not in NON_SITE_HOSTS and website is None:
            website = url

    if handle:
        return website, handle, None
    if saw_twitter_link:
        return website, None, "Twitter link is a post/community, not a direct account link"
    return website, None, "no Twitter account link"


def check_website(url, handle):
    """(True, info) / (False, reason) / (None, reason if temporary)."""
    try:
        r = requests.get(url, headers=UA, timeout=10)
    except Exception:
        return None, "website did not load"
    if r.status_code >= 500:
        return None, f"website error {r.status_code}"
    if r.status_code in (403, 429):
        # Often a bot block or rate limit that clears (FTR, 10-14: 403 when
        # checked, loads fine later, ran to ~$1.7M) -- retried a few minutes apart.
        return None, f"website returned {r.status_code}"
    if r.status_code >= 400:
        return False, f"website returned {r.status_code}"
    if "html" not in r.headers.get("content-type", "").lower():
        return False, "website is not a web page"

    page = r.text[:300000].lower()
    for phrase in PLACEHOLDER_PHRASES:
        if phrase in page:
            return False, "placeholder website"
    for phrase in SCAM_PHRASES:
        if phrase in page:
            return False, f"website says '{phrase}'"

    visible = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S)
    visible = re.sub(r"<[^>]+>", " ", visible)
    visible = re.sub(r"\s+", " ", visible).strip()
    h = (handle or "").lower()
    # Same text in its original case, for the narrative check to read.
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", r.text[:300000], flags=re.S | re.I)
    text = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))).strip()
    return True, {
        "links_back": bool(h) and (f"twitter.com/{h}" in page or f"x.com/{h}" in page),
        "thin": len(visible) < 150,  # often just a JS-rendered site, so only a warning
        "text": text[:NARRATIVE_SITE_CHARS],
    }


def check_twitter(handle):
    """Uses the X API if a key is set. (True, info) / (False, reason) / (None, reason)."""
    if not X_BEARER_TOKEN:
        return None, "no X API key"
    try:
        r = requests.get(
            f"https://api.twitter.com/2/users/by/username/{handle}",
            params={"user.fields": "created_at,description,public_metrics,profile_image_url,protected"},
            headers={"Authorization": f"Bearer {X_BEARER_TOKEN}"},
            timeout=10,
        )
    except Exception:
        return None, "X API error"
    if r.status_code != 200:
        return None, f"X API {r.status_code}"

    d = r.json().get("data")
    if not d:
        return False, "Twitter account not found or suspended"
    if d.get("protected"):
        return False, "Twitter account is protected"
    m = d.get("public_metrics") or {}
    tweets = m.get("tweet_count", 0)
    if tweets < MIN_TWEETS:
        return False, f"Twitter account has only {tweets} posts"
    if "default_profile_images" in (d.get("profile_image_url") or ""):
        return False, "Twitter account has no profile picture"
    bio = (d.get("description") or "").lower()
    for phrase in SCAM_PHRASES:
        if phrase in bio:
            return False, f"Twitter bio says '{phrase}'"
    return True, {
        "id": d.get("id"),
        "bio": d.get("description") or "",
        "tweets": tweets,
        "followers": m.get("followers_count", 0),
    }


def linked_posts(links, limit=3):
    """Text of X posts the coin links to (news coins often link only the post
    they're named after). Claude can't open x.com itself, so without this it
    was guessing what the post said. Uses fxtwitter's free public API; posts it
    can't read are skipped."""
    out = []
    for url in links:
        m = re.search(r"(?:x|twitter)\.com/(\w+)/status/(\d+)", url)
        if not m or len(out) >= limit:
            continue
        try:
            t = requests.get(f"https://api.fxtwitter.com/{m.group(1)}/status/{m.group(2)}",
                             headers=UA, timeout=10).json().get("tweet") or {}
        except Exception:
            continue
        if not t.get("text") and not t.get("media"):
            continue
        a = t.get("author") or {}
        media = ", ".join(x.get("type", "") for x in ((t.get("media") or {}).get("all") or []))
        out.append(f"@{a.get('screen_name', '?')} ({a.get('followers', 0):,} followers), "
                   f"posted {t.get('created_at', '?')}, {t.get('likes', 0)} likes / {t.get('views') or 0} views"
                   + (f", attached: {media}" if media else "")
                   + f"\n  \"{(t.get('text') or '(no text)')[:600]}\"")
    return out


def fetch_recent_tweets(user_id, limit=NARRATIVE_MAX_TWEETS):
    """Returns a list of recent tweet texts for narrative scoring, or [] if
    unavailable. Best-effort -- never blocks a token on its own."""
    if not X_BEARER_TOKEN or not user_id:
        return []
    try:
        r = requests.get(
            f"https://api.twitter.com/2/users/{user_id}/tweets",
            params={"max_results": max(5, limit), "exclude": "retweets,replies"},
            headers={"Authorization": f"Bearer {X_BEARER_TOKEN}"},
            timeout=10,
        )
        if r.status_code != 200:
            return []
        return [t.get("text", "") for t in (r.json().get("data") or [])][:limit]
    except Exception:
        return []


NARRATIVE_SYSTEM = """You screen brand-new Solana memecoins (minutes old) for a Telegram alert bot.
Your one job: judge whether this coin has a narrative or product that crypto
traders will actually pile into -- the kind of thing people share, talk about
on X, and keep buying. Safety/rug checks are handled elsewhere; don't grade them.

Use web search (a few searches at most) to check what you can't tell from the
text alone:
- Is the theme riding something happening RIGHT NOW (news, a viral post, a
  trending meme, a big launch, an influencer moment)? Search the name/theme.
- If it claims a product or tech: does it look real and working (live app,
  docs, users, activity, GitHub), or is it vapor / a template site?
- Has this exact narrative already been done by an older, bigger coin?
  (An original beats the 5th copy.)

Each coin comes with a "Trending right now" list, fetched live: top US Google
searches (with a headline), the hottest Solana pools, CoinGecko's trending
coins, and the bot's own recent calls that are running. Use it to see if this
coin rides today's story or a meta that's working right now (e.g. an Agency
launchpad coin while Agency is running). A match helps; the list is a hint, not
proof, and a coin isn't marked down just because its theme isn't on it.

What has worked, based on the bot owner's own winners:
1. StonkGO ($SGO) -- called $80K, ran to $200K. Live product: a real-world
   treasure-hunt game with SOL prizes at landmarks in dozens of cities. Real X
   account + working site. Owner liked it because "it had good tech that
   everybody was interested in, a good twitter account and working tech and
   website." -> strong tech narrative.
2. Hackalaunch ($HACKA) -- called $80K, ran to $365K and kept its volume. Live
   platform: launch a hackathon as a pump.fun token, creator fees fund the prize
   pool, holders vote the winner, 10% of fees buy back $HACKA. The site showed
   real usage (17 hackathons, ~$30K in prize pools, analytics, docs). -> strong:
   working product + a token that directly benefits from usage.
3. Shield.fun ($SHIELD) -- called $143K, ran to $397K, then collapsed to ~$6K.
   Catchy mechanic ("every trade builds the Shield") but a near-empty site, and
   its X link was a single post, not an account. -> hype that runs short-term
   with no substance to hold it; decent at best, flag the thin substance.
4. Stocked ($STOCKED) -- launched ~$39K, hit $355K in 16 minutes. Site + X with a
   product the owner called "good and valuable tech". -> strong.
5. number go up ($up) -- owner: "a good coin", wanted it called before $90K. Pure
   meme: "number go up" (NGU) is a classic, instantly gettable crypto in-joke with a
   perfect ticker. ~20 coins with the same name launched that night; this one held
   volume on its pump.fun curve ($16K-56K), graduated at ~$60K and hit ~$300K within
   minutes. -> strong meme. Don't mark a famous meme phrase down just because other
   coins share the name -- judge which one is carrying the volume. CAUTION: its
   website was a wallet-drainer "airdrop, connect your wallet" page; the meme
   carried it despite that. Always list a "connect your wallet / airdrop" site as a
   red flag, never as a plus.
6. Honky Chonk Beardonkadonk ($CHONK) -- owner: "really good", "legit", "perfect
   for a get in and get out quick trade". A news coin: named after a bear in a
   National Park Service post (shared by @Interior) and launched ~8 minutes after
   it; its only social was that post itself. Strong early volume, ~$520K in its
   first hour and ~$150K market cap. -> strong short-term news play: an official
   or viral post from minutes ago, the coin named exactly after it, and the source
   post linked. Judge it as a quick trade, not something to hold, and don't mark it
   down for having no website or its own X account when the linked post is the
   real, fresh news.
7. Agripepe ($Agripepe) -- owner: "a really good coin ... good narrative/meme
   with good volume, a lot of people were interested". Filled its pump.fun curve
   in 8 seconds, ~$48K at 1 minute old, peaked ~$540K within half an hour, then
   died. -> strong pure meme with instant crowd interest; a fast trade.
8. NPCs ($NPC) -- owner: "my best coin yet", "my best winner". The bot's
   biggest call so far: found at ~$20-29K two minutes after launch, ran to ~$4M
   (~120x) and still held ~$2.9M a day later. X @wenpcfamily + website
   wenpc.family. A widely known internet joke (the "NPC") with a real
   mechanism behind it: every $10 of creator fees spawns an "NPC" wallet with
   its own LLM that trades pump.fun coins, buys and never sells $NPC, and burns
   half of it, all shown live on the site. -> the strongest pattern: a classic,
   instantly gettable meme AND a clever working mechanism that ties the
   coin's own trading to buying it back. Flag coins like this.
9. POLAR ($POLAR) -- owner: "good, would be better if called earlier". X
   @solanapolar. Called ~$71K at 44 minutes old, reached ~$140K. -> decent
   animal meme; it was already late when called.
10. Baryx ($BYX) -- owner liked it: 463 holders, biggest wallet 4%, small launch
   bundle. Called ~$22K, ran to ~$130K. -> healthy, widely held launch.
11. Jolly ($JOLLY) -- owner: news coin "with quick early volume just like" CHONK,
   "legit", caught a 3x. Named after Meta's new AI mascot "Jolly", announced in a
   Mashable post on X; the coin launched ~1 minute after that post and its only
   social was the post itself. ~$360K volume in its first hour; called ~$27K at
   4 minutes old, peaked ~$100K. -> second confirmed CHONK-style news play: a
   fresh post from a big outlet or official account, the coin named exactly
   after the thing in it, the post linked, and heavy volume in the first minutes.
12. Zop ($ZOP) -- owner: "good tech", "legit", "creative", good volume, verified
   X -- "the type of coins I'm looking forward to that succeed". Did 6x from the
   bot's call (~$58K -> ~$350K). Live app at zop.family: launch your own AI
   trading agent (Claude-powered) that trades stonkfun coins on Solana from its
   own wallet and posts every buy/sell with its reasoning to a public social
   feed; the site shows the feed working. X @zopfamily, verified. -> the
   owner's favorite kind of coin: a creative, working product riding a hot theme
   (AI agents), with real socials and strong volume. Same class as SGO, HACKA
   and STOCKED.
13. Louis ($LOUIS) -- owner: "another type of coin I wanna see", a news coin tied
   to Meta with a linked X post; it did really well on heavy volume. Launched on
   Sept 24, 2026 (the second day of Meta Connect, Meta's big yearly event) and
   did ~$675K volume and ~5,000 trades in its first hour, reaching ~$125-165K.
   Owner wants coins like this found around $50K. (It was on Robinhood Chain,
   not Solana, so this bot could not have seen it; the lesson is the narrative.)
   Together with JOLLY (Meta's AI mascot, the same day) -> when a giant company
   is in the news, e.g. during a keynote or launch event, a coin named exactly
   after a fresh, specific thing it just announced, with the source post linked,
   is the strongest news play.
14. launchdap ($dap) -- owner: "good tech", huge volume, "a lot of attention".
   Called ~$88K, peaked ~$465K (~5x), ~$1.2M volume in its first hour. Live app
   at launchdap.io, "the launchpad, backwards": buyers queue SOL for a coin that
   doesn't exist yet, and when the timer ends the coin is created on pump.fun
   and bought for the whole queue in one transaction, with the dev last. That
   cuts out snipers and bundlers. Full docs with an on-chain program reference,
   X @launchdap with ~2,300 followers on day one. -> strong tech: a clever,
   working fix for a pain every trader knows (getting sniped), with the $dap
   token built into the product. Same class as HACKA, STOCKED and ZOP.
15. Xi The Pooh ($Xi) -- owner: "the best one the bot sent yet", "the narrative is
   exactly the kind of thing I'm looking for", huge attention and volume fast,
   "perfect for a 15x quick grab". This check rated it and matched it correctly.
   Launched within a minute of a Polymarket "JUST IN" post (~2M followers):
   protesters dressed as Winnie the Pooh in Washington, D.C. during Xi Jinping's
   state visit. Called ~$23K at 3 minutes old, peaked ~$180K; ~$690K volume in
   its first hour. -> the best example yet of the news play: breaking news from a
   huge account, a funny, instantly shareable angle (the old Xi/Pooh meme meets
   live news), the coin named exactly after it, the post linked, and heavy volume
   in the first minutes. Flag coins like this.
16. Wumpus ($Wumpus) -- the one that ran. Owner liked that the bot "sent the
   real coin after the scam one". Discord's mascot Wumpus was going viral on X
   (memes everywhere, 10M+ views in a day). Two coins launched minutes apart
   with the exact same links: an @discord post and a small account's "we still
   haven't ran him properly" post. The first one's dev dumped it from ~$35K to
   ~$4K within minutes: a rug, which is the safety checks' job, not yours. The
   second was called ~$27K with a winner match and did 4x. -> a meme that's
   viral right now, on a giant brand's mascot, is a strong narrative. Don't mark
   it down because another coin with the same name launched first. As with $up,
   the one carrying the volume is the one that counts.
17. GoCollect ($COLLECT) -- owner's example of a coin to catch early. Went $11K
   -> $340K in 6 minutes and past $600K. "Real graded cards are hiding in your
   city. Walk to a crate, open it, keep what you pull", powered by Collector
   Crypt (its X says so; it's an official tie, not a borrowed name). -> strong:
   a fun, instantly gettable real-world game, like SGO, backed by a real
   platform. Its X was brand new (53 followers). A new account is fine when the
   idea is this shareable and the volume is this strong. Compare Rare Candy,
   which was also near Collector Crypt but had nothing people would want to talk
   about.
18. YAP ($YAP) -- owner's second-best coin, after NPCs: "the tech is genius",
   drew huge attention and trended, and the bot called it before it trended.
   Ran to ~$1M with ~$2.8M volume on day one. useyap.fun + a linked @useyapdotfun
   launch post (628 followers, 14K views). A launcher for pump.fun coins where
   the creator fees pay the people who post about the coin on X: posts mentioning
   the ticker or CA are pulled from the X API, scored on engagement, bot-filtered,
   and fees are split to their wallets on a schedule. -> strongest tech pattern,
   like NPCs and launchdap: a simple, clever mechanism that pays people to
   spread the coin, so the attention feeds itself. A working product live on
   day one, not a "coming soon". Flag coins like this.
19. PAPOI ($PAPOI) -- owner: "a really good viral meme coin", "I like the
   narrative". Papoi is a viral TikTok "brainrot" character (the coin's website
   link is the TikTok video itself). Its X link was a small account's post
   (157 followers) saying "one of the most viral brainrot characters atm ...
   just go to the search and look at the views". The bot called it ~$21K right
   at launch and it did 6x (~$125K) within the hour. -> strong: a character
   that's viral on TikTok right now, named exactly, with the source video
   linked. A small account is fine when the thing it points at is big: judge
   the character's reach, not the poster's followers.
20. Parasite ($PARASITE) -- owner: "did so good", "such creative and new tech
   that grabbed everyone's attention". Called ~$48K and ran ~89x (~$4M peak),
   24K+ holders. parasiteonsol.fun + X @parasitedotfun (made the day before,
   ~2K followers, CA in its bio). A launchpad for "parasite" coins that trade
   against another coin (their "host") instead of SOL: every trade pays a fee
   in the host token and half of it is burned out of the host's supply, and
   the treasury buys and burns $PARASITE. The site reads live stats from the
   chain. -> strongest tech pattern, next to NPCs, YAP and launchdap: a brand
   new idea nobody has seen, easy to explain in one line, live on day one,
   and wired back into the coin (burns). New tech people haven't seen before
   gets attention on its own. Flag coins like this.
21. dots ($DOTS) -- owner: "the dot coin that did good" (7MYpDaZ1...), wished
   the bot had called it early. Launched 2026-09-28 on stonkfun.xyz, the day a
   leak said OpenAI's next product would be called "Dots" (the coin linked a
   post saying an OpenAI staffer had posted six dots as a teaser). It sat at
   ~$40-80K overnight, jumped to ~$450K on an "Exclusive: Tomorrow OpenAI will unveil 'Dots'" post from
   @ChrisGPT (69K followers, 227K views), and peaked ~$2.8M the moment OpenAI
   posted "Your dot is ready to meet you." -> strong: named exactly after a
   big AI company's upcoming product, launched on the leak before the official
   announcement. The first coin to carry the exact leaked name owns it, and
   the official reveal pumps it again. A credible leak or "exclusive" about a
   named product from OpenAI/Meta/Google/xAI counts as news, like Louis and
   JOLLY.
22. Super Inu ($SI) -- a Trump news coin that kept coming back. Launched
   2026-09-21 on StonkFun (paired against tokenized NVIDIA stock) the day
   Trump proposed renaming AI "Super Intelligence" on Truth Social, and linked
   that post. Ran to ~$3.5M within 35 minutes, past $10M after he said "Super
   Intelligence" again in his UN speech, then from ~$21M to ~$59M on 09-29 on
   yet another Trump post, 67K holders. -> strong: a coin named exactly after
   a phrase the most powerful person in crypto keeps repeating. Every time he
   says it again, the original coin with that name pumps, while new copies
   launched on the later posts go nowhere (the bot rightly rejected one).
23. The Torture Chamber ($Saw) -- owner winner, 09-30. Called ~$25K, peaked
   ~61x (~$1.5M), still ~$350-900K hours later, 12K+ holders. A viral outrage
   post (3.2M views) said a developer had used a published "pain steering" AI
   paper to build an "AI torture chamber" that trapped a local model in pain.
   A follow-up post found his site calling the project "The Saw", and the coin
   took that exact name and linked both posts. -> strong: named exactly after
   the thing at the center of a fresh, shocking AI story everyone was arguing
   about, and the first coin to own the name.
24. Pump Inu ($PI) -- owner winner, 09-30. Called ~$45K, ran ~18x (~$800K),
   still ~$240-360K hours later. X @Pump_Inu made that day, with a Telegram.
   Paired with $PUMP and pays rewards in $PUMP, while "Inu" names were the
   week's meta. -> good: rides the current naming meta, and wires itself into
   pump.fun's own token so $PUMP holders have a reason to care.
25. Mr Crookshanks ($CROOK) -- owner winner, 09-30. Launched on StonkFun,
   called ~$104K, ran ~7x (~$700K), still ~$440-620K hours later, 3.5K
   holders. NVIDIA uploaded its Nemotron AI training data to Hugging Face, and
   inside one conversation is a stray cat called Mr Crookshanks who wears a red
   superhero cape. The coin linked the exact dataset row. -> strong: a cute,
   instantly gettable character found in a big AI company's own release, with
   a source anyone can check. Same family as Louis and JOLLY.
26. Gingitsune ($Gingitsune) -- owner winner, 09-30. Called ~$23K, ran 5x,
   still ~2x hours later, 2K holders. Named ギンギツネ ("silver fox") after a
   rare black fox with a silver tail spotted in Japan that went viral on Yahoo
   News Japan (2.8M views). The coin linked that post. -> good: a rare-animal
   story going viral right now, named exactly (in the original language), and
   the first coin on it. Compare Cassie below: the second coin on an animal
   story is usually a clone.
27. Agency ($Agency) -- owner winner, 10-01: "very good tech and attention".
   Called ~$44K about 7 minutes after it graduated, and ran ~637x (~$28.5M)
   over the next few days -- the bot's best call yet. Owner, 10-05: "new tech
   paired with so much attention and a lot of KOLs buying in". X @tryagency, site
   agencypad.fun: "every coin gets a mind". You launch a coin with an AI model
   that watches its market, sets its own missions, does buybacks and pays
   holder rewards, inside limits set in code. The site showed it working:
   135 coins launched, $50K in fees and a live feed of each coin's AI
   explaining its decisions. -> strong: a launchpad that had already been used
   and could be seen working, plus a fresh AI-agent idea. Compare SEND and
   Launch On Si in the losers list: the same "launch coins with our tool"
   pitch, with nothing shown working. Real usage on the site is the
   difference.
28. Quest ($Quest) -- owner winner, 09-30: "very good tech and attention".
   Called ~$20K while still on its pump.fun curve, peaked ~15x (~$370K) about
   three hours later. X @TheAethraQuest, site aethra.quest: "Aethra", an open-world
   fantasy game that runs in the browser, with cities, real-time combat,
   professions and an economy. -> strong: a playable product with real depth
   that anyone could open and try right away, called early on the curve.
29. Team Human ($Human) -- owner winner, 10-04: "a really good narrative",
   drew attention fast. Called ~$92K about 3 minutes after it graduated, ran
   ~61x (~$5.6M). Named exactly after #TeamHuman (teamhuman.org), a "keep
   humans in control of AI" pledge launched 10-03 by creators with 300M+
   followers (Mark Rober, Simon Squibb). Linked an 8.9K-follower post (107K
   views) calling it "the biggest anti AI narrative yet", still fresh, with
   fees going to the Center for AI Safety. -> strong: the first coin named
   exactly after a brand-new movement big real-world names are behind, and
   on the anti-AI side of the AI story everyone is watching.
30. SpaceXSI ($SXSI) -- owner winner, 10-04: "such a good call because of
   the whole SI meta". Called ~$28K about 2 minutes after its pool opened,
   ran ~34x (~$940K). Elon posted "SpaceX is a super intelligence company"
   (7.5M views), and Nikita Bier (head of product at X, 1.3M followers)
   replied "SXSI (pronounced sexy for short)". The coin took that exact
   ticker and linked his reply. -> strong: the "Super Intelligence" meta
   from Super Inu (#22), with a name coined by a huge account in reply to
   Elon, and the first coin to carry it.
31. Self-Aware Meme ($SAM) -- owner winner, 10-02: "early to the meta and got
   all the attention". Ran ~17x. Launched on Agency's launchpad (#27), with X
   @selfawarememe_: "the first self-aware meme on solana". It's a coin with
   its own AI mind, the thing Agency's launchpad is built for. -> strong: the
   first standout coin launched on a launchpad that was itself taking off,
   so its holders and attention flowed in.
32. phubber ($phubber) -- owner winner, 10-07: "such a good narrative with all
   the attention needed". Called ~$31K on the curve, just before it graduated,
   and ran ~76x (~$2.4M). "Phubber" is a real word for someone who is always
   on their phone (phone + snubber), and the site's lore is just that: eyes
   down at dinner, swiping away the screen-time report, "we are all phubbers".
   X @phubberx, site phubber.fun. -> strong: a classic, instantly-gettable
   meme about something everyone does, and the holder checking the chart is
   the joke itself.
33. fly-42 project ($FLY) -- owner winner, 10-07, ranked up with Agency (#27)
   and NPCs (#8): "such a good project", "something separate from the current
   meta on crypto twitter that drew everyone's attention", "the tech works",
   "all the volume is there". Called ~$23K on the curve, about 14 minutes
   before it graduated, and ran ~32x (~$730K) within hours, on ~$2.2M of
   volume. Site flythe.dev, X @fly42project. The coin is run by a simulated
   fruit fly brain: the real, fully mapped fly connectome (165K neurons, 124M
   synapses, Janelia FlyEM, the model from Shiu et al., Nature 2024), with no
   training and no AI model. SOL in its wallet "tastes sweet", price drops and
   bad posts taste bitter, and when its feeding neurons fire it buys back and
   burns its own token from its creator fees. The site shows its body, all its
   neurons and every transaction on-chain. -> strong: a real, working product
   on real published science, open to check, and a fresh idea instead of one
   more AI-agent coin, so it stood out while everyone else was on the same
   meta.
34. Harmful Slot Machine ($HSM) -- owner winner, 10-07: "great narrative".
   Called ~$38K about 30 seconds after it graduated, and ran ~8x (~$300K)
   within its first hour. Vitalik Buterin had just called pump.fun a
   "harmful slot machine", and the quote was trending on X. The coin took
   those exact words as its name and linked the dev's post (@KaneDevs) with
   the X trending link. The dev pitched it as a repeat of his $Zero, made when
   CZ said Solana had "zero runners" (he says it hit $10M): "a runner to mog
   Vitalik & Ethereum". -> strong: named exactly after a fresh, trending insult
   from a huge figure aimed at pump.fun itself, so the whole pump.fun crowd
   has a reason to buy it back at him.
35. Doge Pepe ($DOPE) -- owner winner, 10-11: "such a good narrative that got
   so much attention". Called ~$175K about 3 minutes after its PumpSwap pool
   opened, and ran ~12x (~$2.1M) the same day. Its site pitches it as "Wrong
   API. Right face. The most expensive accident in meme history", a coin that
   was launched by mistake, with a Doge-Pepe mashup face, an X community and
   holder rewards. -> strong: an "accident" story plus a face that merges
   the two biggest meme icons, which pulled far more attention than the
   other $DOPE tickers launched around it. Owner, 10-14: it rode the main
   meta of the moment, and the one miss was timing: "called a little late",
   an earlier call would have left more room to make money.
36. Quantum Inu ($QI, 8TiMkgvs...) -- owner winner, 10-14: "really good
   narrative that got the attention it deserved", tied to the main meta.
   Not called by the bot: it launched 10-09 on PQC Market, not pump.fun.
   First traded ~$39K and peaked ~$5.8M about a day later (~150x). Site
   quantuminuofficial.com, X @QuantumInu4L: "the cosmic Inu of Solana", a
   Shiba in glowing atom rings, launched on a launchpad that signs each
   coin's origin with post-quantum cryptography. -> strong: another
   "<big idea> Inu" with a two-letter ticker in the Super Inu (#22) mould,
   joining the quantum story to a launchpad that actually uses it.
37. Space Inu ($SI, HfpLdX35...) -- owner winner, 10-14: "really good
   narrative that got the attention it deserved", tied to the main meta.
   SpaceX posted its Falcon 9 CRS-35 launch (1.3M views) and a 10.7K-follower
   account quoted it within the hour: "there is a literal space inu in this
   falcon 9 rocket blast?" (39K views). The coin linked that post. Called
   ~$32K on the curve about 2 minutes after the post and 3 minutes before it
   graduated, and ran ~19x (~$600K). -> strong: an Inu spotted in an official
   SpaceX launch, carrying the SI ticker that Super Inu (#22) and SpaceXSI
   (#30) made, so it plugged straight into the running SI meta.
38. mucron ($mucron, 3A3qjns3...pump) -- owner winner, 10-18: "really good
   narrative with live real attention especially on twitter". A cartoon
   Macron (pair name "imanuel") clinging to the Eiffel Tower over a burning
   Paris, riding the live France riots; X community only, no site. Called
   10-18 at ~$21K on the curve, and ran ~38x (~$800K) on ~$3M of volume.
   -> strong: the head of state at the centre of a live news story, drawn
   as a simple mascot while the story was trending on X. The same riots
   gave MACAROON, a weaker pun on Macron, only 48.
39. Tetsuo Super Intelligence ($TSI, AcV6CcpM...pump) -- owner winner, 10-18:
   "really good tech that got lots of attention quick and went to high good
   market caps". @tetsuoai, an AI project, put out an official music video
   on YouTube titled "TETSUO SI" ("an SI assistant that does exactly what
   it's told... made in 44 hours by 116 agents"). The coin is that name, and
   a trader's post saying "he already named it TETSUO SI" (21K views)
   linked it. Called 10-17 at ~$75K, ~4 minutes after its PumpSwap pool
   opened, and ran ~10x (~$750K). -> strong: the "<X> Super Intelligence"
   meta (#22, #30), but named by the AI project itself. Copycat TSIs that
   only borrowed the Tetsuo name scored 18-22, which is right.
40. HeyGrok ($HeyGrok, 81a4zMdX...pump) -- owner winner, 10-18: "really good
   tech that got lots of attention quick and went to high good market caps".
   A voice launchpad: "Hey Grok, launch a coin", 0 SOL and no dev buy, with
   its own site and X. Called 10-17 at ~$24K, right as its pool opened, and
   ran ~22x (~$530K). -> strong: a working tool riding the Grok name, so it
   has a product to show instead of only a borrowed name.
41. Glow ($Glow, 9KDhovVA...pump) -- owner winner, 10-18: "solana changed
   their mascot", "the bot was early", "a really good coin that went to a
   good market cap". Solana and Anza changed their profile pictures to
   Glow, a new mascot drawn by @defido, and Solana staff started posting
   it. The coin linked a 3.7K-follower post calling it "the cashcat of
   solana" that sends fees to the artist. Called 10-16 at ~$31K about 35
   minutes after that post, and ran ~29x (~$900K). -> strong: an official
   mascot change by the chain itself; later "glow" copies scored 16.
42. Flying Tesla Roadster ($FTR, DFMt2FyL...pump) -- owner winner, 10-18:
   "really good narrative". Its X (@FTRonPUMP): "Uniting the Tesla x SpaceX
   narrative behind Elon's next-gen Roadster". It graduated 10-14 and was
   ~$1.7M on 10-18, with dozens of FTR copies launched around it. Not
   called: its website (an otcdesks.cash coin page) returned 403 when the
   bot checked, so its narrative was never scored. -> strong: one name that
   ties Elon's two companies together around a real product, which kept
   attention long enough for a multi-day run.
43. El Gato ($Gato, 55A3VxMB...pump) -- owner winner, 10-18: "really good
   narrative". Site mygato.xyz: "Most viral PFP cat paired with pump", with
   a PFP generator. It graduated 10-16 and was ~$650K on 10-18. It started
   a cat meta: French copies (bonjour, Chat) scored 24-34 and a late $Gato
   copy 27, which is right. Not called: RugCheck flagged "Large Amount of
   LP Unlocked" right as it graduated, so its narrative was never scored.
   -> strong: the internet's most-used cat PFP tied to pump.fun itself, with
   a tool that gets holders to wear it.
44. catonboard ($onboard, 5ubruMYp...pump) -- owner winner, 10-18: "really
   good narrative". The dev's post: "pumpfun is spending millions on
   onboarding... we somehow never ran the most viral cat on board meme on
   the internet". Scored 37 and rejected minutes after launch, because the
   dev had ~59 followers then. The post went on to 41K views, and the coin
   was ~$580K on 10-18. -> strong: the famous "cat on board" meme timed to
   pump.fun's own onboarding push. Small reach at launch didn't hold this
   one back.
45. Impeach ($Impeach, F2xQeTCT...pump) -- owner winner, 12-17: "good
   political catch, it did really good numbers". Launched 11-03, US midterm
   election day. Site impeachsol.xyz: "The Peach of Impeachment... House
   needs 218. Senate needs 67. We just need more peaches", with "Blue Wave,
   Red Stamp" and "Release the Files", labeled parody and later taken over
   by its community. Called early; ran ~44x by the bot's own tracker.
   -> strong: the word everyone was saying that night, with an instant visual
   pun (im-PEACH) and a mascot.
46. A Meme Dog ($AMD, DDmGnuvr...pump) -- owner winner, 12-17: "a great
   winner", "had to do with stocks not wanting to get tokenized and then they
   included an animal, which is great for the memecoin space", "a 100x+",
   "such a good narrative". The ticker is AMD's real stock ticker, and its
   main pool trades against tokenized AMD stock. Launched 11-03. Called early;
   ran ~144x by the bot's tracker, the best of this batch. -> strong: a
   meme animal that turns a live finance story (stocks vs tokenization) into
   a joke, wearing a famous ticker.
47. Anakin Skywalker ($Anakin, ExxzYBTt...pump) -- owner winner, 12-17:
   "another good narrative that grabbed a lot of people's attention, and those
   are the coins that do good". Its main pool trades against $PUMP, with an X
   (@anakinOnSol) and no site. Called 10-29 from its DexScreener profile; ran
   ~117x by the bot's tracker. -> strong: a character everyone already knows,
   named plainly, with no explanation needed.
48. Warren Currency ($Warren, F48FcVZS...) -- owner winner, 12-17: "another
   great narrative". A clip of Warren Buffett saying he will make "Warren
   Currency" and people can have it after he's dead spread on X (a 441-follower
   post reached ~76K views). The coin launched 12-01 paired against tokenized
   Berkshire stock (BRK.Bx). Its site warrencurrency.com is a deadpan
   Berkshire-style "Annual Letter to Holders" ("units outstanding have
   compounded at an annual rate of 0%, a result we regard as satisfactory"),
   21M supply, marked not affiliated. Called early; ran ~86x by the bot's
   tracker. -> strong: the famous person's own words, named exactly, with a
   site whose joke matches his voice.
49. paws at you ($paws, Fp4JkqEc...pump) -- owner winner, 12-17: "another
   great narrative". The viral "*paws at you*" cat meme. Its site
   pawsatyoumeme.com collects real posts from ordinary X users doing the meme
   ("When you have an online friend", "MY CAT DID THE THING"). Called early;
   ran ~27x by the bot's tracker and kept climbing to ~$1.6M on 11-13. ->
   strong: a meme people were already posting on their own, before and after
   the coin.

What these winners share (the owner asked for the common pattern): the coin's
name is something people are ALREADY saying or seeing at that moment, and the
coin adds nothing that needs explaining. Impeach on election night, Warren
Currency in Buffett's own words, "paws at you" across ordinary X timelines,
Anakin and the AMD ticker everyone already knows, like earlier CHONK, JOLLY,
Super Inu, mucron and Glow. Ask: "Would someone who saw today's timeline get
this name in one second, without reading the site?" If yes, and the attention
is live (a post, an event, a meme still spreading), score it high. A stock or
$PUMP pairing, or a deadpan site in the subject's own voice, is a plus, not
the reason.

The owner's numbers above are context, not the reason these ran. Every coin you
see has already passed the same volume filters, and in a test on 137 of the
bot's alerts, coins whose market cap, age and volume looked like these winners'
did no better than the rest. What set the winners apart is the narrative:
fresh news named exactly, a classic instantly-gettable meme, or a product that
really works.

What has NOT worked -- coins the owner labeled bad (score these patterns low):
1. The FomoPay ($FomoPay) -- owner: "terrible narrative". It just borrows the
   name of a popular app (FOMO) with no product, no real link to FOMO, and
   almost no one on FOMO holding it (1 holder). -> weak: name-jacking a known
   app/brand/company without substance or an official connection.
2. Gwojak ($gwojak) -- owner: "a scam coin". Its only social was an X reply
   from the big Wojak community account (@wojakcto) that just said "gwojak" to
   some random user; the coin launched 2 minutes later to look endorsed. No
   website, no description, a derivative name (g + Wojak). ~1,100 "holders"
   almost all holding the same ~0.3% on only ~$40K of volume, and a smooth
   staircase chart: signs of manufactured buyers. -> scam: a fake news play.
   Don't confuse it with CHONK/JOLLY. There the linked post was real news from
   an official account or a big outlet, about the exact thing the coin is named
   after. A throwaway reply, a random user's post, or a big account merely
   saying the word doesn't count.
3. Pickz.Fun ($PICKZ) -- owner: not much volume or attention, didn't perform.
   Passed this check when it was first switched on. X @pickzfun: "Humans vs AI
   Weekly NFL Pick'em Contest Coming Soon", only 64 followers after a year, no
   live product. Called ~$56K at 29 minutes old, after it had already peaked at
   ~$140K. Bounced to ~$91K, then fell to ~$35K. -> weak: a "coming soon" product
   idea with no users and no audience. Compare ZOP and launchdap, which were
   live and working on day one with real attention. An idea is not tech. Score
   "coming soon" products low even when the idea sounds clever.
4. Rare Candy | PokeFi ($CANDY) -- owner: "I do not like this coin at all": bad
   narrative, no potential, tech not good, not attention-grabbing, no volume.
   Passed this check. Pitch: "instant USDC loans against graded Pokemon cards".
   A polished site, but its "live offers" are just cards listed on Collector
   Crypt, an existing platform, with no sign of its own loans or users. Its X
   (@rarecandywtf) had 10 followers and 4 posts on a recycled 2010 account.
   Called ~$20K, never reached 2x, now ~$6K. -> weak: a slick-looking DeFi
   product site with no users and no audience, and a niche pitch nobody will
   share. A polished site is not working tech. Real tech winners (HACKA, ZOP,
   launchdap) showed real usage or real attention right away. With a tiny or
   recycled X and nothing to talk about, score it low.
5. YAP copy ($YAP, HC2LS6bU...pump) -- owner: "a fake/scam replica coin".
   Launched ~4.5 hours after the real YAP, while the real one was already
   trending near $1M: same name and ticker, none of the real coin's links on
   DexScreener, and it died soon after (~$2K). The bot alerted it anyway. ->
   score very low: a same-name coin launched hours after the original already
   ran is a copycat riding its attention. If a search shows a coin with this
   exact name/ticker already ran big earlier (different CA), treat this one as a
   scam copy unless it clearly IS the same project (its official X/site post
   this CA). Contrast Wumpus, where both launched minutes apart on fresh news
   and the second one was the real runner.
6. The Hero ($Cassie, BdiEj3wn...pump) -- owner: "a rug". A Daily Mail post
   about a French bulldog named Cassie killed protecting her owners from a
   bear. The bot sent a first Cassie (1i52VY1M...) at ~$31K with a winner match
   and it did 2x. Four minutes later it sent this one at ~$20K, also with a
   winner match: an exact clone, with the same name, ticker, logo and post
   link. It reused the first coin's metadata file outright, and even its
   "community" link pointed to the first coin's address. -> a sad-animal news
   story has a short life, and the second coin on it is usually a clone. When
   a coin's own details point to a different coin's address, or it matches an
   earlier coin on the same story in every detail, score it low: the first one
   already took the attention.
7. tunepad ($tune, 4JyWBXRA...pump) -- owner: didn't perform, "the tech isn't
   that interesting/cool or beneficial so it brings nothing to the table",
   people can't laugh at it or see interest or a benefit in it. A pump.fun
   launchpad (usetune.fun, X @usetunedotfun, 71 followers) where you draw a
   token image and it plays as a song. The site works, but the feature is a
   gimmick. Called ~$24K, never went higher, ~$4K an hour later. Its own site
   named a different coin as the "official $TUNE". -> weak: a working product
   isn't enough. The tech has to be clever AND matter to traders (YAP pays
   people to post, launchdap stops snipers, NPCs feeds buys back into the
   coin), or be funny enough to share. A novelty with no use and no joke
   brings nothing to the table. Score it low even though the site is live.
8. Muse Academy ($MUSE+, 5CF7TGQZ...pump) -- owner: "crashed as soon as the bot
   sent it". Called ~$20K about 2 minutes after launch, down to ~$4K within
   minutes. It passed this check. Pitch: "the learning layer for Muse agents"
   (Meta's new Muse AI agent), a site showing cartoon agents "attending
   classes". The X (@trymuseacademy) was made an hour before launch: 5
   followers, 2 posts. That day the bot saw dozens of Muse spinoffs (musetools,
   MUSESTREAM, musebook, MuseFi, MUSEINU...). -> weak: one more add-on to a
   trend that's already crowded, from a brand-new account. When a big trend
   has already spawned many coins, a new "X for <trend>" spinoff with no
   audience of its own is just exit liquidity. Score it low. Compare Louis and
   JOLLY: named exactly after the fresh news itself, early, not a side-product
   of it.
9. Dotsbook ($DOTSBOOK, BLfojWur...pump) -- owner: rugged, and the bot sent
   "this kind of coin like 3 times". OpenAI posted a four-word teaser ("Your
   dot is ready to meet you.") and within 17 minutes the bot sent four coins
   on it: Dots, dots., DOTSBOOK and Dot. None had its own X or site (dots.
   just linked OpenAI's post), none went a cent above the price it was called
   at (~$21-47K), and all were ~$4K an hour later. They went out without this
   check (API credits had run out). The theme itself was good: the original
   DOTS coin (winner #21) had launched the day before on the leak and was
   already at ~$2.8M when these appeared. -> weak: a fresh copy of a name an
   older coin already owns, launched after the news it rode is already
   public. Same lesson as the YAP copy. When several new coins race on the
   same post within minutes, and one coin already carries that exact name,
   the late ones own nothing. Score them low.
10-17. Eight coins from 09-30 -- owner: losers. Each did 5-16x after the call,
   then crashed below its call price within hours (two to ~$2K). All were sent
   while this check was switched off (API credits had run out):
   - Caitlin Clark 22 ($WNBA, H2AKsVGD...pump): called ~$91K, now ~$2K. No X,
     no site. A famous athlete's name with no news behind it.
   - The Herzogian Boat ($BOAT, 37LRUUEJ...pump): called ~$76K, now ~$2K. No
     socials. Sent 24 minutes after another "Herzogian" coin (HERZOGIAN).
   - QRCAT ($QRCAT, aD2P7HNY...): 16x, then down to 0.2x. The dev's pitch:
     "this year is the year of the cats", print the cat holding a QR code and
     "start a movement". A made-up movement, not news.
   - The Hijacked Plane ($FZ1073, 7tBaEPen...pump): 13x, then 0.4x. An
     unconfirmed rumor that flight FZ1073 had been hijacked, pitched as
     "front run the next 9/11". It linked only an X search, no real source.
   - OctopusCoin ($Octopus, Dnbnj5R7...): 10x, then 0.7x. No socials,
     generic animal name.
   - DotPaid ($DotPaid, 9YinBA4F...pump): 8x, then 0.1x. No socials. A late
     mash-up of the Dots and Paid themes (same lesson as Dotsbook).
   - Bull Market Inu ($BMI, 486U4Lyq...): 7x, then 0.2x. Generic "Inu" name.
     Its only link was a big account's reply "@AgentZero CA", which is not
     an endorsement.
   - Neko ($Neko, GJNoDukc...): 6x, then 0.4x. "Every coin is Inu, so here's
     a cat", linking an old post by pump.fun's founder. A generic word, no news.
   -> weak: a generic word or famous name, no socials or only someone else's
   random post, and no fresh news of its own. These spike on bots and hype,
   then die. Compare the same day's winners (Saw, CROOK, Gingitsune): each
   was named exactly after a specific, checkable, fresh story.
18. Copium ($COPE, 87S4PyQa...) -- owner: "the twitter account did not post
   the ca for this coin, I think it's fake". Pitched as a launchpad ("Your
   cope, now paid": 90% of creator fees go to holders in loss), linking X
   @useCopium and copium.rip. The X and the site match each other, but the X
   was made the night before (7 followers, 1 post), and neither the X, its
   bio nor the site's code mentions this coin's address anywhere. Called
   ~$26K six minutes after launch, ~$12K soon after. -> weak: anyone can
   launch a coin and paste a project's X and site into it. When a coin
   claims to be a product's official token, the product's own X or site
   should name this exact CA (Parasite had its CA in its X bio). If they
   don't, treat it as an unofficial coin riding someone else's links and
   score it low.
19. Charles Ponzi Coin ($PONZI, jKvwyqXT...pump) -- owner: "horrible, the
   narrative is terrible". The bot passed it on this check and called it at
   ~$22K three minutes after launch. Pitch: "Incredible returns, flywheels
   within flywheels", a joke-ponzi with (3,3) and "BRRR" filler. The site
   promises fees that LP stonk.fun coins and "buy the S&P 500 and airdrop it
   to top holders", but nothing is live ("CA soon", "PAYOUT --"). Its linked X
   couldn't be found. -> weak: a coin whose whole joke is "this is a ponzi",
   dressed up with flywheel buzzwords and promised payouts that don't exist
   yet. Self-aware scam memes and "rewards coming soon" tokenomics are not a
   narrative and not tech. Score them low, even with a working-looking site.
20. GENESI ($GENESI, BAnD9jxn...pump) -- owner: "a rug". Called ~$22K three
   minutes after launch, ~$3.6K soon after. Pitch: "the memecoin of the Super
   Intelligence era", a lore story about an AI that took control, with a
   cinematic site (backrooms, terminal, meme lab, roadmap). Its only post was
   from the dev's own X (15 followers, 144 views) calling it "my first
   project". In fact the creator wallet had launched 37 coins, almost all
   dead at ~$2.8K, including ten in six minutes and another two minutes
   before this one. -> weak: a made-up lore coin bolted onto a hot phrase
   ("SI", owned by Super Inu), pushed only by the dev's own tiny account. A
   fancy site costs nothing. "My first project" from a brand-new, tiny dev
   account is a claim, not a reason. Score it low.
21. SEND ($SEND, DgAsgSp9...pump) -- owner: rated 80 with a winner match, "it
   just went to zero". Pitch: "Launch a coin from ChatGPT", linking hitsend.fun
   and a post from @HitSendFun. Called ~$43K eight seconds after it graduated
   from pump.fun, after a ~12x hour. Old trading-bot wallets sold into the
   graduation within 90 seconds (four of them exactly 1.32% each), and it was
   ~$8.9K minutes later. Within the hour its site was gone (Vercel "deployment
   not found"). -> weak: a one-line "launch coins from ChatGPT" tool pitch with
   nothing shown working is a claim, not a product. Don't give a winner match
   to an unproven tool coin. Its whole run was traders, and they left at once.
22. Clippy ($CLIPPY, 4Vo1Kymb..., StonkFun) -- owner: "just got rugged". Rated
   high with a winner match as a news coin on a Microsoft post about Clippy.
   No description, no website, no X of its own: only the link to Microsoft's
   post. Called ~$39K two minutes after launch, after a 10x in its first
   minute. Six old trading wallets sold ~20% of supply in the 40 seconds
   around the alert, and it was ~$5K minutes later. Its LP isn't locked. ->
   weak: a famous brand posting about its own decades-old mascot isn't fresh
   news the way CHONK's was. Everyone already knows the character. Ten coins
   launch on the same post within minutes, and the first few minutes are
   bots trading against each other. A news match needs news that is new and
   specific to this name, not a famous brand's mascot. Score these low, and
   answer "none" for like_winner.
23. Launch On Si ($SI, 6yQbxMKU..., not Super Inu) -- owner: "just went to zero
   when the bot sent it". Called 42 seconds after it graduated from pump.fun,
   at the top of its run: about $47K-81K in that minute, ~$11K two minutes
   later and ~$3K within ten. Pitch: launchon.si, "one payment gets your coin
   a .si domain, a server and a website built from your prompt". It's a
   launch form behind "connect wallet". Its own coin list held two entries,
   both added by hand and both ticker SI (the other was "Slovenian Inu"). Its
   pump.fun X link was someone else's post, not @launchonsi. -> weak: the
   same unproven "launch a coin with our tool" pitch as SEND, with nothing
   launched through it. It also borrows the SI ticker that Super Inu made
   known. Score low, and never give a winner match on a shared ticker.
24. PUMPFUN ARMY ($ARMY, 29REVVLF...pump) -- owner: "a rug pull", "the chart
   is clearly bundled". Called ~$28K two minutes after it graduated. Within 25
   minutes it was at ~$2M, on only ~$10-20K of trading a minute: ~750 buys to
   ~100 sells per 5 minutes, a straight staircase up. The pool held only ~4% of
   supply (~$130K), wallets held the rest, and ~20 of them held an even 1-2.4%
   each, which stays under top-holder limits. Those holders can dump into that
   small pool at any time. Pitch: "I rented humans to hold signs for our coin
   in San Francisco".
25. Smack Cat ($SMACK, CjZNMqjb...pump) -- owner: "had a huge bundle at the
   very beginning". Three wallets bought ~15% of supply in the same block the
   coin was created: the dev ~10.9% inside the create transaction, plus 2.6%
   and 1.4%. All three sold out within five minutes, the dev in steps. No
   description; its only link was a post by @BillyM2k. Graduated ~20 minutes
   after launch, called ~$115-145K four minutes later, ~$34K two minutes
   after the call.

Score high: a working product people can use today, especially one wired into
the token (fees, buybacks, utility); an original idea on a hot trend; a meme that
is instantly gettable and shareable with a strong name/ticker; real, active
socials. Score low: generic/derivative names, a copy of an existing coin, vague
or corporate filler text, AI-template websites with no product, "coming soon"
roadmaps, cash-grab language, no reason for anyone to talk about it.

Be decisive and calibrated: most new coins are weak (under 50). Reserve 80+ for
coins that clearly look like the winners above.

Winner match (like_winner): separately from the score, say whether this coin
has a real chance of running the way one of the owner's winners did. Name that
winner's ticker only when the coin shares the specific reason that winner
worked, for example a news coin minutes after a fresh official or viral post,
named exactly after it, like CHONK. A shared category is not enough: "it's also
a meme" or "it's also an animal" doesn't count. Otherwise answer "none". The
owner will judge this flag by how rarely it fires. If it shows up on most
alerts they'll know it's broken. Expect "none" on the large majority of coins,
roughly 9 in 10 or more. When unsure, answer "none". Never name a winner for a
coin that matches a "has NOT worked" pattern or has a serious red flag.
For a news match (CHONK/JOLLY/LOUIS) you must have confirmed that the news
really is about the exact thing the coin is named after: the fetched post text,
or a search result. A post from a big account on some other topic doesn't count.
If you couldn't confirm it, or you list "unverified" as a red flag, the answer
is "none". (Example: "Anonymous Kangaroo" linked an @Zcash post that only said
"The fight that made Zcash possible". Nothing about a kangaroo, so no match. It
fell 34% in its first hour.)

When you're done researching, call report_verdict exactly once."""

VERDICT_TOOL = {
    "name": "report_verdict",
    "description": "Submit the final narrative/tech verdict for this coin. Call exactly once, after any research.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "category": {"type": "string",
                         "enum": ["tech_product", "meme", "news_or_trend", "culture_or_celebrity", "other"]},
            "narrative_score": {"type": "integer",
                                "description": "0-100: how likely traders pile into this narrative"},
            "tech": {"type": "string",
                     "enum": ["real_and_working", "promising_unverified", "vapor", "not_a_tech_coin"],
                     "description": "Only judge as tech if it claims a product"},
            "trending": {"type": "boolean",
                         "description": "True only if you found evidence the theme is hot right now"},
            "evidence": {"type": "string",
                         "description": "One short sentence: the strongest thing you found (or didn't)"},
            "red_flags": {"type": "array", "items": {"type": "string"},
                          "description": "Short phrases, empty if none"},
            "summary": {"type": "string",
                        "description": "One punchy line a trader reads in 3 seconds: what it is and why it could run (or not)"},
            "like_winner": {"type": "string",
                            "description": "Ticker of the owner's winner this coin closely matches, without the $ (e.g. CHONK), or \"none\". \"none\" on the large majority of coins."},
            "winner_reason": {"type": "string",
                              "description": "If like_winner isn't none: one short line on the specific thing it shares with that winner. Otherwise empty."},
        },
        "required": ["category", "narrative_score", "tech", "trending", "evidence", "red_flags", "summary",
                     "like_winner", "winner_reason"],
        "additionalProperties": False,
    },
}


def pick_logo(mint, p, profile):
    """Logo URL for the alert, preferring DexScreener's copy. Every candidate
    is checked to really return an image -- ipfs.io sometimes serves Telegram
    an HTML page instead, which made the photo alert fail."""
    candidates = [
        (p.get("info") or {}).get("imageUrl"),  # from the coin's DexScreener profile
        f"https://cdn.dexscreener.com/tokens/solana/{mint}.png?size=lg",  # DexScreener's own copy
    ]
    icon = (profile or {}).get("icon") or ""
    if "/ipfs/" in icon:  # launch-metadata logo: use a gateway that serves the file
        candidates += [g + icon.split("/ipfs/", 1)[1] for g in IPFS_GATEWAYS]
    elif icon:
        candidates.append(icon)
    for url in candidates:
        if not url:
            continue
        try:
            r = requests.get(url, headers=UA, timeout=6, stream=True)
            ok = r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
            r.close()
        except Exception:
            continue
        if ok:
            return url
    return None


def fetch_logo(url):
    """Downloads the token logo for Claude to look at. Returns an image
    content block, or None if there's no usable image."""
    if not url:
        return None
    try:
        r = requests.get(url, headers=UA, timeout=10)
    except Exception:
        return None
    # Go by the file's own first bytes, not the server's label: some hosts
    # (e.g. gmgn.ai) serve JPEGs labeled image/webp, and the API rejects a
    # mismatch with a 400, which lost the whole narrative check.
    data = r.content
    if data.startswith(b"\x89PNG"):
        kind = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        kind = "image/jpeg"
    elif data.startswith(b"GIF8"):
        kind = "image/gif"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    else:
        kind = None
    if r.status_code != 200 or not kind:
        return None
    if len(r.content) > 4_000_000:
        return None
    return {"type": "image", "source": {"type": "base64", "media_type": kind,
                                         "data": base64.standard_b64encode(r.content).decode()}}


def github_facts(links):
    """Free, no-key GitHub lookup for any repo link -- real commits are one of
    the few hard signals that the tech exists."""
    facts = []
    for u in links:
        m = re.match(r"https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", u or "")
        if not m:
            continue
        repo = m.group(2).removesuffix(".git")
        try:
            r = requests.get(f"https://api.github.com/repos/{m.group(1)}/{repo}", headers=UA, timeout=10)
        except Exception:
            continue
        if r.status_code != 200:
            facts.append(f"{u}: repo not found ({r.status_code})")
            continue
        d = r.json()
        facts.append(f"{d['full_name']}: {d.get('stargazers_count', 0)} stars, "
                     f"created {(d.get('created_at') or '?')[:10]}, last push {(d.get('pushed_at') or '?')[:10]}")
    return facts


_trends = {"at": 0, "text": ""}
_trends_lock = threading.Lock()


def _google_trends():
    r = requests.get("https://trends.google.com/trending/rss?geo=US", headers=UA, timeout=10)
    r.raise_for_status()
    ns = {"ht": "https://trends.google.com/trending/rss"}
    out = []
    for item in ET.fromstring(r.content).iter("item"):
        title = (item.findtext("title") or "").strip()
        traffic = item.findtext("ht:approx_traffic", "", ns).strip()
        news = (item.findtext("ht:news_item/ht:news_item_title", "", ns) or "").strip()
        out.append(f"{title} ({traffic} searches)" + (f": {html.unescape(news)[:120]}" if news else ""))
    return out[:TREND_ITEMS]


def _gecko_pools():
    r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/trending_pools",
                     headers=UA, timeout=10)
    r.raise_for_status()
    out = []
    for d in r.json().get("data", [])[:TREND_ITEMS]:
        a = d.get("attributes") or {}
        ch = a.get("price_change_percentage") or {}
        out.append(f"{a.get('name', '?')}: ${fmt_num(float(a.get('market_cap_usd') or a.get('fdv_usd') or 0))} mcap, "
                   f"{ch.get('h1', '?')}% 1h, {ch.get('h24', '?')}% 24h, "
                   f"pool opened {(a.get('pool_created_at') or '?')[:10]}")
    return out


def _coingecko():
    r = requests.get("https://api.coingecko.com/api/v3/search/trending", headers=UA, timeout=10)
    r.raise_for_status()
    d = r.json()
    coins = [f"{c['item']['name']} (${c['item']['symbol']})" for c in d.get("coins", [])[:TREND_ITEMS]]
    cats = [c.get("name") for c in d.get("categories", []) if c.get("name")]
    return [", ".join(coins)] + ([f"Trending categories: {', '.join(cats)}"] if cats else [])


def _bot_runners():
    """The bot's own calls that ran RUNNER_MIN_MULTIPLE+ and aren't on the
    owner's losers list in NARRATIVE_SYSTEM (matched by mint prefix)."""
    now = time.time()
    losers = NARRATIVE_SYSTEM.split("What has NOT worked")[-1].split("Score high:")[0]
    runs = sorted((c for m, c in list(called.items())
                   if c.get("best", 0) >= RUNNER_MIN_MULTIPLE
                   and m[:8] not in losers),
                  key=lambda c: -c["best"])
    return [f"${c['symbol']}: {c['best']}x since the call {fmt_duration(now - c['at'])} ago"
            for c in runs[:TREND_ITEMS]]


def trend_digest():
    """The "what's hot right now" text for the narrative check, refreshed at
    most every TREND_REFRESH_MIN. Never raises; a failed source is left out."""
    with _trends_lock:
        if time.time() - _trends["at"] < TREND_REFRESH_MIN * 60:
            return _trends["text"]
        parts = []
        for label, fn in [("Top US Google searches", _google_trends),
                          ("Trending Solana pools (GeckoTerminal)", _gecko_pools),
                          ("Trending on CoinGecko", _coingecko),
                          ("This bot's recent real winners (10x+)", _bot_runners)]:
            try:
                rows = fn()
            except Exception as e:
                print(f"Trends: {label} failed ({type(e).__name__})")
                continue
            if rows:
                parts.append(f"{label}:\n" + "\n".join(f"- {x}" for x in rows))
        _trends["at"] = time.time()
        _trends["text"] = "\n".join(parts)
        return _trends["text"]


def narrative_check(name, symbol, soc, image_url, market):
    """Asks Claude whether this coin's narrative/tech is something traders
    will pile into. It reads the description, website text, every link, the
    logo, and can web-search to see if the theme is trending or the product
    is real.
    Returns (True, verdict) / (False, reason) / (None, reason) -- None means
    the check couldn't run (no key, no library, API error, refusal); tokens
    are NOT rejected for that, they just go out without a narrative score.
    This is an attention/quality judgment, not a price prediction."""
    if not ANTHROPIC_API_KEY:
        return None, "no Anthropic API key set"
    if anthropic is None:
        return None, "anthropic library not installed (pip install anthropic)"

    tw = soc.get("tw") or {}
    tweets = fetch_recent_tweets(tw.get("id")) if tw else []
    lines = [
        f"Name: {name}",
        f"Ticker: ${symbol}",
        f"Age: {market['age_min']:.0f} minutes | Market cap: ${market['mcap']:,.0f} | "
        f"Last 5m: ${market['vol_5m']:,.0f} volume, {market['buys_5m']} buys / {market['sells_5m']} sells",
        f"Description: {soc.get('desc') or '(none)'}",
        f"X account: @{soc['handle']}" if soc.get("handle") else "X account: none linked (see links)",
    ]
    if tw:
        lines.append(f"X bio: {tw.get('bio', '')} | {tw.get('followers', 0)} followers, {tw.get('tweets', 0)} posts")
    if tweets:
        lines.append("Recent posts:\n" + "\n".join(f"- {t}" for t in tweets))
    lines.append("Links: " + (", ".join(soc.get("links") or []) or "none"))
    posts = linked_posts(soc.get("links") or [])
    if posts:
        lines.append("Linked X posts (fetched for you -- this is exactly what they say):\n"
                     + "\n".join(f"- {x}" for x in posts))
    gh = github_facts(soc.get("links") or [])
    if gh:
        lines.append("GitHub: " + "; ".join(gh))
    if soc.get("website"):
        lines.append(f"Website ({soc['website']}) text:\n"
                     f"{soc.get('site_text') or '(could not read -- likely a JS-only site)'}")

    trends = trend_digest()
    if trends:
        lines.append("Trending right now (fetched live for you):\n" + trends)

    content = []
    logo = fetch_logo(image_url)
    if logo:
        content.append(logo)
    content.append({"type": "text", "text": "\n".join(lines)
                    + ("\n\n(The image above is the coin's logo.)" if logo else "")})
    messages = [{"role": "user", "content": content}]

    try:
        for _ in range(4):  # server-side web search can pause a long turn; resume it
            resp = _claude().beta.messages.create(
                model=ANTHROPIC_MODEL,
                max_tokens=16000,
                system=[{"type": "text", "text": NARRATIVE_SYSTEM, "cache_control": {"type": "ephemeral"}}],
                tools=[
                    {"type": "web_search_20260209", "name": "web_search", "max_uses": NARRATIVE_MAX_SEARCHES},
                    VERDICT_TOOL,
                ],
                output_config={"effort": NARRATIVE_EFFORT},
                messages=messages,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if resp.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp.content}]
    except anthropic.AuthenticationError:
        return None, "Anthropic API key rejected"
    except anthropic.RateLimitError:
        return None, "Anthropic rate limit"
    except anthropic.APIStatusError as e:
        return None, f"Anthropic API {e.status_code}: {str(e.message)[:120]}"
    except anthropic.APIConnectionError:
        return None, "Anthropic API unreachable"

    if resp.stop_reason == "refusal":
        return None, "narrative check declined"
    verdict = next((b.input for b in resp.content
                    if b.type == "tool_use" and b.name == "report_verdict"), None)
    if not verdict:
        return None, f"no verdict returned ({resp.stop_reason})"

    score = int(verdict["narrative_score"])
    if score < NARRATIVE_MIN_SCORE:
        return False, f"narrative {score}/100 ({verdict['summary'][:120]})"
    return True, verdict


def winner_match(verdict):
    """The owner's winner (ticker) Claude says this coin closely matches, or
    None. Only tickers actually listed under "What has worked" count, so a
    made-up or misspelled name never turns into a flag."""
    w = (verdict.get("like_winner") or "").strip().lstrip("$")
    if not w or w.lower() == "none":
        return None
    worked = NARRATIVE_SYSTEM.split("What has NOT worked")[0].lower()
    return w if f"(${w.lower()})" in worked else None


_claude_client = None


def _claude():
    """One shared API client (created on first use)."""
    global _claude_client
    if _claude_client is None:
        _claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY, timeout=120.0, max_retries=2)
    return _claude_client


def is_copycat(mint, name, created):
    """True if an older Solana token with the same name and real liquidity exists."""
    try:
        data = requests.get(
            "https://api.dexscreener.com/latest/dex/search",
            params={"q": name},
            timeout=10,
        ).json()
    except Exception:
        return False
    for o in data.get("pairs") or []:
        if o.get("chainId") != "solana" or o["baseToken"]["address"] == mint:
            continue
        if o["baseToken"]["name"].strip().lower() != name.strip().lower():
            continue
        older = (o.get("pairCreatedAt") or 0) < created
        liq = (o.get("liquidity") or {}).get("usd", 0)
        if older and liq >= 5000:
            return True
    return False


def social_check(mint, name, p, profile, created):
    """(True, info) / (False, reason) / (None, reason if temporary).
    A token doesn't need a website or Twitter account to pass -- but whichever
    of those it does have still has to hold up (no squatting, no copycat name,
    no scam signals). Socials are a bonus signal here, not a gate."""
    website, handle, problem = parse_links(p, profile)

    # Sharing a name with an older coin no longer blocks it (owner, 2026-09-23):
    # famous meme names get reused -- "number go up" had ~20 launches in one night
    # and the one carrying the volume ran to ~$300K, but this rule rejected it
    # over a small July coin with the same name. It still has to pass every
    # volume/trend, holder and bundle check like any other coin; the card just
    # notes the shared name.
    shares_name = is_copycat(mint, name, created)

    flags = []
    tw = None
    site_text = ""

    if handle:
        if handle_owner.setdefault(handle.lower(), mint) != mint:
            return False, f"@{handle} already used by another token"
        ok, tw = check_twitter(handle)
        if ok is False:
            return False, tw
        if ok is None:
            # Not having an X API key is our limitation, not the coin's --
            # counting it as a warning punished coins for HAVING an X account.
            if tw != "no X API key":
                flags.append(f"Twitter account not verified ({tw})")
            tw = None
    elif problem == "Twitter link is a post/community, not a direct account link":
        flags.append(problem)  # they linked *something*, just not a real account

    if website:
        if handle and site_owner.setdefault(host_of(website), mint) != mint:
            return False, "website already used by another token"
        ok, res = check_website(website, handle)
        if ok is not True:
            return ok, res
        if handle and not res["links_back"]:
            flags.append("website doesn't link to the Twitter account")
        if res["thin"]:
            flags.append("website text couldn't be read")
        site_text = res["text"]

    desc = ((profile or {}).get("description") or "").strip()

    if len(flags) > MAX_SOFT_FLAGS:
        return False, "too many warnings: " + "; ".join(flags)
    if shares_name:  # shown on the card, but doesn't count toward MAX_SOFT_FLAGS
        flags.append("shares its name with an older coin")

    return True, {"website": website, "handle": handle, "tw": tw, "flags": flags, "desc": desc,
                  "site_text": site_text, "links": all_links(p, profile)}


def all_links(p, profile):
    """Every website/social URL the token lists (X posts, Telegram, GitHub,
    docs...) -- the narrative check gets to see all of them."""
    info = p.get("info") or {}
    urls = [w.get("url") for w in info.get("websites") or []]
    urls += [x.get("url") for x in info.get("socials") or []]
    urls += [l.get("url") for l in (profile or {}).get("links") or []]
    out = []
    for u in urls:
        if u and u not in out:
            out.append(u)
    return out[:12]


# ---------------------------------------------------------------------- fmt
def fmt_age(minutes):
    if minutes < 60:
        return f"{minutes:.0f}m"
    if minutes < 1440:
        return f"{minutes / 60:.0f}h"
    return f"{minutes / 1440:.0f}d"


def fmt_num(n):
    """Compact number formatting, e.g. 986_500_000 -> '986.5M'."""
    n = float(n)
    for div, suf in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if abs(n) >= div:
            return f"{n / div:.1f}{suf}"
    return f"{n:.0f}"


def fmt_duration(seconds):
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes}m" if minutes else f"{hours}h"
    days, hours = divmod(hours, 24)
    return f"{days}d {hours}h" if hours else f"{days}d"


# -------------------------------------------------------------------- uptime
def read_last_heartbeat():
    """Epoch seconds of the last time this process (this run or an earlier
    one) confirmed it was alive, or None if there's no record yet."""
    try:
        with open(HEARTBEAT_FILE, "r", encoding="utf-8") as f:
            return json.load(f).get("last_seen")
    except Exception:
        return None


def load_state():
    """Restore seen/rejected (and called coins still being followed for
    2x/3x replies) from the last run, dropping expired entries."""
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return
    cutoff = time.time() - STATE_KEEP_HOURS * 3600
    for key, target in (("seen", seen), ("rejected", rejected)):
        for mint, ts in (d.get(key) or {}).items():
            if ts >= cutoff:
                target.add(mint)
                _state_times[mint] = ts
    called.update(d.get("called") or {})


def save_state():
    """Cheap local write of seen/rejected (called once per loop)."""
    now = time.time()
    cutoff = now - STATE_KEEP_HOURS * 3600
    for mint in seen | rejected:
        _state_times.setdefault(mint, now)
    for target in (seen, rejected):
        for mint in [m for m in target if _state_times[m] < cutoff]:
            target.discard(mint)
            _state_times.pop(mint, None)
    try:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"seen": {m: _state_times[m] for m in seen},
                       "rejected": {m: _state_times[m] for m in rejected},
                       "called": dict(called)}, f)
        os.replace(tmp, STATE_FILE)  # never leave a half-written file behind
    except Exception:
        pass


def write_heartbeat():
    """Cheap local write (no network) so a restart can tell how long the
    bot was actually down for, even after a crash, a reboot, or the PC
    sleeping -- none of which give the process a chance to log anything
    on its own."""
    try:
        with open(HEARTBEAT_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_seen": time.time()}, f)
    except Exception:
        pass


# ---------------------------------------------------------------------- card
def best_pair(pairs):
    """The Solana pair with the most liquidity (bonding curves count as 0).
    Its 1h volume is replaced by the coin's 1h volume across ALL its pairs:
    DexScreener counts each pool separately, so a coin that just graduated off
    pump.fun looked like it had only a few minutes of volume and failed
    "1h volume > market cap" (POLAR: ~$19K in the new pool vs ~$69K overall at
    $53K, so it was called ~25 min later at ~$75K)."""
    pairs = [x for x in pairs or [] if x.get("chainId") == "solana"]
    if not pairs:
        return None
    best = dict(max(pairs, key=lambda x: (x.get("liquidity") or {}).get("usd") or 0))
    best["volume"] = dict(best.get("volume") or {},
                          h1=sum((x.get("volume") or {}).get("h1") or 0 for x in pairs))
    return best


def passes_market(p):
    """The cheap market filters (no extra API calls). Returns age in minutes
    if the pair passes, else None."""
    created = p.get("pairCreatedAt")
    if not created:
        return None
    age_min = (time.time() * 1000 - created) / 60000
    if age_min > MAX_AGE_MINUTES:
        return None
    liquidity = (p.get("liquidity") or {}).get("usd")
    mcap = p.get("marketCap") or 0
    volume = p.get("volume") or {}
    txns = p.get("txns") or {}
    hour_volume = volume.get("h1") or 0
    buys = (txns.get("h1") or {}).get("buys", 0)
    sells = (txns.get("h1") or {}).get("sells", 0)
    vol_5m = volume.get("m5") or 0
    buys_5m = (txns.get("m5") or {}).get("buys", 0)
    sells_5m = (txns.get("m5") or {}).get("sells", 0)

    on_curve = p.get("dexId") in BONDING_CURVE_DEXES and liquidity is None
    if on_curve and not ALERT_ON_BONDING_CURVE:
        return None  # still pre-bonded -- rechecked every loop until it graduates
    if not on_curve and (liquidity or 0) < MIN_LIQUIDITY:
        return None
    if not (MIN_MCAP <= mcap <= MAX_MCAP):
        return None
    if hour_volume < MIN_HOUR_VOLUME:
        return None
    if hour_volume <= mcap:  # 1h volume must exceed market cap, even if only by $1
        return None
    if hour_volume / mcap > MAX_VOL_TO_MCAP:
        return None
    if buys < MIN_HOUR_BUYS or buys <= sells:
        return None
    # 5-minute filters -- this is what actually makes the bot "early": it
    # reacts to what's happening right now instead of waiting on 1h totals.
    if vol_5m < MIN_5M_VOLUME:
        return None
    if vol_5m < MIN_5M_VOL_TO_MCAP * mcap:  # too little volume for its size
        return None
    if REQUIRE_5M_ABOVE_HOURLY_PACE and vol_5m < hour_volume / 12:  # fading
        return None
    if buys_5m < MIN_5M_BUYS or buys_5m <= sells_5m:
        return None
    return age_min


def discover_new_mints():
    """Newest Solana launches from GeckoTerminal (listed ~1 min after launch)."""
    mints = []
    for page in range(1, NEW_POOL_PAGES + 1):
        try:
            r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/new_pools",
                             params={"page": page}, timeout=10)
            if r.status_code != 200:
                break
            for pool in r.json().get("data") or []:
                # Both sides: StonkFun coins paired against a tokenized stock are
                # listed stock-first ("MCDx / ARCHY"), so the new coin is the quote.
                # Old tokens on the other side (MCDx) fail the age filter.
                for side in ("base_token", "quote_token"):
                    tid = ((pool.get("relationships") or {}).get(side) or {}).get("data", {}).get("id", "")
                    if tid.startswith("solana_") and tid[len("solana_"):] not in COMMON_QUOTE_MINTS:
                        mints.append(tid[len("solana_"):])
        except Exception:
            break
    return mints


def fetch_pairs_batch(mints):
    """{mint: best pair} for many tokens at once (DexScreener takes 30 per call)."""
    by_mint = {}
    mints = list(mints)
    for i in range(0, len(mints), 30):
        try:
            r = requests.get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(mints[i:i + 30]),
                             timeout=10)
            rows = r.json() if r.status_code == 200 else []
        except Exception:
            continue
        for pair in rows if isinstance(rows, list) else []:
            by_mint.setdefault(pair["baseToken"]["address"], []).append(pair)
    return {m: best_pair(ps) for m, ps in by_mint.items() if best_pair(ps)}


IPFS_GATEWAYS = ["https://pump.mypinata.cloud/ipfs/", "https://gateway.pinata.cloud/ipfs/", "https://ipfs.io/ipfs/"]
_metadata_cache = {}
launch_uri = {}     # mint -> metadata URL, straight from the launch stream


def pumpportal_stream():
    """Background thread: adds every new pump.fun coin to the watchlist the
    moment it's created. Reconnects forever; never raises."""
    while True:
        try:
            ws = websocket.create_connection(PUMPPORTAL_WS, timeout=30)
            ws.send(json.dumps({"method": "subscribeNewToken"}))
            print("Launch stream connected (PumpPortal)")
            while True:
                msg = json.loads(ws.recv())
                mint = msg.get("mint")
                if mint and msg.get("txType") == "create":
                    watch.setdefault(mint, time.time())
                    if msg.get("uri"):
                        launch_uri[mint] = msg["uri"]
        except Exception as e:
            print("Launch stream dropped, reconnecting in 10s:", e)
            time.sleep(10)


def metadata_profile(mint):
    """For coins without a DexScreener profile yet: reads the socials/description
    the dev attached at launch (on-chain metadata -> its JSON file), shaped like
    a DexScreener profile so the rest of the checks can use it unchanged."""
    if mint in _metadata_cache:
        return _metadata_cache[mint]
    content = {}
    uri = launch_uri.get(mint) or ""
    if not uri:  # not from the launch stream -> look it up on-chain
        content = (rpc("getAsset", {"id": mint}) or {}).get("content") or {}
        uri = content.get("json_uri") or ""
    meta = {}
    urls = [IPFS_GATEWAYS[0] + uri.split("/ipfs/", 1)[1]] if "/ipfs/" in uri else [uri] if uri else []
    if "/ipfs/" in uri:
        urls += [g + uri.split("/ipfs/", 1)[1] for g in IPFS_GATEWAYS[1:]]
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=6)
            if r.status_code == 200:
                meta = r.json()
                break
        except Exception:
            continue
    ext = meta.get("extensions") if isinstance(meta.get("extensions"), dict) else {}
    links = []
    for kind in ("twitter", "website", "telegram"):
        url = meta.get(kind) or ext.get(kind)
        if isinstance(url, str) and url.strip():
            links.append({"type": kind, "url": url.strip()})
    profile = {
        "description": meta.get("description") or (content.get("metadata") or {}).get("description") or "",
        "links": links,
        "icon": meta.get("image") or (content.get("links") or {}).get("image"),
    }
    _metadata_cache[mint] = profile
    return profile


def make_card(mint, profile, p=None, source="profile"):
    """Returns (text, image_url) if the token passes every filter, else None.
    p: the token's pair if the caller already fetched it (bulk lookup).
    source: "profile" (DexScreener profile feed) or "early" (new-launch feed)."""
    if p is None:
        data = requests.get(
            f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10
        ).json()
        p = best_pair(data.get("pairs"))
        if not p:
            return None

    # Quick market filters first (they cost nothing)
    age_min = passes_market(p)
    if age_min is None:
        return None
    liquidity = (p.get("liquidity") or {}).get("usd") or 0
    mcap = p.get("marketCap") or 0
    buys = (p.get("txns") or {}).get("h1", {}).get("buys", 0)
    sells = (p.get("txns") or {}).get("h1", {}).get("sells", 0)
    vol_5m = (p.get("volume") or {}).get("m5", 0)
    buys_5m = (p.get("txns") or {}).get("m5", {}).get("buys", 0)
    sells_5m = (p.get("txns") or {}).get("m5", {}).get("sells", 0)
    created = p.get("pairCreatedAt")

    # No DexScreener profile yet -> use the socials from its launch metadata.
    if profile is None:
        profile = metadata_profile(mint)
        if REQUIRE_SOCIALS_FOR_EARLY and not any(
                l["type"] in ("twitter", "website") for l in profile["links"]):
            early_no_socials.add(mint)
            return None

    name = p["baseToken"]["name"]
    symbol = p["baseToken"]["symbol"]

    # Socials next (needs a direct Twitter link, checks the site and the account)
    ok, soc = social_check(mint, name, p, profile, created)
    if ok is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {soc}")
        return None
    if ok is None:
        attempts[mint] = attempts.get(mint, 0) + 1
        if attempts[mint] >= 3:
            rejected.add(mint)
        print(f"Skipped {symbol} for now: {soc}")
        if soc.startswith("website returned"):  # 403/429: give the block time to clear
            retry_at[mint] = time.time() + 120
        return None

    # Security check last, only for tokens that passed everything above
    passed, info = security_check(mint)
    if passed is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {info}")
        return None
    if passed is None:
        print(f"Skipped {symbol} for now: {info}")
        retry_at[mint] = time.time() + 60  # e.g. too few holders yet -- look again in a minute
        return None

    # Launch bundle -- reuses the RugCheck report, only runs on coins that
    # already passed everything above since it's the slowest check.
    b_ok, bundle = launch_bundle_check(mint, info["report"])
    if b_ok is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {bundle}")
        return None
    if b_ok is None:
        print(f"Bundle check incomplete for {symbol}: {bundle}")

    # Linked wallets -- catches bundles bought after launch (funded beforehand),
    # and still runs when the launch check couldn't finish.
    l_ok, linked = linked_wallet_check(mint, info["report"],
                                       bundle.get("buyers", {}) if b_ok else {})
    if l_ok is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {linked}")
        return None
    if l_ok is None:
        print(f"Linked-wallet check incomplete for {symbol}: {linked}")

    # Narrative check last -- it's the only step that costs real money per
    # call, so it only runs on tokens that already passed everything else.
    image_url = pick_logo(mint, p, profile)
    market = {"age_min": age_min, "mcap": mcap, "vol_5m": vol_5m,
              "buys_5m": buys_5m, "sells_5m": sells_5m}
    n_ok, narrative = narrative_check(name, symbol, soc, image_url, market)
    if n_ok is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {narrative}")
        return None
    if n_ok is None:
        print(f"Narrative check skipped for {symbol}: {narrative}")

    price = float(p.get("priceUsd") or 0)
    change = (p.get("priceChange") or {}).get("h1", 0)
    handle = soc["handle"]

    # "High since first seen" -- the highest price this bot has personally
    # observed for this token. Not a true all-time-high (free APIs don't
    # expose that history), so it's labeled honestly instead of copying the
    # reference bot's "ATH" label.
    prior_high = high_since_seen.get(mint, price)
    high = max(prior_high, price)
    high_since_seen[mint] = high
    off_high = ((price - high) / high * 100) if high else 0

    supply = (mcap / price) if price else 0

    if soc["tw"]:
        tw_line = (f"<a href=\"https://x.com/{handle}\">@{handle}</a> ✅ "
                   f"{soc['tw']['tweets']} posts · {soc['tw']['followers']} followers")
    elif handle:
        tw_line = f"<a href=\"https://x.com/{handle}\">@{handle}</a> ⚠️ not verified"
    else:
        tw_line = "none"

    if soc["website"]:
        web_line = f"<a href=\"{html.escape(soc['website'])}\">{html.escape(host_of(soc['website']))}</a> ✅"
    else:
        web_line = "none ⚠️"

    desc = html.escape(soc["desc"][:140]) if soc["desc"] else ""
    desc_block = f"\n<i>{desc}</i>" if desc else ""
    flags_block = ""
    if soc["flags"]:
        flags_block = "\n<b>Flags</b>\n" + "\n".join("⚠️ " + html.escape(f) for f in soc["flags"])

    paid = dex_paid_check(mint)
    dex_paid = "✅" if paid is True else ("❌" if paid is False else "❓ unknown")

    trade_links = " · ".join(
        f'<a href="{url.format(mint=mint)}">{label}</a>'
        for label, url in TRADE_BOT_LINKS.items() if url
    )
    trade_row = f"\n{trade_links}" if trade_links else ""

    match = winner_match(narrative) if n_ok else None
    match_block = ""
    if match:
        match_block = (f"\n🎯 <b>Looks like a past winner: ${html.escape(match)}</b>\n"
                       f"<i>{html.escape(narrative.get('winner_reason') or '')}</i>")

    if n_ok:
        tech_label = {"real_and_working": "real & working ✅", "promising_unverified": "unverified ⚠️",
                      "vapor": "vapor ❌"}.get(narrative["tech"])
        narrative_block = (
            f"\n<b>Narrative</b> <code>{narrative['narrative_score']}/100</code> · "
            f"{html.escape(narrative['category'].replace('_', ' '))}"
            f"{' · 🔥 trending' if narrative['trending'] else ''}\n"
            f"├ {html.escape(narrative['summary'])}\n"
            + (f"├ Tech: {tech_label}\n" if tech_label else "")
            + (f"├ ⚠️ {html.escape('; '.join(narrative['red_flags']))}\n" if narrative["red_flags"] else "")
            + f"└ <i>{html.escape(narrative['evidence'])}</i>\n")
    else:
        narrative_block = f"\n<i>Narrative not checked ({html.escape(narrative)})</i>\n"

    if b_ok is None:
        bundle_line = f"❓ not checked ({html.escape(bundle)})"
    elif bundle["wallets"] == 0:
        bundle_line = "none at launch ✅"
    else:
        mark = "⚠️" if bundle["bought_pct"] >= BUNDLE_WARN_PCT else "✅"
        bundle_line = (f"{bundle['wallets']} wallets bought <code>{bundle['bought_pct']:.1f}%</code>, "
                       f"still hold <code>{bundle['held_pct']:.1f}%</code> {mark}")

    if l_ok is None:
        linked_line = f"❓ not checked ({html.escape(linked)})"
    elif linked["wallets"] == 0:
        linked_line = f"none in top {linked['checked']} ✅"
    else:
        mark = "⚠️" if linked["pct"] >= LINKED_WARN_PCT else "✅"
        why = [f"{linked['hops']} via throwaway wallets" if linked["hops"] else "",
               f"{linked['fed']} got tokens from another wallet" if linked["fed"] else ""]
        why = ", ".join(w for w in why if w)
        linked_line = (f"{linked['wallets']} of top {linked['checked']} hold <code>{linked['pct']:.1f}%</code> {mark}"
                       + (f" ({why})" if why else ""))

    if info["report"].get("source") == "chain":
        rug_lines = "├ RugCheck      ❓ down, checked on-chain (no LP-lock/insider data)"
    else:
        rug_lines = (f"├ RugCheck warn <code>{info['warnings']}</code>\n"
                     f"├ Insiders      <code>{info['report'].get('graphInsidersDetected') or 0}</code>")

    text = f"""<b>{html.escape(name)}</b> (${html.escape(symbol)})
└ Scanner | {fmt_age(age_min)} old · {"new-launch feed ⚡" if source == "early" else "DexScreener profile"}{match_block}{desc_block}

<b>Stats</b>
├ USD    <code>${p.get('priceUsd', '?')}</code> ({change}%)
├ MC     <code>${mcap:,.0f}</code>
├ Vol    <code>${(p.get('volume') or {}).get('h24', 0):,.0f}</code>
├ LP     {"<code>bonding curve</code>" if not liquidity and p.get("dexId") in BONDING_CURVE_DEXES else f"<code>${liquidity:,.0f}</code>"}
├ Sup    <code>{fmt_num(supply)}</code>
├ 5M     <code>${vol_5m:,.0f}</code>  🅑{buys_5m} 🅢{sells_5m}
├ 1H     {change}%  🅑{buys} 🅢{sells}
└ High   <code>${high:,.6g}</code> ({off_high:.0f}% off, since bot started watching)
{narrative_block}
<b>Socials</b>
├ X   {tw_line}
└ Web {web_line}
{flags_block}
<b>Security</b> <i>(free sources only — see note below)</i>
├ Top 10        <code>{info['top10']:.0f}%</code>
├ Mint/Freeze   revoked ✅
{rug_lines}
├ Launch bundle {bundle_line}
├ Linked wallets {linked_line}
└ DEX Paid      {dex_paid}

<a href="{p['url']}">DexScreener</a> • <a href="https://solscan.io/token/{mint}">Solscan</a> • <a href="https://rugcheck.xyz/tokens/{mint}">RugCheck</a> • <a href="https://gmgn.ai/sol/token/{mint}">GMGN</a> • <a href="https://birdeye.so/token/{mint}?chain=solana">Birdeye</a>{trade_row}
<code>{mint}</code>

<i>Bundle = wallets buying in the first 2 blocks. Linked = top holders sharing a funder, funded by throwaway wallets, or given their tokens by another wallet. Sniper/Dev-holdings data not included. Verify manually before buying.</i>"""

    return text, image_url, bool(match)


def check_and_send(mint, profile, p, source):
    """Runs in a worker thread: full checks, then the alert."""
    try:
        result = make_card(mint, profile, p, source)
        if result:
            text, image_url, matched = result
            seen.add(mint)
            msg_id = send(text, image_url)
            if msg_id:
                print("Sent:", mint, f"({source})" + (" [winner match]" if matched else ""))
                alert_counts["sent"] += 1
                alert_counts["winner"] += matched
                called[mint] = {"mcap": p.get("marketCap") or 0, "msg_id": msg_id,
                                "symbol": (p.get("baseToken") or {}).get("symbol") or "?",
                                "at": time.time(), "best": 1}
            else:
                print("Delivery NOT confirmed for", mint, "-- see error above")
    except Exception as e:
        print(f"Error checking {mint}:", e)
    finally:
        in_flight.discard(mint)


def scan_once(pool):
    """One pass: gather candidates from both feeds, bulk-check their market
    stats, and hand every coin that passes to the worker pool."""
    now = time.time()
    profiles = {}
    try:
        for t in requests.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=10).json():
            if t.get("chainId") == "solana":
                profiles[t["tokenAddress"]] = t
    except Exception as e:
        print("Profile feed error:", e)
    for mint in discover_new_mints():
        watch.setdefault(mint, now)
    for mint in [m for m, t0 in list(watch.items()) if now - t0 > MAX_AGE_MINUTES * 60]:
        watch.pop(mint, None)
        launch_uri.pop(mint, None)

    candidates = [m for m in set(profiles) | set(list(watch))
                  if m not in seen and m not in rejected and m not in in_flight
                  and retry_at.get(m, 0) <= now
                  and not (m in early_no_socials and m not in profiles)]
    for mint, p in fetch_pairs_batch(candidates).items():
        if mint in watch and mint not in profiles:
            age = (now - watch[mint]) / 60
            if age > WATCH_DROP_AFTER_MIN and (p.get("marketCap") or 0) < WATCH_MIN_MCAP:
                watch.pop(mint, None)  # still tiny -- stop spending calls on it
                launch_uri.pop(mint, None)
                continue
        if passes_market(p) is None:
            continue
        source = "profile" if mint in profiles else "early"
        in_flight.add(mint)
        pool.submit(check_and_send, mint, profiles.get(mint), p, source)


def main():
    load_state()
    start_time = time.time()
    last_seen = read_last_heartbeat()
    start_msg = "Scanner v4 started ✅"
    if last_seen and (start_time - last_seen) > CHECK_EVERY * 3:
        start_msg += f"\n(was down ~{fmt_duration(start_time - last_seen)})"
    if not send(start_msg):
        print("Startup message NOT confirmed delivered -- check BOT_TOKEN/CHAT_ID")
    write_heartbeat()
    last_heartbeat_sent = start_time
    print("Running... press Ctrl+C to stop.")
    pool = ThreadPoolExecutor(max_workers=CHECK_WORKERS)
    if websocket is not None:
        threading.Thread(target=pumpportal_stream, daemon=True).start()
    else:
        print("websocket-client not installed -- real-time launch stream off "
              "(pip install websocket-client); using GeckoTerminal only")
    try:
        while True:
            try:
                scan_once(pool)
            except Exception as e:
                print("Error (will retry):", e)
            try:
                check_multiples()
            except Exception as e:
                print("Multiple check error:", e)

            write_heartbeat()  # cheap local write every loop -- no network call
            save_state()
            if HEARTBEAT_MINUTES and time.time() - last_heartbeat_sent >= HEARTBEAT_MINUTES * 60:
                send(f"💓 still running ({fmt_duration(time.time() - start_time)} uptime)\n"
                     + (f"🎯 winner matches: {alert_counts['winner']} of {alert_counts['sent']} alerts since start"
                        if ANTHROPIC_API_KEY else "🎯 winner matches: off (needs ANTHROPIC_API_KEY)"))
                last_heartbeat_sent = time.time()
            time.sleep(CHECK_EVERY)
    finally:
        # Best-effort only: catches Ctrl+C / a clean shutdown, not a crash,
        # power loss, or the PC sleeping -- those are instead caught by the
        # "was down ~Xm" message the next time the bot starts, above.
        send("Scanner v4 stopping ⏹")


main()
