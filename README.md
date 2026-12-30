# HunterBot

Self-hosted Discord bot (`discord.py` + SQLite) for managing a "Dead Man's Hunt" item * condition test matrix.

## Architecture
The codebase is split into modular components with a unidirectional dependency flow (`main` -> `commands` -> `db`):

```text
HunterBot/
├── main.py          # Entry point: loads config, initializes DB, registers commands, runs bot
├── client.py        # HuntBot subclass (CommandTree + setup_hook command sync)
├── config.py        # Environment loading, DB_PATH, GUILD_ID (discord.Object), SSL helpers
├── db.py            # SQLite schema & query helpers
├── commands/        # Modular slash command groups via register(tree, db_path)
│   ├── tester.py    # Tester commands
│   └── admin.py     # Admin commands
├── ui/              # Interactive discord.ui.View components (e.g., MarkDoneView)
├── Dockerfile
└── docker-compose.yml
```

## Features
- **Tester commands:** `/get_test` (with `✅ Mark as Done` button), `/done_test` (with autocomplete), `/status` (progress bar), `/leaderboard` (current and archived steps), `/hunt_display_items`, `/hunt_display_conditions`, `/hunt_help`.
- **Admin commands:** `/add_item`, `/add_condition`, `/remove_item`, `/remove_condition`, `/end_step` (archives `tests` into `archived_tests` under `step_<n>`), `/reset_db`.
- **Normalization:** Inputs are trimmed and lowercased for consistent matching.

## Environment Variables (`.env`)
| Variable | Required | Description |
| :--- | :---: | :--- |
| `DISCORD_TOKEN` | Yes | Bot token from the Discord Developer Portal. |
| `GUILD_ID` | No | Numeric server ID for instant guild-only slash command sync. Leave empty to sync globally. |
| `HUNT_DB_PATH` | No | Path to the SQLite database file (defaults to `hunt.db`; overridden to `/app/data/hunt.db` in Docker). |
| `SSL_CERT_FILE` | No | Path to a PEM CA bundle (automatically populated from `certifi` if unset). |

## Setup (Local)
1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate   # Linux/macOS or MSYS2/MinGW: source .venv/bin/activate (or .venv/bin/activate)
   pip install -r requirements.txt
   ```
2. Create a `.env` file in the repo root (see [Environment Variables](#environment-variables-env)).
3. Run:
   ```bash
   python main.py
   ```
   *(If using an MSYS2/MinGW64 Python venv on Windows and hitting `SSLCertVerificationError`, export `SSL_CERT_FILE` before starting: `$env:SSL_CERT_FILE = (python -c "import certifi; print(certifi.where())")`.)*

## Setup (Docker)
1. Place `.env` in the repo root and create `./data` for SQLite persistence.
2. Start the container:
   ```bash
   docker compose up -d --build
   ```
   Docker Compose mounts `./data:/app/data` and sets `HUNT_DB_PATH=/app/data/hunt.db`.

## Command Syncing
- `setup_hook` in `client.py` handles slash-command syncing automatically (`GUILD_ID` for instant guild sync, or global if unset).
- If duplicate slash commands ever appear after switching between global and guild sync, run a one-time `clear_commands` + `sync()` cleanup in `setup_hook`, restart once, press `Ctrl + R` in Discord, and then remove the cleanup lines.

## Notes for Mods / Reviewers
- Back up the SQLite database file before running `/reset_db` or `/end_step`.
- `MarkDoneView` button state is in-memory; restarting the bot disables buttons on older messages (users can still log via `/done_test`).
- High-concurrency `/get_test` calls can theoretically hand out the same untested pair before one is marked done.
