from __future__ import annotations
import discord
from discord.ext import commands

class StableMisc(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @commands.hybrid_command(name="ping", description="Show bot and database latency.")
    async def ping(self, ctx):
        ms = round(self.bot.latency * 1000, 2)
        try: db = await self.bot.db_latency
        except Exception: db = "unavailable"
        embed = self.bot.embed(ctx, title="🏓 DORAEMON Ping", description=f"**Bot latency:** `{ms} ms`\n**Database latency:** `{db}`")
        if self.bot.user:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(name="about", aliases=["stats"], description="Show DORAEMON status and statistics.")
    async def about(self, ctx):
        e = discord.Embed(title="🤖 DORAEMON", description="PUBG MOBILE / BGMI esports Discord bot.", color=self.bot.color)
        e.add_field(name="Servers", value=str(len(self.bot.guilds)))
        e.add_field(name="Users cached", value=str(len(self.bot.users)))
        e.add_field(name="Latency", value=f"{round(self.bot.latency * 1000, 2)} ms")
        e.add_field(name="Prefix", value=self.bot.config.PREFIX)
        e.add_field(name="Prefix commands", value=str(len(list(self.bot.walk_commands()))))
        e.add_field(name="Slash commands", value=str(len(self.bot.tree.get_commands())))
        await ctx.reply(embed=e)

    @commands.hybrid_command(name="source", aliases=["src"], description="Show the project source link.")
    async def source(self, ctx): await ctx.reply("DORAEMON source: https://github.com/quotientbot/DORAEMON-Bot")

    @commands.hybrid_command(name="invite", aliases=["inv"], description="Get the bot invite link.")
    async def invite(self, ctx):
        url = self.bot.config.BOT_INVITE or f"https://discord.com/oauth2/authorize?client_id={self.bot.user.id}&scope=bot%20applications.commands&permissions=8"
        await ctx.reply(url)

    @commands.hybrid_command(name="setup", aliases=["qsetup"], description="Initialize DORAEMON for this server.")
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def setup_cmd(self, ctx):
        from models import Guild
        g, _ = await Guild.get_or_create(guild_id=ctx.guild.id)
        self.bot.cache.guild_data[ctx.guild.id] = {"prefix": g.prefix, "color": g.embed_color or self.bot.color, "footer": g.embed_footer or self.bot.config.FOOTER}
        await ctx.reply("✅ DORAEMON setup complete for **PUBG MOBILE / BGMI**.")

    @commands.hybrid_command(name="vote", description="Show voting information.")
    async def vote(self, ctx): await ctx.reply("🗳️ Voting rewards can be configured for your DORAEMON deployment.")

    @commands.hybrid_command(name="dashboard", description="Show the DORAEMON dashboard.")
    async def dashboard(self, ctx): await ctx.reply(f"https://quotientbot.xyz/dashboard/{ctx.guild.id}")

    @commands.hybrid_command(name="game", description="Show the supported game.")
    async def game(self, ctx): await ctx.reply("🎮 **PUBG MOBILE / BGMI**\nBuilt for scrims, tournaments, slots, room ID/password and esports management.")

    @commands.hybrid_command(name="report", description="Report a bug to the DORAEMON maintainers.")
    async def report(self, ctx, *, details: str):
        details = details.strip()
        if len(details) < 10:
            return await ctx.reply("Please include at least 10 characters describing the issue.")
        webhook_url = (self.bot.config.ERROR_LOG or "").strip()
        if not webhook_url:
            repo = (self.bot.config.REPOSITORY or "").strip()
            suffix = f"\nRepository: {repo}" if repo else ""
            return await ctx.reply("Bug reporting is not configured on this deployment. Please contact the bot administrator." + suffix)
        try:
            from discord import Webhook
            hook = Webhook.from_url(webhook_url, session=self.bot.session)
            embed = discord.Embed(title="DORAEMON Bug Report", description=details[:4000], color=self.bot.color)
            embed.add_field(name="Reporter", value=f"{ctx.author} (`{ctx.author.id}`)", inline=False)
            if ctx.guild:
                embed.add_field(name="Server", value=f"{ctx.guild.name} (`{ctx.guild.id}`)", inline=False)
            embed.add_field(name="Channel", value=f"`{ctx.channel.id}`", inline=True)
            await hook.send(embed=embed, username="DORAEMON Reports", allowed_mentions=discord.AllowedMentions.none())
        except Exception:
            return await ctx.reply("I couldn't submit the report. Please contact the bot administrator.")
        await ctx.reply("Your bug report was submitted to the DORAEMON maintainers. Thank you!")

    @commands.hybrid_command(name="contributors", description="Show where to view DORAEMON contributors.")
    async def contributors(self, ctx):
        repo = (self.bot.config.REPOSITORY or "").strip()
        if not repo:
            return await ctx.reply("The repository URL is not configured. Ask the bot administrator to set REPOSITORY in the environment.")
        url = repo.rstrip("/") + "/graphs/contributors"
        embed = discord.Embed(title="DORAEMON Contributors", description=f"View the repository contributor list: [Open contributors]({url})", color=self.bot.color)
        await ctx.reply(embed=embed)

async def setup(bot):
    await bot.add_cog(StableMisc(bot))
    # The legacy developer cog was present in source but never registered by this extension.
    from .dev import Dev
    await bot.add_cog(Dev(bot))
