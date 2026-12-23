import discord
from discord import app_commands
from discord.ext import commands

from framework import config as bot_config


class GhostpingView(discord.ui.LayoutView):
    def __init__(self, user: discord.User | None) -> None:
        super().__init__(timeout=180)
        self.user = user

        user_button = discord.ui.Button(
            style=discord.ButtonStyle.primary,
            label=f"Ghostping {user.display_name if user else 'User'}",
            emoji=discord.PartialEmoji.from_str("<:trollface:1552750948978528266>"),
            custom_id="gp_user",
            disabled=user is None,
        )
        user_button.callback = self.ghostping_user

        everyone_button = discord.ui.Button(
            style=discord.ButtonStyle.danger,
            label="Ghostping Everyone",
            emoji=discord.PartialEmoji.from_str(bot_config.EMOJIS.plead),
            custom_id="gp_everyone",
        )
        everyone_button.callback = self.ghostping_everyone

        self.add_item(
            discord.ui.Container(
                discord.ui.TextDisplay(
                    content="-# **Click the button below to ghostping the user or everyone**"
                ),
                discord.ui.ActionRow(user_button, everyone_button),
                accent_colour=discord.Colour(16777215),
            )
        )

    async def _ghostping(
        self,
        interaction: discord.Interaction,
        content: str,
        mentions: discord.AllowedMentions,
    ) -> None:
        await interaction.response.defer()
        message = await interaction.channel.send(content, allowed_mentions=mentions)
        await message.delete()

    async def ghostping_user(self, interaction: discord.Interaction) -> None:
        await self._ghostping(
            interaction,
            self.user.mention,
            discord.AllowedMentions(users=[self.user], everyone=False, roles=False),
        )

    async def ghostping_everyone(self, interaction: discord.Interaction) -> None:
        await self._ghostping(
            interaction,
            "@everyone",
            discord.AllowedMentions(users=False, everyone=True, roles=False),
        )


class Ghostping(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ghostping", description="Ghostping a user or everyone.")
    @app_commands.describe(user="The user to ghostping")
    async def ghostping(
        self,
        interaction: discord.Interaction,
        user: discord.User | None = None,
    ) -> None:
        await interaction.response.send_message(view=GhostpingView(user), ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Ghostping(bot))
