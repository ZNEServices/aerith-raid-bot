from __future__ import annotations

import re
import discord
from discord import app_commands
from discord.ext import commands

from framework import config as bot_config
from framework.aerith import Aerith


class PresetModal(discord.ui.Modal):
    def __init__(self, existing: dict | None = None) -> None:
        title = "Create Preset" if existing is None else "Edit Preset"
        super().__init__(title=title)

        self.title_input = discord.ui.TextInput(
            label="Title",
            placeholder="My preset",
            required=True,
            max_length=50,
            default=existing["title"] if existing else None,
        )
        self.content_input = discord.ui.TextInput(
            label="Content",
            placeholder="@everyone raid",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=2000,
            default=existing["content"] if existing else None,
        )
        self.add_item(self.title_input)
        self.add_item(self.content_input)
        self.existing = existing

    async def on_submit(self, interaction: discord.Interaction) -> None:
        bot: Aerith = interaction.client
        await _ensure_schema(bot)
        await interaction.response.defer(ephemeral=True)
        content = re.sub(
            r"discord\.gg/[A-Za-z0-9-]+",
            bot_config.SERVER.invite,
            self.content_input.value,
        )
        if self.existing is not None:
            await bot.db.execute(
                "UPDATE presets SET title = %s, content = %s WHERE id = %s AND user_id = %s",
                self.title_input.value,
                content,
                self.existing["id"],
                interaction.user.id,
            )
            await interaction.followup.approve("Preset updated successfully.", ephemeral=True)
        else:
            await bot.db.execute(
                "INSERT INTO presets (user_id, title, content) VALUES (%s, %s, %s)",
                interaction.user.id,
                self.title_input.value,
                content,
            )
            await interaction.followup.approve("Preset created successfully.", ephemeral=True)


class Components(discord.ui.LayoutView):
    def __init__(self, bot: Aerith) -> None:
        super().__init__(timeout=180)
        self.bot = bot
        for item in self.container1.children:
            if isinstance(item, discord.ui.ActionRow):
                for child in item.children:
                    if isinstance(child, discord.ui.Button):
                        if child.custom_id == "create_btn":
                            child.callback = self.create_btn
                        elif child.custom_id == "edit_btn":
                            child.callback = self.edit_btn
                        elif child.custom_id == "remove_btn":
                            child.callback = self.remove_btn

    async def _ensure_schema(self) -> None:
        await self.bot.db.execute(
            """
            CREATE TABLE IF NOT EXISTS presets (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT NOT NULL,
                title VARCHAR(100) NOT NULL,
                content TEXT NOT NULL,
                uses INT DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_user_id (user_id)
            )
            """
        )

    container1 = discord.ui.Container(
        discord.ui.TextDisplay(
            content="## `📜` Custom Messages\nselect a action below to start managing your presets."
        ),
        discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
        discord.ui.ActionRow(
            discord.ui.Button(
                style=discord.ButtonStyle.primary,
                label="Create",
                custom_id="create_btn",
            ),
            discord.ui.Button(
                style=discord.ButtonStyle.secondary,
                label="Edit",
                custom_id="edit_btn",
            ),
            discord.ui.Button(
                style=discord.ButtonStyle.danger,
                label="Remove",
                custom_id="remove_btn",
            ),
        ),
        accent_colour=discord.Colour(16777215),
    )

    async def create_btn(self, interaction: discord.Interaction) -> None:
        await self._ensure_schema()
        await interaction.response.send_modal(PresetModal())

    async def edit_btn(self, interaction: discord.Interaction) -> None:
        await self._ensure_schema()
        bot: Aerith = interaction.client
        rows = await bot.db.fetchall(
            "SELECT id, title, uses, created_at FROM presets WHERE user_id = %s ORDER BY title",
            interaction.user.id,
        )
        if not rows:
            await interaction.response.send_message("You have no presets to edit.", ephemeral=True)
            return
        view = PresetListView(bot, rows, mode="edit")
        await interaction.response.send_message(view=view, ephemeral=True)

    async def remove_btn(self, interaction: discord.Interaction) -> None:
        await self._ensure_schema()
        bot: Aerith = interaction.client
        rows = await bot.db.fetchall(
            "SELECT id, title, uses, created_at FROM presets WHERE user_id = %s ORDER BY title",
            interaction.user.id,
        )
        if not rows:
            await interaction.response.send_message("You have no presets to remove.", ephemeral=True)
            return
        view = PresetListView(bot, rows, mode="remove")
        await interaction.response.send_message(view=view, ephemeral=True)


class PresetListView(discord.ui.LayoutView):
    def __init__(self, bot: Aerith, rows: list, mode: str) -> None:
        super().__init__(timeout=180)
        self.bot = bot
        self.mode = mode
        emoji = "✏️" if mode == "edit" else "🚮"
        title = "Edit a preset" if mode == "edit" else "Delete a preset"
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    content=f"## `{emoji}` {title}\nselect one of your presets below."
                ),
                discord.ui.Separator(
                    visible=True, spacing=discord.SeparatorSpacing.small
                ),
                accent_colour=discord.Colour(16777215),
            )
        )
        for pid, ptitle, uses, created_at in rows:
            created = created_at.strftime("%Y-%m-%d %H:%M") if created_at else "unknown"
            btn = discord.ui.Button(
                style=discord.ButtonStyle.primary
                if mode == "edit"
                else discord.ButtonStyle.danger,
                emoji="✏️" if mode == "edit" else "🗑️",
                custom_id=f"{mode}_{pid}",
            )
            btn.callback = self.make_callback(pid)
            self.add_item(
                discord.ui.Container(
                    discord.ui.Section(
                        discord.ui.TextDisplay(
                            content=f"{ptitle}\n-# uses: {uses} | created: {created}"
                        ),
                        accessory=btn,
                    ),
                    accent_colour=discord.Colour(16777215),
                )
            )

    def make_callback(self, pid: int):
        async def callback(interaction: discord.Interaction) -> None:
            bot: Aerith = interaction.client
            row = await bot.db.fetchone(
                "SELECT id, title, content, uses, created_at FROM presets WHERE id = %s AND user_id = %s",
                pid,
                interaction.user.id,
            )
            if row is None:
                await interaction.response.send_message("Preset not found.", ephemeral=True)
                return
            if self.mode == "edit":
                await interaction.response.send_modal(
                    PresetModal(existing={"id": row[0], "title": row[1], "content": row[2]})
                )
            else:
                await bot.db.execute(
                    "DELETE FROM presets WHERE id = %s AND user_id = %s",
                    pid,
                    interaction.user.id,
                )
                await interaction.response.approve(
                    "Preset deleted successfully.", ephemeral=True
                )

        return callback


async def _ensure_schema(bot: Aerith) -> None:
    await bot.db.execute(
        """
        CREATE TABLE IF NOT EXISTS presets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id BIGINT NOT NULL,
            title VARCHAR(100) NOT NULL,
            content TEXT NOT NULL,
            uses INT DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_user_id (user_id)
        )
        """
    )


class Preset(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot

    @app_commands.command(name="setpresetmsg", description="Manage your custom preset messages.")
    async def setpresetmsg(self, interaction: discord.Interaction) -> None:
        await _ensure_schema(self.bot)
        await interaction.response.send_message(view=Components(self.bot), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await _ensure_schema(bot)
    await bot.add_cog(Preset(bot))
