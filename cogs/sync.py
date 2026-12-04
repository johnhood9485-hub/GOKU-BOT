"""DORAEMON command registry maintenance.

There is intentionally exactly ONE command named ``sync`` in this project.
It is a hybrid command, so both ``d sync ...`` and ``/sync ...`` work.
"""
from __future__ import annotations

import discord
from discord.ext import commands


class CommandSync(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(
        name="sync",
        description="Sync current slash commands and remove stale commands.",
    )
    @commands.is_owner()
    async def sync(self, ctx: commands.Context, scope: str = "global"):
        scope = (scope or "global").strip().lower()
        if scope not in {"global", "guild", "clear"}:
            return await ctx.reply("Usage: `d sync global`, `d sync guild`, or `d sync clear`.", ephemeral=bool(ctx.interaction))

        try:
            if scope == "clear":
                if ctx.guild is None:
                    return await ctx.reply("Run `d sync clear` inside a server.", ephemeral=bool(ctx.interaction))
                self.bot.tree.clear_commands(guild=ctx.guild)
                await self.bot.tree.sync(guild=ctx.guild)
                return await ctx.reply("✅ Guild-only slash commands cleared.", ephemeral=bool(ctx.interaction))

            if scope == "guild":
                if ctx.guild is None:
                    return await ctx.reply("Run `d sync guild` inside a server.", ephemeral=bool(ctx.interaction))
                # Do NOT copy global commands into the guild. That creates a second
                # copy of every slash command when global commands already exist.
                self.bot.tree.clear_commands(guild=ctx.guild)
                synced = await self.bot.tree.sync(guild=ctx.guild)
                return await ctx.reply(f"🧹 Guild-only slash commands removed: **{len(synced)}** remaining.", ephemeral=bool(ctx.interaction))

            synced = await self.bot.tree.sync()
            return await ctx.reply(
                f"✅ Global sync complete: **{len(synced)}** current commands. Stale commands were removed.",
                ephemeral=bool(ctx.interaction),
            )
        except discord.HTTPException as exc:
            return await ctx.reply(
                f"❌ Discord rejected the sync: `{exc}`. Check the bot token and `applications.commands` scope.",
                ephemeral=bool(ctx.interaction),
            )


async def setup(bot):
    await bot.add_cog(CommandSync(bot))
