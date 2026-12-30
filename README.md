# HunterBot

Self-hosted Discord bot (`discord.py` + SQLite) for managing a "Dead Man's Hunt" item × condition test matrix.

## Features
- **Tester commands:** `/get_test` (with `✅ Mark as Done` button), `/done_test` (with autocomplete), `/status` (progress bar), `/leaderboard` (current and archived steps), `/hunt_display_items`, `/hunt_display_conditions`, `/hunt_help`.
- **Admin commands:** `/add_item`, `/add_condition`, `/remove_item`, `/remove_condition`, `/end_step` (archives `tests` into `archived_tests` under `step_<n>`), `/reset_db`.
- **Normalization:** Inputs are trimmed and lowercased for consistent matching.

## Setup (Local)
1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Create a `.env` file with your bot token (and guild/sync config if your `bot.py` uses it).
3. Run:
   ```bash
   python bot.py
   ```

## Setup (Docker)
1. Place `.env` in the repo root and create `./data` for SQLite persistence.
2. Start the container:
   ```bash
   docker compose up -d --build
   ```

## Notes for Mods / Reviewers
- Back up the SQLite database file before running `/reset_db` or `/end_step`.
- `MarkDoneView` button state is in-memory; restarting the bot disables buttons on older messages (users can still log via `/done_test`).
- High-concurrency `/get_test` calls can theoretically hand out the same untested pair before one is marked done.