
import discord
from discord import app_commands
from config import DB_PATH
from db import open_db,vacuum_db
from utils import norm_key
from common import is_admin


@app_commands.command(name="add_item", description="Add a hunt item (normalized to lowercase)")
@app_commands.default_permissions(administrator=True)
async def add_item(interaction: discord.Interaction, name: str):
    key = norm_key(name)
    if not key:
        await interaction.response.send_message("Provide a valid item name.", ephemeral=True)
        return
    with open_db(DB_PATH) as conn:
        conn.execute("INSERT OR IGNORE INTO items (name) VALUES (?);", (key,))
        conn.commit()
    await interaction.response.send_message(f"Added item: `{key}`")


@app_commands.command(name="add_condition", description="Add a new condition to the hunt pool")
@app_commands.default_permissions(administrator=True)
async def add_condition(interaction: discord.Interaction, name: str):
    key = norm_key(name)
    if not key:
        await interaction.response.send_message("Provide a valid condition name.", ephemeral=True)
        return
    with open_db(DB_PATH) as conn:
        conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES (?);", (key,))
        conn.commit()
    await interaction.response.send_message(f"Added condition: `{key}`")



@app_commands.command(name="reset_db", description="Admin: wipe hunt data WITHOUT archiving")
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
    if not is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    if confirm != "CONFIRM":
        await interaction.response.send_message(
            "Pass `confirm: CONFIRM` to wipe without archiving.",
            ephemeral=True,
        )
        return

    scope_key = norm_key(scope)
    if scope_key not in ("tests", "all"):
        await interaction.response.send_message(
            "Scope must be `tests` or `all`.",
            ephemeral=True,
        )
        return

    with open_db(DB_PATH) as conn:
        if scope_key == "all":
            conn.execute("DELETE FROM tests;")
            conn.execute("DELETE FROM items;")
            conn.execute("DELETE FROM conditions;")
            conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES ('none');")
        else:
            conn.execute("DELETE FROM tests;")
        conn.commit()

    vacuum_db(DB_PATH)
    await interaction.response.send_message(
        f"Wiped `{scope_key}` without archiving.",
        ephemeral=True,
    )



@app_commands.command(name="end_step", description="Admin: archive current step's tests and reset for the next step")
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
    if not is_admin(interaction):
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

    with open_db(DB_PATH) as conn:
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

    vacuum_db(DB_PATH)
    extra = " and cleared `items`/`conditions`" if wipe_pool else ""
    await interaction.response.send_message(
        f"Archived **{archived_count}** tests under `{step_label}`, reset `tests`{extra}."
    )


@app_commands.command(name="remove_item", description="Admin: remove a specific item from the hunt pool")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(item="Item name to remove")
async def remove_item(interaction: discord.Interaction, item: str):
    if not is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    key = norm_key(item)
    if not key:
        await interaction.response.send_message("Provide a valid item name.", ephemeral=True)
        return

    with open_db(DB_PATH) as conn:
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


@app_commands.command(name="remove_condition", description="Admin: remove a specific condition from the hunt pool")
@app_commands.default_permissions(administrator=True)
@app_commands.describe(condition="Condition name to remove")
async def remove_condition(interaction: discord.Interaction, condition: str):
    if not is_admin(interaction):
        await interaction.response.send_message("Admin only.", ephemeral=True)
        return

    key = norm_key(condition)
    if not key:
        await interaction.response.send_message("Provide a valid condition name.", ephemeral=True)
        return

    with open_db(DB_PATH) as conn:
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

def register(tree: app_commands.CommandTree, db_path: str) -> None:
    tree.add_command(add_item)
    tree.add_command(add_condition)
    tree.add_command(reset_db)
    tree.add_command(end_step)
    tree.add_command(remove_item)
    tree.add_command(remove_condition)
