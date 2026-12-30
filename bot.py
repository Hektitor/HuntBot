import os
import sqlite3
from pathlib import Path

import discord
from discord import app_commands
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=True)

if not os.getenv("SSL_CERT_FILE"):
    try:
        certifi = __import__("certifi")
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except (ImportError, AttributeError):
        pass

DB_PATH = os.getenv("HUNT_DB_PATH", "hunt.db")
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

_guild_id_raw = os.getenv("GUILD_ID", "").strip()
GUILD_ID = discord.Object(id=int(_guild_id_raw)) if _guild_id_raw.isdigit() else None

# --- 1. Database Setup (SQLite) ---
def _open_db(db_path: str = DB_PATH, *, autocommit: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(
        db_path,
        timeout=120.0,
        isolation_level=None if autocommit else "DEFERRED",
    )
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _init_db(db_path: str = DB_PATH) -> None:
    with _open_db(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conditions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                condition_id INTEGER NOT NULL,
                completed_by TEXT,
                UNIQUE(item_id, condition_id),
                FOREIGN KEY(item_id) REFERENCES items(id),
                FOREIGN KEY(condition_id) REFERENCES conditions(id)
            );
            CREATE TABLE IF NOT EXISTS hunt_steps (
                step_id INTEGER PRIMARY KEY AUTOINCREMENT,
                step_name TEXT NOT NULL UNIQUE,
                reset_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS archived_tests (
                step_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                condition_name TEXT NOT NULL,
                tested_by TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (step_id) REFERENCES hunt_steps(step_id)
            );
            """
        )
        # Keep lowercase 'none' consistent with _norm_key()
        conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES ('none');")
        conn.commit()


_init_db(DB_PATH)


def _norm_key(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _is_admin(interaction: discord.Interaction) -> bool:
    return bool(interaction.guild and interaction.user.guild_permissions.administrator)


def _vacuum_db(db_path: str = DB_PATH) -> None:
    # VACUUM cannot run inside an open transaction in sqlite3
    conn = _open_db(db_path, autocommit=True)
    try:
        conn.execute("VACUUM;")
    finally:
        conn.close()


async def item_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    needle = _norm_key(current)
    with _open_db(DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT name FROM items
            WHERE LOWER(name) LIKE ?
            ORDER BY LOWER(name) ASC
            LIMIT 25;
            """,
            (f"%{needle}%",),
        ).fetchall()
    return [app_commands.Choice(name=name, value=name) for (name,) in rows]


async def condition_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    needle = _norm_key(current)
    with _open_db(DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT name FROM conditions
            WHERE LOWER(name) LIKE ?
            ORDER BY LOWER(name) ASC
            LIMIT 25;
            """,
            (f"%{needle}%",),
        ).fetchall()
    return [app_commands.Choice(name=name, value=name) for (name,) in rows]


# --- 2. Bot Setup ---
class HuntBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        if GUILD_ID is not None:
            self.tree.copy_global_to(guild=GUILD_ID)
            await self.tree.sync(guild=GUILD_ID)
        else:
            await self.tree.sync()


bot = HuntBot()


# --- 3. Slash Commands ---
@bot.tree.command(name="add_item", description="Add a hunt item (normalized to lowercase)")
@app_commands.default_permissions(administrator=True)
async def add_item(interaction: discord.Interaction, name: str):
    key = _norm_key(name)
    if not key:
        await interaction.response.send_message("Provide a valid item name.", ephemeral=True)
        return
    with _open_db(DB_PATH) as conn:
        conn.execute("INSERT OR IGNORE INTO items (name) VALUES (?);", (key,))
        conn.commit()
    await interaction.response.send_message(f"Added item: `{key}`")


@bot.tree.command(name="add_condition", description="Add a new condition to the hunt pool")
@app_commands.default_permissions(administrator=True)
async def add_condition(interaction: discord.Interaction, name: str):
    key = _norm_key(name)
    if not key:
        await interaction.response.send_message("Provide a valid condition name.", ephemeral=True)
        return
    with _open_db(DB_PATH) as conn:
        conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES (?);", (key,))
        conn.commit()
    await interaction.response.send_message(f"Added condition: `{key}`")


@bot.tree.command(name="get_test", description="Get an untested item + condition combo")
@app_commands.describe(item="Specific item (optional)", condition="Specific condition or NONE (optional)")
async def get_test(interaction: discord.Interaction, item: str = None, condition: str = None):
    item_filter = _norm_key(item) if item else None
    cond_filter = _norm_key(condition) if condition else None

    query = """
        SELECT i.name, c.name
        FROM items i
        CROSS JOIN conditions c
        LEFT JOIN tests t ON t.item_id = i.id AND t.condition_id = c.id
        WHERE t.id IS NULL
    """
    params = []
    if item_filter:
        query += " AND i.name = ?"
        params.append(item_filter)
    if cond_filter:
        query += " AND c.name = ?"
        params.append(cond_filter)

    query += " ORDER BY RANDOM() LIMIT 1"
    with _open_db(DB_PATH) as conn:
        row = conn.execute(query, params).fetchone()

    if not row:
        await interaction.response.send_message(
            "No untested combinations found matching that filter!",
            ephemeral=True,
        )
        return

    item_name, condition_name = row
    await interaction.response.send_message(
        f"**Test Assigned:**\nItem: `{item_name}`\nCondition: `{condition_name}`\n*(Click the button below or run `/done_test` when finished)*",
        view=MarkDoneView(item_name, condition_name),
    )


@bot.tree.command(name="done_test", description="Mark an item + condition combo as tested")
@app_commands.autocomplete(item=item_autocomplete, condition=condition_autocomplete)
async def done_test(interaction: discord.Interaction, item: str, condition: str = "none"):
    item_name = _norm_key(item)
    cond_name = _norm_key(condition)
    user_name = interaction.user.name

    with _open_db(DB_PATH) as conn:
        i_row = conn.execute("SELECT id FROM items WHERE name = ?;", (item_name,)).fetchone()
        c_row = conn.execute("SELECT id FROM conditions WHERE name = ?;", (cond_name,)).fetchone()

        if not i_row or not c_row:
            await interaction.response.send_message(
                "Item or condition not found in DB. Add it first!",
                ephemeral=True,
            )
            return

        conn.execute(
            "INSERT OR IGNORE INTO tests (item_id, condition_id, completed_by) VALUES (?, ?, ?);",
            (i_row[0], c_row[0], user_name),
        )
        conn.commit()

    await interaction.response.send_message(
        f"Logged as DONE: `{item_name}` + `{cond_name}` by **{user_name}**."
    )


@bot.tree.command(name="reset_db", description="Admin: wipe hunt data WITHOUT archiving")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(
    scope="tests = clear completed tests only; all = wipe items, conditions, and tests",
    confirm="Type CONFIRM to wipe without logging",
)
async def reset_db(
    interaction: discord.Interaction,
    scope: str = "tests",
    confirm: str = "",
):
    if not _is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    if confirm != "CONFIRM":
        await interaction.response.send_message(
            "Pass `confirm: CONFIRM` to wipe without archiving.",
            ephemeral=True,
        )
        return

    scope_key = _norm_key(scope)
    if scope_key not in ("tests", "all"):
        await interaction.response.send_message(
            "Scope must be `tests` or `all`.",
            ephemeral=True,
        )
        return

    with _open_db(DB_PATH) as conn:
        if scope_key == "all":
            conn.execute("DELETE FROM tests;")
            conn.execute("DELETE FROM items;")
            conn.execute("DELETE FROM conditions;")
            conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES ('none');")
        else:
            conn.execute("DELETE FROM tests;")
        conn.commit()

    _vacuum_db(DB_PATH)
    await interaction.response.send_message(
        f"Wiped `{scope_key}` without archiving.",
        ephemeral=True,
    )


@bot.tree.command(name="end_step", description="Admin: archive current step's tests and reset for the next step")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(
    number="Step number that just ended (e.g. 1 -> step_1)",
    wipe_pool="Also clear items and conditions (default: False)",
    confirm="Type CONFIRM to archive and reset",
)
async def end_step(
    interaction: discord.Interaction,
    number: int,
    wipe_pool: bool = False,
    confirm: str = "CONFIRM",
):
    if not _is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    if number < 1:
        await interaction.response.send_message("Step number must be 1 or higher.", ephemeral=True)
        return

    if confirm != "CONFIRM":
        await interaction.response.send_message(
            "Pass `confirm: CONFIRM` to archive and reset the step.",
            ephemeral=True,
        )
        return

    step_label = f"step_{number}"

    with _open_db(DB_PATH) as conn:
        conn.execute("INSERT OR IGNORE INTO hunt_steps (step_name) VALUES (?);", (step_label,))
        step_id = conn.execute(
            "SELECT step_id FROM hunt_steps WHERE step_name = ?;",
            (step_label,),
        ).fetchone()[0]

        archived_count = conn.execute("SELECT COUNT(*) FROM tests;").fetchone()[0]

        conn.execute(
            """
            INSERT INTO archived_tests (step_id, item_name, condition_name, tested_by, completed_at)
            SELECT ?, i.name, c.name, COALESCE(t.completed_by, 'unknown'), CURRENT_TIMESTAMP
            FROM tests t
            JOIN items i ON i.id = t.item_id
            JOIN conditions c ON c.id = t.condition_id;
            """,
            (step_id,),
        )

        conn.execute("DELETE FROM tests;")
        if wipe_pool:
            conn.execute("DELETE FROM items;")
            conn.execute("DELETE FROM conditions;")
            conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES ('none');")

        conn.commit()

    _vacuum_db(DB_PATH)
    extra = " and cleared `items`/`conditions`" if wipe_pool else ""
    await interaction.response.send_message(
        f"Archived **{archived_count}** tests under `{step_label}`, reset `tests`{extra}."
    )


@bot.tree.command(name="remove_item", description="Admin: remove a specific item from the hunt pool")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(item="Item name to remove")
async def remove_item(interaction: discord.Interaction, item: str):
    if not _is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    key = _norm_key(item)
    if not key:
        await interaction.response.send_message("Provide a valid item name.", ephemeral=True)
        return

    with _open_db(DB_PATH) as conn:
        row = conn.execute("SELECT id FROM items WHERE LOWER(TRIM(name)) = ?;", (key,)).fetchone()
        if not row:
            await interaction.response.send_message(f"Item `{key}` was not found.", ephemeral=True)
            return

        item_id = row[0]
        cur_tests = conn.execute("DELETE FROM tests WHERE item_id = ?;", (item_id,))
        conn.execute("DELETE FROM items WHERE id = ?;", (item_id,))
        conn.commit()

    await interaction.response.send_message(
        f"Removed item `{key}` (also deleted **{cur_tests.rowcount}** active test rows using it)."
    )


@bot.tree.command(name="remove_condition", description="Admin: remove a specific condition from the hunt pool")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(condition="Condition name to remove")
async def remove_condition(interaction: discord.Interaction, condition: str):
    if not _is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    key = _norm_key(condition)
    if not key:
        await interaction.response.send_message("Provide a valid condition name.", ephemeral=True)
        return

    with _open_db(DB_PATH) as conn:
        row = conn.execute("SELECT id FROM conditions WHERE LOWER(TRIM(name)) = ?;", (key,)).fetchone()
        if not row:
            await interaction.response.send_message(f"Condition `{key}` was not found.", ephemeral=True)
            return

        cond_id = row[0]
        cur_tests = conn.execute("DELETE FROM tests WHERE condition_id = ?;", (cond_id,))
        conn.execute("DELETE FROM conditions WHERE id = ?;", (cond_id,))
        conn.commit()

    await interaction.response.send_message(
        f"Removed condition `{key}` (also deleted **{cur_tests.rowcount}** active test rows using it)."
    )


@bot.tree.command(name="hunt_help", description="Show available commands and how to use the hunt bot")
async def hunt_help(interaction: discord.Interaction):
    embed = discord.Embed(
        title="HunterBot — Command Guide",
        description="Track item & condition combinations for the hunt. All inputs are automatically lowercased.",
        color=discord.Color.blurple(),
    )

    embed.add_field(
        name="Tester Commands (Everyone)",
        value=(
            "`/get_test` — Assigns a random untested item + condition combo.\n"
            "`/done_test <item> <condition>` — Marks a combo as completed under your username.\n"
            "`/leaderboard [step]` — Shows top testers (leave `step` blank for the current step).\n"
            "`/hunt_help` — Shows this command guide.\n"
            "`/status` — Shows progress for the current hunt step.\n"
            "`/hunt_display_items` — Lists all items in the hunt pool.\n"
            "`/hunt_display_conditions` — Lists all conditions in the hunt pool.\n"
        ),
        inline=False,
    )

    if _is_admin(interaction):
        embed.add_field(
            name="Admin Commands (Admins Only)",
            value=(
                "`/add_item <item>` — Adds a new item to the hunt pool.\n"
                "`/add_condition <condition>` — Adds a new condition to the hunt pool.\n"
                "`/remove_item <item>` — Deletes an item and its active test rows.\n"
                "`/remove_condition <condition>` — Deletes a condition and its active test rows.\n"
                "`/end_step <number> [wipe_pool] [confirm]` — Archives the current step's tests under `step_<number>` and resets `tests` (optionally clears items/conditions).\n"
                "`/reset_db [scope] [confirm]` — Wipes `tests` or `all` **without** archiving. Requires `confirm: CONFIRM`.\n"
            ),
            inline=False,
        )

    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="hunt_display_items", description="Display all items currently in the hunt pool")
async def hunt_display_items(interaction: discord.Interaction):
    with _open_db(DB_PATH) as conn:
        rows = conn.execute("SELECT name FROM items ORDER BY LOWER(name) ASC;").fetchall()

    if not rows:
        await interaction.response.send_message("No items are currently in the hunt pool.", ephemeral=True)
        return

    lines = [f"• `{name}`" for (name,) in rows]
    body = "\n".join(lines)

    if len(body) > 3900:
        body = body[:3900].rsplit("\n", 1)[0] + f"\n...and more ({len(rows)} total)"

    embed = discord.Embed(
        title=f"Hunt Items ({len(rows)})",
        description=body,
        color=discord.Color.green(),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="hunt_display_conditions", description="Display all conditions currently in the hunt pool")
async def hunt_display_conditions(interaction: discord.Interaction):
    with _open_db(DB_PATH) as conn:
        rows = conn.execute("SELECT name FROM conditions ORDER BY LOWER(name) ASC;").fetchall()

    if not rows:
        await interaction.response.send_message("No conditions are currently in the hunt pool.", ephemeral=True)
        return

    lines = [f"• `{name}`" for (name,) in rows]
    body = "\n".join(lines)

    if len(body) > 3900:
        body = body[:3900].rsplit("\n", 1)[0] + f"\n...and more ({len(rows)} total)"

    embed = discord.Embed(
        title=f"Hunt Conditions ({len(rows)})",
        description=body,
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="status", description="Show progress for the current hunt step")
async def status(interaction: discord.Interaction):
    with _open_db(DB_PATH) as conn:
        item_count = conn.execute("SELECT COUNT(*) FROM items;").fetchone()[0]
        cond_count = conn.execute("SELECT COUNT(*) FROM conditions;").fetchone()[0]
        done_count = conn.execute("SELECT COUNT(*) FROM tests;").fetchone()[0]

    total = item_count * cond_count
    if total == 0:
        await interaction.response.send_message(
            f"No combos to track yet (`{item_count}` items × `{cond_count}` conditions).",
            ephemeral=True,
        )
        return

    pct_done = min(100.0, (done_count / total) * 100)
    pct_left = max(0.0, 100.0 - pct_done)
    remaining = max(0, total - done_count)

    bar_len = 12
    filled = round((pct_done / 100) * bar_len)
    bar = "█" * filled + "░" * (bar_len - filled)

    embed = discord.Embed(
        title="Hunt Progress",
        description=(
            f"`[{bar}]` **{pct_done:.1f}%**\n\n"
            f"**Completed:** `{done_count}` / `{total}`\n"
            f"**Remaining:** `{remaining}` ({pct_left:.1f}% left)\n"
            f"**Pool:** `{item_count}` items × `{cond_count}` conditions"
        ),
        color=discord.Color.blue() if remaining > 0 else discord.Color.green(),
    )
    await interaction.response.send_message(embed=embed)


class MarkDoneView(discord.ui.View):
    def __init__(self, item_name: str, condition_name: str):
        super().__init__(timeout=3600)
        self.item_name = item_name
        self.condition_name = condition_name

    @discord.ui.button(label="Mark as Done", style=discord.ButtonStyle.success, emoji="✅")
    async def mark_done(self, interaction: discord.Interaction, button: discord.ui.Button):
        item_key = _norm_key(self.item_name)
        cond_key = _norm_key(self.condition_name)
        user_name = interaction.user.name

        with _open_db(DB_PATH) as conn:
            item_row = conn.execute(
                "SELECT id FROM items WHERE LOWER(TRIM(name)) = ?;",
                (item_key,),
            ).fetchone()
            cond_row = conn.execute(
                "SELECT id FROM conditions WHERE LOWER(TRIM(name)) = ?;",
                (cond_key,),
            ).fetchone()

            if not item_row or not cond_row:
                await interaction.response.send_message(
                    "This item or condition is no longer in the hunt pool.",
                    ephemeral=True,
                )
                return

            item_id, cond_id = item_row[0], cond_row[0]

            existing = conn.execute(
                "SELECT completed_by FROM tests WHERE item_id = ? AND condition_id = ?;",
                (item_id, cond_id),
            ).fetchone()

            if existing:
                button.disabled = True
                button.label = "Already Done"
                await interaction.response.edit_message(view=self)
                await interaction.followup.send(
                    f"`{item_key}` + `{cond_key}` was already marked done by **{existing[0]}**.",
                    ephemeral=True,
                )
                return

            conn.execute(
                "INSERT INTO tests (item_id, condition_id, completed_by) VALUES (?, ?, ?);",
                (item_id, cond_id, user_name),
            )
            conn.commit()

        button.disabled = True
        button.label = f"Done by {interaction.user.display_name}"
        await interaction.response.edit_message(view=self)


@bot.tree.command(name="leaderboard", description="Show top testers for the current step or an archived step")
@app_commands.describe(step="Optional step number (e.g. 1 for step_1). Leave blank for current step.")
async def leaderboard(interaction: discord.Interaction, step: int = None):
    with _open_db(DB_PATH) as conn:
        if step is None:
            title = "Hunt Leaderboard — Current Step"
            rows = conn.execute(
                """
                SELECT completed_by, COUNT(*) AS cnt
                FROM tests
                WHERE completed_by IS NOT NULL AND TRIM(completed_by) != ''
                GROUP BY completed_by
                ORDER BY cnt DESC, completed_by ASC
                LIMIT 10;
                """
            ).fetchall()
        else:
            step_label = f"step_{step}"
            title = f"Hunt Leaderboard — {step_label}"
            step_row = conn.execute(
                "SELECT step_id FROM hunt_steps WHERE step_name = ?;",
                (step_label,),
            ).fetchone()

            if not step_row:
                await interaction.response.send_message(
                    f"No archived data found for `{step_label}`.",
                    ephemeral=True,
                )
                return

            rows = conn.execute(
                """
                SELECT tested_by, COUNT(*) AS cnt
                FROM archived_tests
                WHERE step_id = ?
                  AND tested_by IS NOT NULL AND TRIM(tested_by) != ''
                GROUP BY tested_by
                ORDER BY cnt DESC, tested_by ASC
                LIMIT 10;
                """,
                (step_row[0],),
            ).fetchall()

    if not rows:
        await interaction.response.send_message(
            "No completed tests recorded yet for this step.",
            ephemeral=True,
        )
        return

    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (user, count) in enumerate(rows):
        prefix = medals[idx] if idx < 3 else f"**{idx + 1}.**"
        label = "test" if count == 1 else "tests"
        lines.append(f"{prefix} **{user}** — `{count}` {label}")

    embed = discord.Embed(
        title=title,
        description="\n".join(lines),
        color=discord.Color.gold(),
    )
    await interaction.response.send_message(embed=embed)


token = os.getenv("DISCORD_TOKEN")
if not token:
    raise RuntimeError("DISCORD_TOKEN missing from .env or environment")

bot.run(token)