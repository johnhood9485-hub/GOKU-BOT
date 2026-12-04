"""Owner-only slash command for persistent Discord presence status."""
from __future__ import annotations

import json
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands


class BotStatus(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.path = Path(__file__).resolve().parents[1] / "data" / "bot_status.json"

    @app_commands.command(name="botstatus", description="Change the bot's online presence status")
    @app_commands.describe(status="Choose the bot's Discord presence status")
    @app_commands.choices(status=[
        app_commands.Choice(name="Online", value="online"),
        app_commands.Choice(name="Idle", value="idle"),
        app_commands.Choice(name="Do Not Disturb", value="dnd"),
        app_commands.Choice(name="Invisible", value="invisible"),
    ])
    async def botstatus(self, interaction: discord.Interaction, status: app_commands.Choice[str]):
        if not await self.bot.is_owner(interaction.user):
            return await interaction.response.send_message("Only the bot owner can change the global bot status.", ephemeral=True)
        mapping = {
            "online": discord.Status.online,
            "idle": discord.Status.idle,
            "dnd": discord.Status.dnd,
            "invisible": discord.Status.invisible,
        }
        selected = status.value
        self.bot.runtime_status = selected
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"status": selected}, indent=2), encoding="utf-8")
        await self.bot.change_presence(status=mapping[selected])
        await interaction.response.send_message(f"✅ Bot status changed to **{status.name}**.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(BotStatus(bot))
