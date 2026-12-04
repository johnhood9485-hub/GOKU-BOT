from __future__ import annotations

from datetime import datetime, timedelta
from random import randint

import dateparser
import discord
import re
from discord.ext import commands

from core import Cog, Context
from models import BanLog, Guild, ReservedSlot, Scrim, BannedTeam
from utils import discord_timestamp, emote, plural


class PrefixScrims(Cog, name="Scrims"):
    """Prefix-only replacements for the former /scrims commands."""

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def _error(self, ctx, message: str):
        """Send an error for both prefix Context and slash Interaction calls."""
        if isinstance(ctx, discord.Interaction):
            if ctx.response.is_done():
                return await ctx.followup.send(message, ephemeral=True)
            return await ctx.response.send_message(message, ephemeral=True)
        if hasattr(ctx, "error"):
            return await ctx.error(message)
        # Some hybrid-command paths provide a plain discord.py Context rather
        # than the project's extended Context class. Keep those paths usable.
        return await ctx.send(message)

    async def _success(self, ctx, message: str):
        """Send a success response across custom and plain hybrid contexts."""
        if isinstance(ctx, discord.Interaction):
            if ctx.response.is_done():
                return await ctx.followup.send(message)
            return await ctx.response.send_message(message)
        # The project's extended Context provides success(), but discord.py's
        # plain Context (used by some hybrid invocation paths) does not.
        if hasattr(ctx, "success"):
            return await ctx.success(message)
        return await ctx.send(message)

    async def can_use(self, ctx: Context) -> bool:
        author = ctx.user if isinstance(ctx, discord.Interaction) else ctx.author
        if not any((author.guild_permissions.manage_guild, Scrim.is_ignorable(author))):
            await self._error(ctx, "You need `scrims-mod` role or `Manage Server` permission to use this command.")
            return False
        return True

    async def parse_time(self, value: str):
        parsed = dateparser.parse(
            value,
            settings={"TIMEZONE": "Asia/Kolkata", "RETURN_AS_TIMEZONE_AWARE": True},
        )
        if not parsed:
            return None
        while parsed <= self.bot.current_time:
            parsed += timedelta(days=1)
        return parsed

    @commands.hybrid_command(name="scrim-create", description="Create a scrim." )
    @commands.bot_has_guild_permissions(manage_channels=True, manage_roles=True, manage_messages=True)
    async def create(self, ctx: Context, registration_channel: discord.TextChannel, slotlist_channel: discord.TextChannel,
                     success_role: discord.Role, required_mentions: int, total_slots: int, *, open_time: str):
        """Create a scrim. Formerly /scrims create."""
        if not await self.can_use(ctx):
            return
        if not 1 <= total_slots <= 30 or not 0 <= required_mentions <= 5:
            return await self._error(ctx, "required_mentions must be 0-5 and total_slots must be 1-30.")
        if not await Guild.filter(pk=ctx.guild.id, is_premium=True).exists() and await Scrim.filter(guild_id=ctx.guild.id).count() >= 3:
            return await self._error(ctx, "Non-premium servers can create up to 3 scrims.")
        if await Scrim.filter(registration_channel_id=registration_channel.id).exists():
            return await self._error(ctx, f"A scrim already exists in {registration_channel.mention}.")
        for channel in (registration_channel, slotlist_channel):
            if channel.guild.id != ctx.guild.id:
                return await self._error(ctx, "Both channels must belong to this server.")
            perms = channel.permissions_for(ctx.me)
            if not (perms.manage_channels and perms.manage_roles and perms.view_channel and perms.send_messages):
                return await self._error(ctx, 
                    f"I need View Channel, Send Messages, Manage Channels and Manage Roles permissions in {channel.mention}."
                )
        if success_role.managed or success_role >= ctx.me.top_role or success_role >= ctx.author.top_role:
            return await self._error(ctx, "That success role cannot be managed by me or by you.")
        if any((success_role.permissions.manage_guild, success_role.permissions.administrator,
                success_role.permissions.manage_channels, success_role.permissions.manage_roles,
                success_role.permissions.kick_members, success_role.permissions.ban_members)):
            return await self._error(ctx, "The success role has dangerous permissions.")
        parsed = await self.parse_time(open_time)
        if not parsed:
            return await self._error(ctx, "Invalid open time. Example: `tomorrow 7pm`.")
        autoclean_time = self.bot.current_time.replace(hour=4, minute=30, second=0, microsecond=0) + timedelta(days=1)
        scrim = Scrim(registration_channel_id=registration_channel.id, slotlist_channel_id=slotlist_channel.id,
                      role_id=success_role.id, required_mentions=required_mentions, total_slots=total_slots,
                      open_time=parsed, host_id=ctx.author.id, autoclean_time=autoclean_time, guild_id=ctx.guild.id)
        try:
            await scrim.setup_logs()
            await scrim.save()
            await self.bot.reminders.create_timer(scrim.open_time, "scrim_open", scrim_id=scrim.id)
            await self.bot.reminders.create_timer(scrim.autoclean_time, "autoclean", scrim_id=scrim.id)
        except Exception as exc:
            # Do not hide the actual cause from the server admin.
            import traceback
            traceback.print_exc()
            return await self._error(ctx, f"Scrim creation failed ({type(exc).__name__}): {str(exc)[:1200]}")
        embed = discord.Embed(color=discord.Color.green(), title="Scrim created successfully!")
        embed.add_field(name="Registration", value=registration_channel.mention)
        embed.add_field(name="Slotlist", value=slotlist_channel.mention)
        embed.add_field(name="Success Role", value=success_role.mention)
        embed.add_field(name="Required Mentions", value=str(required_mentions))
        embed.add_field(name="Total Slots", value=str(total_slots))
        embed.add_field(name="Open Time", value=discord_timestamp(parsed, 'f'))
        embed.set_footer(text=f"Scrim ID: {scrim.id}")
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="reserve", description="Reserve a scrim slot." )
    async def reserve(self, ctx: Context, registration_channel: discord.TextChannel, slot: int, team_name: str,
                      user: discord.Member | None = None, *, expire_time: str | None = None):
        """Reserve a scrim slot."""
        if not await self.can_use(ctx):
            return
        scrim = await Scrim.get_or_none(registration_channel_id=registration_channel.id, guild_id=ctx.guild.id)
        if not scrim:
            return await self._error(ctx, f"No scrim found in {registration_channel.mention}.")
        if not 1 <= slot <= scrim.total_slots:
            return await self._error(ctx, f"Slot must be between 1 and {scrim.total_slots}.")
        expiry = None
        if expire_time:
            expiry = await self.parse_time(expire_time)
            if not expiry:
                return await self._error(ctx, "Invalid expiry time.")
        old = await scrim.reserved_slots.filter(num=slot).first()
        if old:
            await old.delete()
        record = await ReservedSlot.create(num=slot, user_id=getattr(user, 'id', None), team_name=team_name, expires=expiry)
        await scrim.reserved_slots.add(record)
        if expiry and user:
            await self.bot.reminders.create_timer(expiry, "scrim_reserve", scrim_id=scrim.id, user_id=user.id, team_name=team_name, num=slot)
        await self._success(ctx, f"Slot `{slot}` reserved for **{team_name}** in {registration_channel.mention}.")

    @commands.hybrid_command(name="unban", description="Unban a user from scrims.")
    async def unban(self, ctx: Context, user: str, *, reason: str = "No reason given"):
        """Remove a user from all scrim bans in this server.

        Accepts a member mention, user ID, username, or server display name.
        """
        if not await self.can_use(ctx):
            return

        # Use a string argument because discord.py's hybrid application-command
        # transformer cannot resolve a plain username into discord.Member.
        raw_user = user.strip()
        member_id = None
        mention_match = re.fullmatch(r"<@!?(\d+)>", raw_user)
        if mention_match:
            member_id = int(mention_match.group(1))
        elif raw_user.isdigit():
            member_id = int(raw_user)

        resolved_user = ctx.guild.get_member(member_id) if member_id else None
        if member_id and resolved_user is None:
            try:
                resolved_user = await ctx.guild.fetch_member(member_id)
            except (discord.NotFound, discord.HTTPException):
                resolved_user = None

        if resolved_user is None and not member_id:
            needle = raw_user.casefold()
            matches = [
                member for member in ctx.guild.members
                if needle in {
                    member.name.casefold(),
                    member.display_name.casefold(),
                    str(member).casefold(),
                }
            ]
            if len(matches) == 1:
                resolved_user = matches[0]
            elif len(matches) > 1:
                return await self._error(
                    ctx,
                    "More than one member matches that name. Please use their mention or user ID."
                )

        if resolved_user is None:
            return await self._error(
                ctx,
                "I couldn't find that server member. Use a member mention, user ID, "
                "or an exact username/display name (the member must be in this server)."
            )

        user = resolved_user
        scrims = await Scrim.filter(guild_id=ctx.guild.id)
        changed = []
        for scrim in scrims:
            record = await scrim.banned_teams.filter(user_id=user.id).first()
            if record:
                await record.delete()
                changed.append(scrim)
        if not changed:
            return await self._error(ctx, f"{user.mention} is not banned from any scrim in this server.")
        banlog = await BanLog.get_or_none(guild_id=ctx.guild.id)
        if banlog:
            await banlog.log_unban(user.id, ctx.author, changed, reason)
        await self._success(ctx, f"{user.mention} has been unbanned from {plural(changed):scrim|scrims}.")

    @commands.hybrid_command(name="slot-info", description="Show a user's scrim slots." )
    async def slotinfo(self, ctx: Context, user: discord.Member):
        """Show all scrim slots owned by a user."""
        if not await self.can_use(ctx):
            return
        lines = []
        for scrim in await Scrim.filter(guild_id=ctx.guild.id):
            for slot in await scrim.assigned_slots.filter(user_id=user.id).order_by('num'):
                lines.append(f"`{slot.num:02}` **{slot.team_name or 'Unnamed'}** — {scrim.registration_channel.mention if scrim.registration_channel else 'deleted'}")
        if not lines:
            return await self._error(ctx, f"{user.mention} doesn't have any slot in this server's scrims.")
        embed = self.bot.embed(ctx, title=f"{user}'s scrim slots", description='\n'.join(lines))
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="slot-list", description="Post a scrim slot list." )
    async def slotlist(self, ctx: Context, registration_channel: discord.TextChannel):
        """Post the current scrim slotlist."""
        if not await self.can_use(ctx):
            return
        scrim = await Scrim.get_or_none(registration_channel_id=registration_channel.id, guild_id=ctx.guild.id)
        if not scrim:
            return await self._error(ctx, f"No scrim found in {registration_channel.mention}.")
        if not await scrim.teams_registered.all():
            return await self._error(ctx, f"{scrim} has no registrations.")
        embed, _ = await scrim.create_slotlist()
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(PrefixScrims(bot))
