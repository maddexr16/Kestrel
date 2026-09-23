import base64
import html
import json
import os
import re
import sys
import threading
import time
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
# Best practice: set these as environment variables instead of typing them here.
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
CHAT_ID = os.environ.get("CHAT_ID", "REDACTED_CHAT_ID")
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
NEW_POOL_PAGES = 2          # GeckoTerminal pages per loop (~20 launches each; it 429s past a few)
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
HEARTBEAT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heartbeat.json")

# ---- Early / 5-minute filters ----
# These are what actually make the bot "early" -- they look at the last 5
# minutes of trading instead of waiting for an hour of history to build up.
MIN_5M_VOLUME = 15000       # minimum $ volume in the last 5 minutes
MIN_5M_BUYS = 15           # minimum buys in the last 5 minutes
# For a coin only a few minutes old, "1h volume must exceed market cap" can't
# work -- its whole life is under an hour. Agripepe had $46K volume at a $48K
# cap in minute one and would have been held back until ~$99K. Young coins use
# 5-minute volume vs market cap instead.
YOUNG_COIN_MINUTES = 10
YOUNG_MIN_5M_VOL_TO_MCAP = 0.3   # young coin: 5m volume must be >= 30% of market cap

# ---- Launch-bundle filter ----
# Looks at who bought in the coin's very first blocks. Being bundled at launch
# is NOT a reject on its own -- plenty of bundled coins still run. What gets a
# coin rejected is the bundle wallets STILL holding a big chunk of supply,
# i.e. a dump waiting to happen. A bundle that's already spread out is only
# shown as a warning on the card.
# Uses the owner's free Helius endpoint (repo is private, so the key lives here
# on purpose, like the bot token). The free public RPC
# (https://api.mainnet-beta.solana.com) also works but rate-limits so hard the
# check usually times out. Override with the SOLANA_RPC_URL env var.
SOLANA_RPC_URL = os.environ.get(
    "SOLANA_RPC_URL",
    "https://mainnet.helius-rpc.com/?api-key=REDACTED_HELIUS_KEY")
PUBLIC_RPC = "api.mainnet-beta.solana.com" in SOLANA_RPC_URL
BUNDLE_LAUNCH_SLOTS = 2         # "launch" = the first 2 blocks the coin traded in
# Heavy bundles are NOT rejected (owner's call, 2026-09-23): Agripepe had 80%
# bought in its launch block and still ran $48K -> $539K before dumping to ~$3K.
# Instead the alert gets a loud HIGH RISK line so it's treated as a fast flip.
BUNDLE_HIGH_RISK_HELD_PCT = 10    # HIGH RISK if launch wallets still hold >= this %
BUNDLE_HIGH_RISK_BOUGHT_PCT = 30  # HIGH RISK if launch wallets bought >= this %
BUNDLE_WARN_PCT = 10              # plain warning if launch wallets bought >= this %
# Reference points: winners HACKA/SHIELD/SGO had 0-3% launch bundles; BOB (21%
# bought, 12.5% held) dumped -90% within the hour; Agripepe (80%) ran 10x then died.
BUNDLE_MAX_PAGES = 50           # give up past 50k txns (~0.2s per 1k, so ~10s worst case)
BUNDLE_TIME_BUDGET = 60         # seconds; if it can't finish, flag it, don't reject

# ---- Narrative filter (needs ANTHROPIC_API_KEY) ----
# Claude reads the description, website text, every link, the logo, GitHub
# stats (if linked), and can web-search whether the theme is trending or the
# product is real. It's tuned on the owner's winners (SGO, HACKA, SHIELD,
# STOCKED) -- see NARRATIVE_SYSTEM below. Costs roughly $0.10-0.25 per coin on
# Opus 5; it only runs on coins that already passed every other filter.
NARRATIVE_MIN_SCORE = 50   # 0-100; below this the card marks it ❌ weak (most junk scores <50)
NARRATIVE_EFFORT = "medium"  # low | medium | high -- more = deeper but slower/pricier
NARRATIVE_MAX_SEARCHES = 3   # web searches per coin
NARRATIVE_SITE_CHARS = 4000  # how much website text Claude gets to read
NARRATIVE_MAX_TWEETS = 5   # how many recent tweets to read, if the X API is set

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


