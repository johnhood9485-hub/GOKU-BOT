from __future__ import annotations

import typing as T

if T.TYPE_CHECKING:
    from core import DORAEMON

import discord
from discord.app_commands import AppCommandError

from core import Cog

__all__ = ("InteractionErrors",)


class InteractionErrors(Cog):
    def __init__(self, bot: DORAEMON):
        self.bot = bot
        self.bot.tree.interaction_check = self.global_interaction_check
        self.bot.tree.on_error = self.on_app_command_error

    async def global_interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild_id:
            await interaction.response.send_message(
                embed=discord.Embed(
                    color=discord.Color.red(),
                    description="Application commands can not be used in Private Messages.",
                ),
                ephemeral=True,
            )

            return False

        return True

    async def on_app_command_error(self, interaction: discord.Interaction, error: AppCommandError):
        """Log application-command failures and always acknowledge the interaction."""
        import traceback

        root = getattr(error, "original", error)
        print(f"[DORAEMON] Application command failed: {type(root).__name__}: {root}")
        traceback.print_exception(type(root), root, root.__traceback__)

        # Unknown/expired interactions cannot be answered, but all other failures
        # must receive an initial response or follow-up to avoid Discord timeouts.
        if isinstance(root, discord.NotFound):
            return

        message = f"❌ **{type(root).__name__}** while running this command. The full traceback was written to the hosting console."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except (discord.HTTPException, discord.NotFound):
            pass
