from __future__ import annotations

import time

import discord
import psutil
from discord import app_commands
from discord.ext import commands

from framework import config as bot_config
from framework.aerith import Aerith


class AboutView(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=180)
        process = psutil.Process()
        ram_mib = process.memory_info().rss / (1024 * 1024)
        cpu_percent = psutil.cpu_percent()
        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    content="about **FluxRaider** (aerith.lat)\ncreated and maintained by [AerithServices](https://github.com/AerithServices)"
                ),
                discord.ui.TextDisplay(
                    content=(
                        f"bot ver: v2 \"velvet\"\n"
                        f"ram: **{ram_mib:.2f} MiB**\n"
                        f"cpu: **{cpu_percent:.1f}%**\n"
                        f"dpy ver: **{discord.__version__}**\n"
                    )
                ),
                accent_colour=discord.Colour(16777215),
            )
        )


def _in_main_server(interaction: discord.Interaction) -> bool:
    return interaction.guild_id == int(bot_config.SERVER.main_server)


class Misc(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot

    @app_commands.command(name="about", description="shows bot information")
    async def about(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=not _in_main_server(interaction))
        await interaction.followup.send(
            view=AboutView(), ephemeral=not _in_main_server(interaction)
        )

    @app_commands.command(name="ping", description="shows bot latency")
    async def ping(self, interaction: discord.Interaction) -> None:
        bot: Aerith = interaction.client
        start = time.perf_counter()
        await interaction.response.defer(ephemeral=not _in_main_server(interaction))
        rest_ms = (time.perf_counter() - start) * 1000
        websocket_ms = bot.latency * 1000
        await interaction.followup.send(
            f"{websocket_ms:.1f}ms Websocket | {rest_ms:.1f}ms Rest",
            ephemeral=not _in_main_server(interaction),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Misc(bot))
