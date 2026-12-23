from __future__ import annotations

from typing import Any, Callable

import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from framework import config as bot_config
from framework.aerith import Aerith
from framework.tools.core import raid


class FarmPanel(discord.ui.LayoutView):
    def __init__(
        self,
        bot: Aerith,
        tokens: list[str] | None = None,
        message: discord.Message | None = None,
    ) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.message = message
        self.tokens = tokens if tokens is not None else []

        farm_button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label="Farm",
            custom_id="farm_btn",
        )
        farm_button.callback = self.farm

        more_button = discord.ui.Button(
            style=discord.ButtonStyle.secondary,
            label="More Buttons",
            custom_id="more_btn",
        )
        more_button.callback = self.more_buttons

        attack_button = discord.ui.Button(
            style=discord.ButtonStyle.danger,
            label="Attack",
            custom_id="attack_btn",
        )
        attack_button.callback = self.attack

        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    content=(
                        "## Interaction Raid Panel\nstore interaction tokens and raid from all of them at once.\n"
                        "-# Tokens expire **10 minutes** after being farmed.\n"
                        f"-# Tokens farmed: **{len(self.tokens)}** | Messages you can send: **{len(self.tokens) * 5}**"
                    )
                ),
                discord.ui.Separator(
                    visible=True, spacing=discord.SeparatorSpacing.small
                ),
                discord.ui.ActionRow(farm_button, more_button, attack_button),
                accent_colour=discord.Colour(16777215),
            )
        )

    async def farm(self, interaction: discord.Interaction) -> None:
        token = interaction.token
        if token not in self.tokens:
            self.tokens.append(token)
        await interaction.response.edit_message(view=self._updated_view())

    def _updated_view(self) -> "FarmPanel":
        return FarmPanel(self.bot, self.tokens.copy(), self.message)

    async def more_buttons(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        for _ in range(5):
            await interaction.followup.send(
                view=FarmButtonOnlyView(self.tokens, self.refresh_panel),
                ephemeral=True,
            )

    async def refresh_panel(self) -> None:
        await self.message.edit(view=self._updated_view())

    async def attack(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        if not self.tokens:
            await interaction.followup.send("No tokens farmed yet.", ephemeral=True)
            return
        message = f"# @everyone AERITH WAS HERE\n" + "\n" * 50 + bot_config.SERVER.invite
        tasks = []
        for token in self.tokens:
            for _ in range(5):
                tasks.append(raid(interaction.application_id, token, message))
        await asyncio.gather(*tasks)


class FarmButtonOnlyView(discord.ui.View):
    def __init__(
        self,
        tokens: list[str],
        on_farm: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__(timeout=300)
        self.tokens = tokens
        self.on_farm = on_farm

        farm_button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label="Farm",
            custom_id="farm_btn",
        )
        farm_button.callback = self.farm

        self.add_item(farm_button)

    async def farm(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        token = interaction.token
        if token not in self.tokens:
            self.tokens.append(token)
        if self.on_farm is not None:
            await self.on_farm()


class InteractionRaid(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot

    @app_commands.command(
        name="interaction-raid",
        description="farm interaction tokens and raid from all of them.",
    )
    @app_commands.describe(preset="Choose one of your custom presets")
    async def interaction_raid(
        self,
        interaction: discord.Interaction,
        preset: int | None = None,
    ) -> None:
        panel = FarmPanel(self.bot)
        await interaction.response.send_message(view=panel, ephemeral=True)
        panel.message = await interaction.original_response()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(InteractionRaid(bot))
