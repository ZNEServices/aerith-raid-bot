from __future__ import annotations

import datetime
import discord
from discord import app_commands
from discord.ext import commands

from framework import config as bot_config
from framework.aerith import Aerith
from framework.tools.core import raid


# -- Autocomplete -------------------------------------------------------------

async def preset_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[int]]:
    bot: Aerith = interaction.client
    rows = await bot.db.fetchall(
        "SELECT id, title FROM presets WHERE user_id = %s ORDER BY title",
        interaction.user.id,
    )
    choices = [
        app_commands.Choice(name=title, value=pid)
        for pid, title in rows
        if current.lower() in title.lower()
    ]
    return choices[:25]


# -- Views ---------------------------------------------------------------------

class RaidView(discord.ui.LayoutView):
    def __init__(self, message: str, preset_label: str, preset_id: int | None = None) -> None:
        super().__init__(timeout=180)
        self.message = message
        self.preset_id = preset_id

        button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label="Spam",
            custom_id="spam_btn",
        )
        button.callback = self.spam
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(content="-# **Click the button below to start spam!**"),
                discord.ui.TextDisplay(content=f"-# using the **{preset_label}** preset"),
                discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                discord.ui.ActionRow(button),
                accent_colour=discord.Colour(16777215),
            )
        )

    async def spam(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        if self.preset_id is not None:
            bot: Aerith = interaction.client
            await bot.db.execute(
                "UPDATE presets SET uses = uses + 1 WHERE id = %s",
                self.preset_id,
            )
        await raid(interaction.application_id, interaction.token, self.message)


class BlameView(discord.ui.LayoutView):
    def __init__(self, user: discord.User) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    content=f"## `✅` Raid Complete\n{user.mention}'s raid operation has been **completed**!"
                ),
                accent_colour=discord.Colour(16777215),
            )
        )


# -- Cog -----------------------------------------------------------------------

class Raid(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot
        self._sent_messages: list[discord.Message] = []

    @app_commands.command(name="raid", description="raid the server.")
    @app_commands.describe(preset="Choose one of your custom presets")
    @app_commands.autocomplete(preset=preset_autocomplete)
    async def raid(
        self,
        interaction: discord.Interaction,
        preset: int | None = None,
    ) -> None:
        bot: Aerith = interaction.client
        message = bot_config.SERVER.message
        label = "default"
        preset_id = None
        if preset is not None:
            row = await bot.db.fetchone(
                "SELECT title, content FROM presets WHERE id = %s AND user_id = %s",
                preset,
                interaction.user.id,
            )
            if row is not None:
                label, message = row[0], row[1]
                preset_id = preset

        await interaction.response.send_message(
            view=RaidView(message=message, preset_label=label, preset_id=preset_id),
            ephemeral=True,
        )
        original = await interaction.original_response()
        self._track_message(original)

    @app_commands.command(name="say", description="say something through the bot.")
    @app_commands.describe(text="The message to send", ghost="Send and delete instantly")
    async def say(
        self,
        interaction: discord.Interaction,
        text: str,
        ghost: bool = False,
    ) -> None:
        await interaction.response.send_message(
            f"Sending your message...", ephemeral=True
        )
        message = await interaction.followup.send(text)
        self._track_message(message)
        if ghost:
            await message.delete()

    @app_commands.command(name="blame", description="blame someone for raiding.")
    @app_commands.describe(user="The user to blame")
    async def blame(
        self,
        interaction: discord.Interaction,
        user: discord.User,
    ) -> None:
        await interaction.response.send_message(
            f"Sending your message...", ephemeral=True
        )
        message = await interaction.followup.send(view=BlameView(user))
        self._track_message(message)

    def _track_message(self, message: discord.Message) -> None:
        self._sent_messages.append(message)
        cutoff = discord.utils.utcnow() - datetime.timedelta(minutes=15)
        self._sent_messages = [
            m for m in self._sent_messages if m.created_at >= cutoff
        ]

    async def _purge_tracked(self, interaction: discord.Interaction) -> int:
        deleted = 0
        remaining = []
        for message in self._sent_messages:
            try:
                await message.delete()
                deleted += 1
            except discord.HTTPException:
                remaining.append(message)
        self._sent_messages = remaining
        return deleted

    @app_commands.command(name="purge", description="delete your bot messages.")
    async def purge(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        cutoff = discord.utils.utcnow() - datetime.timedelta(minutes=15)
        self._sent_messages = [
            m for m in self._sent_messages if m.created_at >= cutoff
        ]
        to_delete = self._sent_messages[:50]
        self._sent_messages = self._sent_messages[50:]
        deleted = 0
        for message in to_delete:
            try:
                await message.delete()
                deleted += 1
            except discord.HTTPException:
                pass
        await interaction.followup.send(f"Purged **{deleted}** message(s).", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Raid(bot))
