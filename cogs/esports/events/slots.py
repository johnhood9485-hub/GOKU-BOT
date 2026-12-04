from __future__ import annotations

import typing

if typing.TYPE_CHECKING:
    from core import DORAEMON

import discord

from core import Cog
from models import Scrim, ScrimsSlotManager, Timer


class SlotManagerEvents(Cog):
    def __init__(self, bot: DORAEMON):
        self.bot = bot

    @Cog.listener()
    async def on_scrim_match_timer_complete(self, timer: Timer):
        scrim_id = timer.kwargs["scrim_id"]

        scrim = await Scrim.get_or_none(pk=scrim_id)
        if not scrim:
            return

        if not scrim.match_time == timer.expires:
            return

        record = next((r for r in await ScrimsSlotManager.filter(guild_id=scrim.guild_id) if scrim.id in r.scrim_ids), None)
        if record:
            await record.refresh_public_message()


    @Cog.listener()
    async def on_idp_reminder_timer_complete(self, timer: Timer):
        """Remind registered players and the configured IDP Manager role before match time."""
        import json
        from datetime import timedelta

        scrim_id = timer.kwargs.get("scrim_id")
        scrim = await Scrim.get_or_none(pk=scrim_id)
        if not scrim or not scrim.match_time:
            return
        try:
            with open("idp_settings.json", "r", encoding="utf-8") as fp:
                settings = json.load(fp).get(str(scrim.guild_id), {})
        except (FileNotFoundError, json.JSONDecodeError):
            settings = {}
        lead_minutes = int(settings.get("reminder_minutes", 15))
        expected = scrim.match_time - timedelta(minutes=lead_minutes)
        if timer.expires != expected:
            return
        guild = self.bot.get_guild(scrim.guild_id)
        if guild is None:
            return
        player_ids = set()
        for slot in await scrim.assigned_slots.all():
            if slot.user_id:
                player_ids.add(slot.user_id)
            player_ids.update(slot.members or [])
        manager_role = guild.get_role(settings.get("manager_role_id", 0))
        recipient_ids = set(player_ids)
        if manager_role:
            recipient_ids.update(member.id for member in manager_role.members if not member.bot)

        channel = scrim.registration_channel
        channel_text = channel.mention if channel else "the scrim registration channel"
        embed = discord.Embed(
            color=0x00FFB3,
            title="Scrim / IDP Reminder",
            description=(
                f"Your scrim is scheduled for <t:{int(scrim.match_time.timestamp())}:F>.\n"
                f"Please be ready and check {channel_text} for the room ID and password.\n"
                "This reminder is sent to registered players and the configured IDP Manager team."
            ),
        )
        for member in [m async for m in self.bot.resolve_member_ids(guild, recipient_ids)]:
            if member.bot:
                continue
            try:
                await member.send(embed=embed)
            except (discord.Forbidden, discord.HTTPException):
                continue

    @Cog.listener()
    async def on_idp_category_reminder_timer_complete(self, timer: Timer):
        """Send a tier-specific reminder to its configured IDP channel."""
        import json
        from pathlib import Path
        from datetime import datetime

        guild_id = timer.kwargs.get("guild_id")
        category = timer.kwargs.get("category")
        if not guild_id or not category:
            return
        try:
            data = json.loads(Path("idp_settings.json").read_text(encoding="utf-8"))
            config = data.get(str(guild_id), {}).get("categories", {}).get(category, {})
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return
        guild = self.bot.get_guild(int(guild_id))
        channel = guild.get_channel(config.get("channel_id", 0)) if guild else None
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            scheduled = datetime.fromisoformat(config.get("match_time", ""))
        except (TypeError, ValueError):
            return
        from datetime import timedelta
        try:
            lead = int(data.get(str(guild_id), {}).get("reminder_minutes", 15))
        except (TypeError, ValueError):
            lead = 15
        if scheduled <= self.bot.current_time or timer.expires != scheduled - timedelta(minutes=lead):
            return
        stamp = int(scheduled.timestamp())
        embed = discord.Embed(
            title=f"🔔 {category} IDP Reminder",
            description=f"The **{category}** match is scheduled for <t:{stamp}:F> (<t:{stamp}:R>).\nPlease prepare your room ID and password.",
            color=0x5865F2,
        )
        try:
            await channel.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            return

    @Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.TextChannel):
        record = await ScrimsSlotManager.get_or_none(main_channel_id=channel.id)
        if not record:
            return
        await record.full_delete()

    @Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        if not payload.guild_id:
            return

        record = await ScrimsSlotManager.get_or_none(message_id=payload.message_id)
        if not record:
            return

        await record.full_delete()
