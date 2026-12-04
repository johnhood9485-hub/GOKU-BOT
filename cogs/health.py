from __future__ import annotations

import discord
from discord.ext import commands


class Health(commands.Cog):
    """Small diagnostics command for Quaxly/512 MB hosting."""

    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="status", description="Check DORAEMON health, database and loaded features.")
    async def status(self, ctx: commands.Context):
        failed = getattr(self.bot, "failed_extensions", {}) or {}
        try:
            db = await self.bot.db_latency
        except Exception as exc:
            db = f"error: {type(exc).__name__}"
        prefix_count = sum(1 for _ in self.bot.walk_commands())
        slash_count = len(self.bot.tree.get_commands())
        embed = discord.Embed(title="🟢 DORAEMON Status", color=self.bot.color)
        embed.add_field(name="Bot latency", value=f"{self.bot.latency * 1000:.1f} ms")
        embed.add_field(name="Database", value=db)
        embed.add_field(name="Prefix commands", value=str(prefix_count))
        embed.add_field(name="Slash commands", value=str(slash_count))
        embed.add_field(name="Guilds", value=f"{len(self.bot.guilds):,}")
        if failed:
            details = "\n".join(f"• `{name}` — `{type(err).__name__}`" for name, err in failed.items())
            embed.add_field(name="⚠️ Failed extensions", value=details[:1024], inline=False)
        else:
            embed.add_field(name="Extensions", value="All configured extensions loaded.", inline=False)
        await ctx.reply(embed=embed)


async def setup(bot):
    await bot.add_cog(Health(bot))
