
import discord
from discord import app_commands
from config import DB_PATH
from db import open_db
from utils import norm_key
from common import item_autocomplete, condition_autocomplete, is_admin
from ui.mark_done import MarkDoneView

@app_commands.command(name="get_test", description="Get an untested item + condition combo")
@app_commands.describe(item="Specific item (optional)", condition="Specific condition or NONE (optional)")
async def get_test(interaction: discord.Interaction, item: str = None, condition: str = None):
    item_filter = norm_key(item) if item else None
    cond_filter = norm_key(condition) if condition else None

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
    with open_db(DB_PATH) as conn:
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



@app_commands.command(name="done_test", description="Mark an item + condition combo as tested")
@app_commands.autocomplete(item=item_autocomplete, condition=condition_autocomplete)
async def done_test(interaction: discord.Interaction, item: str, condition: str = "none"):
    item_name = norm_key(item)
    cond_name = norm_key(condition)
    user_name = interaction.user.name

    with open_db(DB_PATH) as conn:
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


@app_commands.command(name="hunt_help", description="Show available commands and how to use the hunt bot")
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

    if is_admin(interaction):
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



@app_commands.command(name="hunt_display_items", description="Display all items currently in the hunt pool")
async def hunt_display_items(interaction: discord.Interaction):
    with open_db(DB_PATH) as conn:
        rows = conn.execute("SELECT name FROM items ORDER BY LOWER(name) ASC;").fetchall()

    if not rows:
        await interaction.response.send_message("No items are currently in the hunt pool.", ephemeral=True)
        return

    lines = [f"- `{name}`" for (name,) in rows]
    body = "\n".join(lines)

    if len(body) > 3900:
        body = body[:3900].rsplit("\n", 1)[0] + f"\n...and more ({len(rows)} total)"

    embed = discord.Embed(
        title=f"Hunt Items ({len(rows)})",
        description=body,
        color=discord.Color.green(),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@app_commands.command(name="hunt_display_items", description="Display all items currently in the hunt pool")
async def hunt_display_items(interaction: discord.Interaction):
    with open_db(DB_PATH) as conn:
        rows = conn.execute("SELECT name FROM items ORDER BY LOWER(name) ASC;").fetchall()

    if not rows:
        await interaction.response.send_message("No items are currently in the hunt pool.", ephemeral=True)
        return

    lines = [f"- `{name}`" for (name,) in rows]
    body = "\n".join(lines)

    if len(body) > 3900:
        body = body[:3900].rsplit("\n", 1)[0] + f"\n...and more ({len(rows)} total)"

    embed = discord.Embed(
        title=f"Hunt Items ({len(rows)})",
        description=body,
        color=discord.Color.green(),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@app_commands.command(name="hunt_display_conditions", description="Display all conditions currently in the hunt pool")
async def hunt_display_conditions(interaction: discord.Interaction):
    with open_db(DB_PATH) as conn:
        rows = conn.execute("SELECT name FROM conditions ORDER BY LOWER(name) ASC;").fetchall()

    if not rows:
        await interaction.response.send_message("No conditions are currently in the hunt pool.", ephemeral=True)
        return

    lines = [f"- `{name}`" for (name,) in rows]
    body = "\n".join(lines)

    if len(body) > 3900:
        body = body[:3900].rsplit("\n", 1)[0] + f"\n...and more ({len(rows)} total)"

    embed = discord.Embed(
        title=f"Hunt Conditions ({len(rows)})",
        description=body,
        color=discord.Color.orange(),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@app_commands.command(name="status", description="Show progress for the current hunt step")
async def status(interaction: discord.Interaction):
    with open_db(DB_PATH) as conn:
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



@app_commands.command(name="leaderboard", description="Show top testers for the current step or an archived step")
@app_commands.describe(step="Optional step number (e.g. 1 for step_1). Leave blank for current step.")
async def leaderboard(interaction: discord.Interaction, step: int = None):
    with open_db(DB_PATH) as conn:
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



def register(tree: app_commands.CommandTree, db_path: str) -> None:
    tree.add_command(get_test)
    tree.add_command(done_test)
    tree.add_command(hunt_help)
    tree.add_command(hunt_display_items)
    tree.add_command(hunt_display_conditions)
    tree.add_command(status)
    tree.add_command(leaderboard)