def send(text, photo_url=None):
    """Sends a text card, or a photo with the card as its caption when the
    token has an image (matches the look of the reference bot).
    Returns a dict {"message_id", "photo"} (truthy) if Telegram actually
    confirmed delivery, False otherwise -- callers should not assume a call to
    this function means the message landed, since network/proxy layers
    between here and Telegram can return a response without ever really
    delivering anything. The dict lets edit_card() update the alert later."""
    if photo_url:
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
                json={
                    "chat_id": CHAT_ID,
                    "photo": photo_url,
                    "caption": text,
                    "parse_mode": "HTML",
                },
                timeout=15,
            )
        except Exception as e:
            print("sendPhoto request failed:", e)
            r = None
        if r is not None and r.status_code == 200 and r.json().get("ok"):
            return {"message_id": r.json()["result"]["message_id"], "photo": True}
        print("sendPhoto did not confirm delivery:",
              r.status_code if r is not None else "no response", "-",
              (r.text[:300] if r is not None else "n/a"))
        # Bad/broken image URL -> fall back to a plain text card instead of
        # silently dropping the alert.
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={
                "chat_id": CHAT_ID,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=10,
        )
    except Exception as e:
        print("sendMessage request failed:", e)
        return False
    if r.status_code == 200 and r.json().get("ok"):
        return {"message_id": r.json()["result"]["message_id"], "photo": False}
    print("sendMessage did not confirm delivery:", r.status_code, "-", r.text[:300])
    return False


def edit_card(sent, text):
    """Replaces an alert's text (or photo caption) with an updated version.
    Returns True on success. Photo captions are capped at 1024 characters by
    Telegram, so a long card can fail here -- callers fall back to a reply."""
    method = "editMessageCaption" if sent["photo"] else "editMessageText"
    body = {"chat_id": CHAT_ID, "message_id": sent["message_id"], "parse_mode": "HTML"}
    body["caption" if sent["photo"] else "text"] = text
    if not sent["photo"]:
        body["disable_web_page_preview"] = True
    try:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}", json=body, timeout=10)
        return r.status_code == 200 and r.json().get("ok", False)
    except Exception:
        return False


def reply_to(sent, text):
    """Posts text as a reply under an earlier alert."""
    try:
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={
            "chat_id": CHAT_ID, "text": text, "parse_mode": "HTML",
            "reply_to_message_id": sent["message_id"], "disable_web_page_preview": True,
        }, timeout=10)
        return r.status_code == 200 and r.json().get("ok", False)
    except Exception:
        return False


# ---------------------------------------------------------------- security
def security_check(mint):
    """Ask RugCheck about the token.
    Returns (True, info) if it passes, (False, reason) if it fails,
    or (None, reason) if the check could not run."""
    try:
        r = requests.get(
            f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15
        )
        if r.status_code != 200:
            return None, "RugCheck unavailable"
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
    for risk in d.get("risks") or []:
        level = risk.get("level")
        name = str(risk.get("name"))
        # On a young bonding-curve coin the curve itself holds 50%+ of supply,
        # which RugCheck reports as a "single holder". Our own top-10 check
        # below measures real holders with pools removed, so skip those.
        if biggest_is_pool and name in ("Single holder ownership", "High holder concentration"):
            continue
        if level == "danger":
            return False, "RugCheck danger: " + name
        if level == "warn":
            warnings += 1

    top10 = sum(h.get("pct", 0) for h in holders[:10])
    if top10 > MAX_TOP10_PERCENT:
        return False, f"top 10 holders own {top10:.0f}%"

    return True, {"top10": top10, "warnings": warnings, "report": d}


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


def curve_address(mint):
    """The coin's bonding-curve account, if it launched on one (pump.fun etc.).
    Its history is only the launch-era trading, so tracing the launch through
    it works even on coins with 50k+ trades since."""
    try:
        data = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10).json()
    except Exception:
        return None
    for pair in data.get("pairs") or []:
        if pair.get("dexId") in BONDING_CURVE_DEXES and pair.get("pairAddress"):
            return pair["pairAddress"]
    return None


def launch_bundle_check(mint, report):
    """Who bought in the coin's first BUNDLE_LAUNCH_SLOTS blocks, and how much
    of it they still hold. Never rejects: heavy bundles are flagged HIGH RISK.
    (True, info) when measured, (None, reason) when it couldn't be measured."""
    deadline = time.time() + BUNDLE_TIME_BUDGET
    token = report.get("token") or {}
    supply = (token.get("supply") or 0) / 10 ** (token.get("decimals") or 0)
    if not supply:
        return None, "no supply info"
    pools = pool_accounts(report)
    trace = curve_address(mint)
    if trace:
        pools.add(trace)  # the curve pays out tokens on every buy
    trace = trace or mint

    # Signatures come newest-first; page back to the very first one.
    sigs, before = [], None
    for _ in range(BUNDLE_MAX_PAGES):
        params = {"limit": 1000}
        if before:
            params["before"] = before
        page = rpc("getSignaturesForAddress", [trace, params])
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
            "buyers": {o: v / supply * 100 for o, v in bought.items()},
            "high_risk": (held_pct >= BUNDLE_HIGH_RISK_HELD_PCT
                          or bought_pct >= BUNDLE_HIGH_RISK_BOUGHT_PCT)}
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

