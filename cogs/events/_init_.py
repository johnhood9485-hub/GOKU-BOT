from __future__ import annotations
import traceback
import discord
from discord.ext import commands


def _root_error(error):
    return getattr(error, "original", error)

class StableEvents(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @commands.Cog.listener()
    async def on_app_command_error(self, interaction: discord.Interaction, error: Exception):
        root = _root_error(error)
        print(f"[DORAEMON] Slash command error: {type(root).__name__}: {root}")
        traceback.print_exception(type(root), root, root.__traceback__)
        msg = f"❌ Command error: `{type(root).__name__}`"
        if isinstance(root, discord.Forbidden):
            msg += " — I am missing a Discord permission."
        elif isinstance(root, commands.MissingPermissions):
            msg += " — you do not have permission to use this command."
        elif isinstance(root, commands.BotMissingPermissions):
            msg += " — I am missing a required permission."
        elif isinstance(root, commands.MissingRequiredArgument):
            msg += f" — missing `{root.param.name}`."
        elif isinstance(root, discord.HTTPException):
            msg += f" — Discord API rejected the request (HTTP {root.status}, code {root.code}). Check bot permissions, channel access, and invalid/deleted custom emojis."
        try:
            if interaction.response.is_done():
                await interaction.followup.send(msg, ephemeral=True)
            else:
                await interaction.response.send_message(msg, ephemeral=True)
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.CommandNotFound): return
        root = _root_error(error)
        print(f"[DORAEMON] Prefix command error: {type(root).__name__}: {root}")
        traceback.print_exception(type(root), root, root.__traceback__)
        if isinstance(root, commands.MissingPermissions): msg = "You do not have permission to use this command."
        elif isinstance(root, commands.BotMissingPermissions): msg = "I am missing the required Discord permissions."
        elif isinstance(root, commands.MissingRequiredArgument): msg = f"Missing argument: `{root.param.name}`."
        elif isinstance(root, commands.CommandOnCooldown): msg = f"Please wait `{root.retry_after:.1f}s`."
        elif isinstance(root, discord.Forbidden): msg = "I am missing a required Discord permission."
        else: msg = f"Command error: `{type(root).__name__}`"
        try: await ctx.reply(f"❌ {msg}")
        except Exception: pass

async def setup(bot): await bot.add_cog(StableEvents(bot))
