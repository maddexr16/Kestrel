# Kestrel

A Solana memecoin scanner. It watches new token launches, filters them on market
stats, socials and safety checks (rug, bundle and linked-wallet guards), and posts
the ones that pass to a Telegram chat, aiming to catch them early.

## Setup

1. `pip install requests anthropic websocket-client`
2. Copy `.env.example` to `.env` and fill in your own keys (Telegram bot token and
   chat ID, plus optional Anthropic key, Helius RPC URL and X bearer token).
   `.env` is git-ignored: never commit it.
3. Run `./run_scanner.ps1` (Windows PowerShell). It loads `.env` and restarts the
   scanner if it exits.