Score high: a working product people can use today, especially one wired into
the token (fees, buybacks, utility); an original idea on a hot trend; a meme that
is instantly gettable and shareable with a strong name/ticker; real, active
socials. Score low: generic/derivative names, a copy of an existing coin, vague
or corporate filler text, AI-template websites with no product, "coming soon"
roadmaps, cash-grab language, no reason for anyone to talk about it.

Be decisive and calibrated: most new coins are weak (under 50). Reserve 80+ for
coins that clearly look like the winners above.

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
        },
        "required": ["category", "narrative_score", "tech", "trending", "evidence", "red_flags", "summary"],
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
    kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if r.status_code != 200 or kind not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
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


def narrative_check(name, symbol, soc, image_url, market):
    """Asks Claude whether this coin's narrative/tech is something traders
    will pile into. It reads the description, website text, every link, the
    logo, and can web-search to see if the theme is trending or the product
    is real.
    Returns (True, verdict) or (None, reason) when it couldn't run (no key,
    no library, API error, refusal). It never blocks an alert: the alert goes
    out first and this score is added to it afterwards (weak ones marked ❌).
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
    gh = github_facts(soc.get("links") or [])
    if gh:
        lines.append("GitHub: " + "; ".join(gh))
    if soc.get("website"):
        lines.append(f"Website ({soc['website']}) text:\n"
                     f"{soc.get('site_text') or '(could not read -- likely a JS-only site)'}")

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

    return True, verdict


NARRATIVE_PENDING = "\n<i>🧠 Narrative: checking…</i>\n"


def narrative_unavailable():
    """Reason the narrative check can't run at all, or None if it can."""
    if not ANTHROPIC_API_KEY:
        return "no Anthropic API key set"
    if anthropic is None:
        return "anthropic library not installed (pip install anthropic)"
    return None


