# Kestrel

Owner: maddexr16 (GitHub). Remote: https://github.com/maddexr16/ticket.git (private, full history). Public copy: https://github.com/maddexr16/Kestrel (cleaned history, no keys).

## Project overview
A Solana memecoin scanner (`scanner_v4 (1).py`) that filters new tokens by market
stats, socials and security checks, and sends alerts to a Telegram group/bot.
Alongside it, a research effort (`research/`) to eventually tune the scanner's
filters using data from a Telegram channel export.

**Read [CHANGELOG.md](CHANGELOG.md) first, every session, before doing anything else
in this repo.** It's the plain-English "what happened and why" log — check it so you
(and whoever is reading this) know what's already been done, what's in progress, and
what hasn't been started yet, instead of re-deriving it from git log or asking the
user to repeat themselves. Update it (a short new dated entry, not a rewrite) whenever
you land something a person picking this up later would want to know about — a
behavior change, a bug fix, a new dataset, a decision. Skip it for pure noise like a
`scanner.log`/`heartbeat.json` refresh with nothing else in the commit.

## Stack and commands
- Install: `pip install requests anthropic websocket-client` (`anthropic` is only
  needed for the narrative/tech check, `websocket-client` for the real-time pump.fun
  launch stream; the bot runs without either). The scanner runs as SYSTEM, so on the
  always-on PC install machine-wide from an elevated prompt: `C:\Python314\python.exe
  -m pip install --no-user requests anthropic websocket-client`. Set `ANTHROPIC_API_KEY` (and optionally
  `X_BEARER_TOKEN`) in `.env` to enable the narrative/Twitter checks.
- Run: `./run_scanner.ps1` (loads `.env` and restarts the scanner if
  it crashes). Needs to be **stopped and restarted** after any code change or
  `git pull` — Python only reads the file once, at startup.
- Test: no automated tests yet.

## Git workflow
- `main` must always be working. Do not commit directly to `main`.
- Work on short-lived branches named `feature/<name>`, `fix/<name>` or `chore/<name>`.
- Merge to `main` through pull requests.
- Keep commits small, with a short imperative subject line (e.g. "Add ticket list view").
- Never force-push to `main` without asking first.
- Commit author: `maddexr16 <370446187+maddexr16@users.noreply.github.com>`.

## Working with Claude
- **After running `git pull` (or `git fetch` + merge) in this repo, always summarize
  in the chat reply what came in since the previous pull — unprompted, don't wait to
  be asked.** Use `git log ORIG_HEAD..HEAD --oneline` right after the pull to see
  exactly which commits just landed, then explain them in plain English using
  [CHANGELOG.md](CHANGELOG.md) for the "why" (its entries cover the same ground in
  more readable form). If `ORIG_HEAD` isn't available or nothing changed, say so
  plainly rather than skipping the summary. This applies to every session, everyone's
  machine, every time — not just when it's asked for.
- Ask before any action that is hard to reverse (force-push, deleting branches or files).
- **Never commit secrets.** Keys (BOT_TOKEN, CHAT_ID, ANTHROPIC_API_KEY, SOLANA_RPC_URL with its Helius key, X_BEARER_TOKEN) live only in a local `.env` next to `run_scanner.ps1`, which `.gitignore` blocks. `.env.example` lists the names. Each machine needs its own `.env`.
- Shared skills go in `.claude/skills/`, shared agents in `.claude/agents/`.
