from __future__ import annotations

from datetime import datetime, timedelta, timezone
import discord
from discord.ext import commands
from models import Guild
import config

PREMIUM_ROLE_NAME = "DORAEMON Premium"


async def ensure_premium_role(guild: discord.Guild) -> discord.Role | None:
    """<a:xt_arrow:1569527735221755934> Find or create the server Premium role, respecting Discord role hierarchy."""
    role_id = int(getattr(config, "PREMIUM_ROLE", 0) or 0)
    role = guild.get_role(role_id) if role_id else None
    if role is None:
        role = discord.utils.find(lambda r: r.name == PREMIUM_ROLE_NAME, guild.roles)
    if role is None:
        me = guild.me
        if me is None or not me.guild_permissions.manage_roles:
            return None
        role = await guild.create_role(name=PREMIUM_ROLE_NAME, colour=discord.Colour.gold(), reason="DORAEMON Premium role")
    return role


async def sync_premium_role(guild: discord.Guild, enabled: bool, member: discord.Member | None = None) -> discord.Role | None:
    role = await ensure_premium_role(guild)
    if role is None:
        return None
    target = member or guild.owner
    if target is None:
        return role
    me = guild.me
    if me is None or not me.guild_permissions.manage_roles or role >= me.top_role:
        return role
    if enabled:
        if role not in target.roles:
            await target.add_roles(role, reason="<a:xt_arrow:1569527735221755934> DORAEMON Premium sync")
    elif role in target.roles:
        await target.remove_roles(role, reason="<a:xt_arrow:1569527735221755934> DORAEMON Premium expired")
    return role


class PremiumCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.hybrid_command(name="pstatus", description="Check DORAEMON Premium status and role.")
    @commands.guild_only()
    async def pstatus(self, ctx: commands.Context):
        guild, _created = await Guild.get_or_create(guild_id=ctx.guild.id)
        role = ctx.guild.get_role(int(getattr(config, "PREMIUM_ROLE", 0) or 0)) or discord.utils.find(lambda r: r.name == PREMIUM_ROLE_NAME, ctx.guild.roles)
        state = "Active" if guild.is_premium else "Inactive"
        expiry = "Lifetime" if guild.premium_end_time is None else str(guild.premium_end_time)
        role_text = role.mention if role else "Not configured"
        await ctx.reply(f"<a:emoji_72:1567962754344558724> Premium: **{state}**\nExpires: `{expiry}`\nPremium role: {role_text}")

    @commands.hybrid_command(name="premium", description="View DORAEMON Premium features.")
    async def premium(self, ctx):
        await ctx.reply("<a:emoji_72:1567962754344558724> **DORAEMON Premium**\nUnlimited esports setup, advanced scrims/tournaments, premium community features and Premium role sync.")
   
    @commands.command(name="prefresh")
    @commands.guild_only()
    @commands.is_owner()
    @commands.bot_has_permissions(embed_links=True, manage_roles=True)
    async def dprefresh(self, ctx: commands.Context):
        """Owner-only: activate lifetime Premium in the configured DORAEMON Admin server."""
        if ctx.guild is None:
            return await ctx.send("<a:error:1569904671450075146> Use this command inside a server.")

        admin_guild_id = int(getattr(config, "SERVER_ID", 0) or 0)
        if not admin_guild_id or ctx.guild.id != admin_guild_id:
            return await ctx.send("<a:error:1569904671450075146> This command only works in the configured DORAEMON Admin server.")

        status = await ctx.send("<a:pubg:1567774264000647248> Refreshing DORAEMON Premium and syncing the Premium role...")
        try:
            role = await sync_premium_role(ctx.guild, True, ctx.author)
            if role is None:
                return await status.edit(content=(
                    "<a:error:1569904671450075146> Could not find or create the Premium role. Check the bot's **Manage Roles** permission."
                ))

            me = ctx.guild.me
            if me is None or not me.guild_permissions.manage_roles or role >= me.top_role:
                return await status.edit(content=(
                    "<a:error:1569904671450075146> Role hierarchy problem. Give the bot **Manage Roles** and move its highest role "
                    "above the DORAEMON Premium role."
                ))

            record, _created = await Guild.get_or_create(guild_id=admin_guild_id)
            record.is_premium = True
            record.premium_end_time = None  # None represents lifetime Premium in this project.
            record.made_premium_by = ctx.author.id
            record.premium_notified = False
            await record.save(update_fields=[
                "is_premium", "premium_end_time", "made_premium_by", "premium_notified"
            ])

            if role not in ctx.author.roles:
                await ctx.author.add_roles(role, reason="DORAEMON lifetime Premium activation")

            embed = discord.Embed(
                title="<a:emoji_72:1567962754344558724> DORAEMON Premium Activated",
                description=(
                    f"<a:tick_tick:1567774293117509727> **Admin server:** {ctx.guild.name}\n"
                    "<a:tick_tick:1567774293117509727> **Premium status:** Active\n"
                    f"<a:tick_tick:1567774293117509727> **Premium role:** {role.mention}\n"
                    f"<a:tick_tick:1567774293117509727> **Granted to:** {ctx.author.mention}\n"
                    "<a:tick_tick:1567774293117509727> **Duration:** Lifetime"
                ),
                color=discord.Color.gold(),
            )
            if self.bot.user:
                embed.set_thumbnail(url=self.bot.user.display_avatar.url)
            embed.set_footer(text="DORAEMON • PUBG MOBILE / BGMI")
            await status.edit(content=None, embed=embed)
        except discord.Forbidden:
            await status.edit(content=(
                "<a:error:1569904671450075146> Discord denied the role update. Check **Manage Roles** and move the bot's highest role "
                "above the Premium role."
            ))
        except discord.HTTPException as exc:
            await status.edit(content=f"<a:error:1569904671450075146> Discord role error: `{type(exc).__name__}: {exc}`")
        except Exception as exc:
            print(f"[Premium] prefresh failed: {type(exc).__name__}: {exc}")
            await status.edit(content=f"<a:error:1569904671450075146> Premium refresh failed: `{type(exc).__name__}: {exc}`")
async def setup(bot):
    await bot.add_cog(PremiumCog(bot))