def narrative_block_for(verdict, reason=None):
    """The card's Narrative section for a verdict (or a 'not checked' line)."""
    if not verdict:
        return f"\n<i>Narrative not checked ({html.escape(reason or 'unknown')})</i>\n"
    score = int(verdict["narrative_score"])
    weak = " ❌ weak" if score < NARRATIVE_MIN_SCORE else ""
    tech_label = {"real_and_working": "real & working ✅", "promising_unverified": "unverified ⚠️",
                  "vapor": "vapor ❌"}.get(verdict["tech"])
    return (f"\n<b>Narrative</b> <code>{score}/100</code>{weak} · "
            f"{html.escape(verdict['category'].replace('_', ' '))}"
            f"{' · 🔥 trending' if verdict['trending'] else ''}\n"
            f"├ {html.escape(verdict['summary'])}\n"
            + (f"├ Tech: {tech_label}\n" if tech_label else "")
            + (f"├ ⚠️ {html.escape('; '.join(verdict['red_flags']))}\n" if verdict["red_flags"] else "")
            + f"└ <i>{html.escape(verdict['evidence'])}</i>\n")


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

    if is_copycat(mint, name, created):
        return False, "copy of an older token with the same name"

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
    """Restore seen/rejected from the last run, dropping expired entries."""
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
                       "rejected": {m: _state_times[m] for m in rejected}}, f)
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
    """The Solana pair with the most liquidity (bonding curves count as 0)."""
    pairs = [x for x in pairs or [] if x.get("chainId") == "solana"]
    if not pairs:
        return None
    return max(pairs, key=lambda x: (x.get("liquidity") or {}).get("usd") or 0)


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
    if not on_curve and (liquidity or 0) < MIN_LIQUIDITY:
        return None
    if not (MIN_MCAP <= mcap <= MAX_MCAP):
        return None
    if hour_volume < MIN_HOUR_VOLUME:
        return None
    if age_min < YOUNG_COIN_MINUTES:
        if vol_5m < YOUNG_MIN_5M_VOL_TO_MCAP * mcap:
            return None
    elif hour_volume <= mcap:  # 1h volume must exceed market cap, even if only by $1
        return None
    if hour_volume / mcap > MAX_VOL_TO_MCAP:
        return None
    if buys < MIN_HOUR_BUYS or buys <= sells:
        return None
    # 5-minute filters -- this is what actually makes the bot "early": it
    # reacts to what's happening right now instead of waiting on 1h totals.
    if vol_5m < MIN_5M_VOLUME:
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
                tid = ((pool.get("relationships") or {}).get("base_token") or {}).get("data", {}).get("id", "")
                if tid.startswith("solana_"):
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
        return None

    # Security check last, only for tokens that passed everything above
    passed, info = security_check(mint)
    if passed is False:
        rejected.add(mint)
        print(f"Rejected {symbol}: {info}")
        return None
    if passed is None:
        print(f"Skipped {symbol} for now: {info}")
        return None

    # Launch bundle -- reuses the RugCheck report. Never rejects; heavy
    # bundles get a HIGH RISK line on the card instead.
    b_ok, bundle = launch_bundle_check(mint, info["report"])
    if b_ok is None:
        print(f"Bundle check incomplete for {symbol}: {bundle}")

    # Narrative/tech check runs AFTER the alert is sent (see check_and_send)
    # so a 20-60s Claude call never delays a fast-moving coin.
    image_url = pick_logo(mint, p, profile)
    market = {"age_min": age_min, "mcap": mcap, "vol_5m": vol_5m,
              "buys_5m": buys_5m, "sells_5m": sells_5m}
    unavailable = narrative_unavailable()
    narrative_job = None if unavailable else (name, symbol, soc, image_url, market)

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

    narrative_block = NARRATIVE_PENDING if narrative_job else narrative_block_for(None, unavailable)

    risk_line = ""
    if b_ok is None:
        bundle_line = f"❓ not checked ({html.escape(bundle)})"
    elif bundle["wallets"] == 0:
        bundle_line = "none at launch ✅"
    else:
        mark = ("🚨" if bundle["high_risk"] else
                "⚠️" if bundle["bought_pct"] >= BUNDLE_WARN_PCT else "✅")
        bundle_line = (f"{bundle['wallets']} wallets bought <code>{bundle['bought_pct']:.1f}%</code>, "
                       f"still hold <code>{bundle['held_pct']:.1f}%</code> {mark}")
        if bundle["high_risk"]:
            risk_line = (f"\n🚨 <b>HIGH RISK</b>: {bundle['bought_pct']:.0f}% bought at launch by "
                         f"{bundle['wallets']} wallets ({bundle['held_pct']:.0f}% still held) — fast flip only")

    text = f"""<b>{html.escape(name)}</b> (${html.escape(symbol)}){risk_line}
└ Scanner | {fmt_age(age_min)} old · {"new-launch feed ⚡" if source == "early" else "DexScreener profile"}{desc_block}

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
├ RugCheck warn <code>{info['warnings']}</code>
├ Insiders      <code>{info['report'].get('graphInsidersDetected') or 0}</code>
├ Launch bundle {bundle_line}
└ DEX Paid      {dex_paid}

<a href="{p['url']}">DexScreener</a> • <a href="https://solscan.io/token/{mint}">Solscan</a> • <a href="https://rugcheck.xyz/tokens/{mint}">RugCheck</a> • <a href="https://gmgn.ai/sol/token/{mint}">GMGN</a> • <a href="https://birdeye.so/token/{mint}?chain=solana">Birdeye</a>{trade_row}
<code>{mint}</code>

<i>Bundle = wallets buying in the first 2 blocks. Sniper/Dev-holdings data not included. Verify manually before buying.</i>"""

    return text, image_url, narrative_job


def check_and_send(mint, profile, p, source):
    """Runs in a worker thread: safety checks, the alert right away, then the
    narrative/tech score added to that same alert once Claude answers."""
    try:
        result = make_card(mint, profile, p, source)
        if not result:
            return
        text, image_url, narrative_job = result
        seen.add(mint)
        sent = send(text, image_url)
        if not sent:
            print("Delivery NOT confirmed for", mint, "-- see error above")
            return
        print("Sent:", mint, f"({source})")
        if not narrative_job:
            return
        n_ok, verdict = narrative_check(*narrative_job)
        block = narrative_block_for(verdict if n_ok else None, None if n_ok else verdict)
        if n_ok:
            print(f"Narrative for {narrative_job[1]}: {verdict['narrative_score']}/100")
        else:
            print(f"Narrative check skipped for {narrative_job[1]}: {verdict}")
        if not edit_card(sent, text.replace(NARRATIVE_PENDING, block)):
            # e.g. photo caption over Telegram's 1024-char limit -> reply instead
            reply_to(sent, f"<b>{html.escape(narrative_job[0])}</b>{block}")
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

            write_heartbeat()  # cheap local write every loop -- no network call
            save_state()
            if HEARTBEAT_MINUTES and time.time() - last_heartbeat_sent >= HEARTBEAT_MINUTES * 60:
                send(f"💓 still running ({fmt_duration(time.time() - start_time)} uptime)")
                last_heartbeat_sent = time.time()
            time.sleep(CHECK_EVERY)
    finally:
        # Best-effort only: catches Ctrl+C / a clean shutdown, not a crash,
        # power loss, or the PC sleeping -- those are instead caught by the
        # "was down ~Xm" message the next time the bot starts, above.
        send("Scanner v4 stopping ⏹")


main()
