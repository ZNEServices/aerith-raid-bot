from __future__ import annotations

import random
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from framework.aerith import Aerith

DATA_DIR = Path(__file__).resolve().parent.parent / "framework" / "data"
THUG_FILE = DATA_DIR / "thug.txt"


def _load_thugs() -> list[str]:
    return [line.strip() for line in THUG_FILE.read_text().splitlines() if line.strip()]


class ThugView(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=180)
        button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label="Spam",
            custom_id="spam_btn",
        )
        button.callback = self.spam
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(content="-# **Click the button below to start thug!**"),
                discord.ui.TextDisplay(content="-# spams **5 messages**, each with **3 random thugs** and @everyone"),
                discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                discord.ui.ActionRow(button),
                accent_colour=discord.Colour(16777215),
            )
        )

    async def spam(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        thugs = _load_thugs()
        bot: Aerith = interaction.client
        url = f"https://discord.com/api/webhooks/{interaction.application_id}/{interaction.token}"
        for _ in range(5):
            picks = random.sample(thugs, min(3, len(thugs)))
            content = "# @everyone " + " ".join(picks)
            payload = {
                "content": content,
                "allowed_mentions": {"parse": ["everyone", "roles", "users"]},
            }
            await bot.session.post(url, json=payload)


class Thug(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot

    @app_commands.command(name="thug", description="thug the server.")
    async def thug(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            view=ThugView(),
            ephemeral=True,
        )
        original = await interaction.original_response()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Thug(bot))
