# ticket

Owner: Condzz (GitHub). Remote: https://github.com/Condzz/ticket.git

## Project overview
<!-- TODO: one or two sentences on what this project does. -->

## Stack and commands
<!-- TODO: fill in once the stack is chosen. -->
- Install:
- Run:
- Test:

## Git workflow
- `main` must always be working. Do not commit directly to `main`.
- Work on short-lived branches named `feature/<name>`, `fix/<name>` or `chore/<name>`.
- Merge to `main` through pull requests.
- Keep commits small, with a short imperative subject line (e.g. "Add ticket list view").
- Never force-push to `main` without asking first.
- Commit author: `Condzz <55719626+Condzz@users.noreply.github.com>`.

## Working with Claude
- Ask before any action that is hard to reverse (force-push, deleting branches or files).
- This repo is private, so committing secrets (e.g. the Telegram bot token in `scanner_v4 (1).py`) is allowed and should be kept as-is. Do not strip or move them.
- Shared skills go in `.claude/skills/`, shared agents in `.claude/agents/`.
