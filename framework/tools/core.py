import asyncio

import aiohttp
import discord

from framework import config as bot_config


async def raid(webhook_id: str, token: str, content: str = "") -> list[int]:
    url = f"https://discord.com/api/webhooks/{webhook_id}/{token}"
    payload = {"content": content, "allowed_mentions": {"parse": ["everyone", "roles", "users"]}}
    async with aiohttp.ClientSession() as session:
        tasks = [asyncio.create_task(session.post(url, json=payload)) for _ in range(5)]
        responses = await asyncio.gather(*tasks)
        return [response.status for response in responses]


_ALLOWED_IN_MAIN_SERVER = {"about", "ping"}


async def block_main_server(interaction: discord.Interaction) -> bool:
    """Interaction check that blocks all commands ran in the main server."""
    if interaction.guild_id == int(bot_config.SERVER.main_server):
        if interaction.command and interaction.command.name in _ALLOWED_IN_MAIN_SERVER:
            return True
        await interaction.send("no", ephemeral=False)
        return False
    return True
