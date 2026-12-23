from __future__ import annotations

import random
from ipaddress import IPv4Address, IPv6Address

import discord
from discord import app_commands
from discord.ext import commands

FORTUNE_500_COMPANIES = [
    "Walmart", "Amazon", "Apple", "ExxonMobil", "CVS Health", "UnitedHealth Group",
    "Berkshire Hathaway", "McKesson", "AmerisourceBergen", "Alphabet", "Microsoft",
    "Chevron", "Costco", "Kroger", "Home Depot", "AT&amp;T", "Procter &amp; Gamble",
    "Ford", "General Motors", "JPMorgan Chase", "Verizon", "Goldman Sachs",
    "Bank of America", "Wells Fargo", "Johnson &amp; Johnson", "Comcast", "Meta",
    "Citigroup", "Coca-Cola", "PepsiCo", "Target", "Nike", "Disney", "Disney+",
    "Netflix", "Tesla", "Intel", "AMD", "NVIDIA", "Cisco", "Oracle", "IBM",
    "Adobe", "Salesforce", "Uber", "Lyft", "Airbnb", "Starbucks", "McDonald's",
    "Pfizer", "Moderna", "Boeing", "Lockheed Martin", "Raytheon",
    "General Electric", "Honeywell", "Caterpillar", "Union Pacific", "FedEx",
    "UPS", "American Express", "Visa", "Mastercard", "PayPal", "Square",
    "Abbott", "Merck", "Eli Lilly", "AbbVie", "Bristol Myers Squibb",
]


def _random_ipv4() -> str:
    return str(IPv4Address(random.randint(0, 0xFFFFFFFF)))


def _random_ipv6() -> str:
    return str(IPv6Address(random.getrandbits(128)))


from framework import config as bot_config
from framework.aerith import Aerith
from framework.tools.core import raid


class FakeNitroView(discord.ui.LayoutView):
    def __init__(self, bot: Aerith) -> None:
        super().__init__(timeout=180)
        self.bot = bot

        claim_button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label="Claim",
            custom_id="claim_nitro",
        )
        claim_button.callback = self.claim

        self.add_item(
            discord.ui.Container(
                discord.ui.Section(
                    f"## You've been gifted a subscription!\n**{bot.user.name}** has gifted you Nitro for **1 month**!\n-# Expires in 48 Hours",
                    accessory=discord.ui.Thumbnail(
                        "https://cdn3.emoji.gg/emojis/126620-nitro.gif",
                    ),
                ),
                discord.ui.ActionRow(claim_button),
                accent_colour=discord.Colour(16777215),
            )
        )

    async def claim(self, interaction: discord.Interaction) -> None:
        bot: Aerith = interaction.client
        content = f"# @everyone {interaction.user.mention} RAIDED THE SERVER {bot_config.SERVER.invite}"
        await interaction.response.defer()
        await raid(interaction.application_id, interaction.token, content)


class FakeIPView(discord.ui.LayoutView):
    def __init__(self, user: discord.User | discord.Member) -> None:
        super().__init__(timeout=180)
        company = random.choice(FORTUNE_500_COMPANIES)
        trace_id = f"#{random.choice('ABCDEFG')}-{random.randint(100, 999)}"
        self.add_item(
            discord.ui.Container(
                discord.ui.Section(
                    discord.ui.TextDisplay(content="## Data Breach Notification"),
                    discord.ui.TextDisplay(
                        content=(
                            f"Your network signature has been matched with compromised assets from the **{company}** data breach. "
                            "your connection details have been logged for analysis."
                        )
                    ),
                    accessory=discord.ui.Thumbnail(
                        media=user.display_avatar.url,
                    ),
                ),
                discord.ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
                discord.ui.TextDisplay(
                    content=f"Source of compromise: `{company}`\nTrace-ID: `{trace_id}`"
                ),
                discord.ui.TextDisplay(
                    content=(
                        "**Exposed IP Addresses**\n"
                        f"IPV4: ```{_random_ipv4()}```\n"
                        f"IPV6: ```{_random_ipv6()}```"
                    )
                ),
                accent_colour=discord.Colour(16777215),
            )
        )


class FakeNitro(commands.Cog):
    def __init__(self, bot: Aerith) -> None:
        self.bot = bot

    @app_commands.command(name="fakeip", description="send a fake data breach notification.")
    @app_commands.describe(user="The user to fake-breach")
    async def fakeip(
        self,
        interaction: discord.Interaction,
        user: discord.User | discord.Member | None = None,
    ) -> None:
        target = user or interaction.user
        await interaction.response.send_message(
            "Sending your message...", ephemeral=True
        )
        message = await interaction.followup.send(view=FakeIPView(target))
        if hasattr(self.bot, "_tracked_messages"):
            self.bot._tracked_messages.append(message)
        else:
            self.bot._tracked_messages = [message]

    @app_commands.command(name="fakenitro", description="send a fake nitro gift that raids the server.")
    @app_commands.describe(preset="Choose one of your custom presets")
    async def fakenitro(
        self,
        interaction: discord.Interaction,
        preset: int | None = None,
    ) -> None:
        bot: Aerith = interaction.client
        await interaction.response.send_message(
            "Sending your message...", ephemeral=True
        )
        message = await interaction.followup.send(view=FakeNitroView(bot))
        if hasattr(self.bot, "_tracked_messages"):
            self.bot._tracked_messages.append(message)
        else:
            self.bot._tracked_messages = [message]


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(FakeNitro(bot))
