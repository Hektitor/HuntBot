import discord
from utils import norm_key
from db import open_db
from config import DB_PATH

class MarkDoneView(discord.ui.View):
    def __init__(self, item_name: str, condition_name: str):
        super().__init__(timeout=3600)
        self.item_name = item_name
        self.condition_name = condition_name

    @discord.ui.button(label="Mark as Done", style=discord.ButtonStyle.success, emoji="✅")
    async def mark_done(self, interaction: discord.Interaction, button: discord.ui.Button):
        item_key = norm_key(self.item_name)
        cond_key = norm_key(self.condition_name)
        user_name = interaction.user.name

        with open_db(DB_PATH) as conn:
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