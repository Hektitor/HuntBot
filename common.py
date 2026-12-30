
import discord
from discord import app_commands
from config import DB_PATH
from db import open_db
import utils


async def item_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    needle = utils.norm_key(current)
    with open_db(DB_PATH) as conn:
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
    needle = utils.norm_key(current)
    with open_db(DB_PATH) as conn:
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


def is_admin(interaction: discord.Interaction) -> bool:
    return bool(interaction.guild and interaction.user.guild_permissions.administrator)