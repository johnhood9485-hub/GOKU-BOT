from __future__ import annotations

import typing
import re
import json
from datetime import timedelta

from cogs.esports.events.slots import SlotManagerEvents
from cogs.esports.views.scrims.main import ScrimsMain
from cogs.esports.views.tourney.main import TourneyManager
from cogs.esports.views.tourney._wiz import TourneySetupWizard

if typing.TYPE_CHECKING:
    from core import DORAEMON

import discord
from discord import app_commands
from discord.ext import commands

from core import Cog, Context, DORAEMONView
from models import *
from utils import DoraemonRole, DoraemonTextChannel, checks
from utils.naming import bot_role_name

from .errors import SMError
from .events import ScrimEvents, Ssverification, TagEvents, TourneyEvents
from .helpers import delete_denied_message
from .prefix_scrims import PrefixScrims
from .views import *


class ScrimManager(Cog, name="Esports"):
    def __init__(self, bot: DORAEMON):
        self.bot = bot

    # ************************************************************************************************
    @Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return

        if message.channel.id in self.bot.cache.scrim_channels:
            scrim = await Scrim.get_or_none(registration_channel_id=message.channel.id)
            if not scrim or not scrim.opened_at:  # either scrim doesn't exist or it is closed.
                return

            if not message.id in (record.message_id for record in await scrim.assigned_slots.all()):
                return

            slot = [
                slot
                for slot in await scrim.assigned_slots.all()
                if slot.user_id == message.author.id and slot.message_id == message.id
            ]
            if not slot:  # means their registration was denied
                return
            slot = slot[0]

            self.bot.dispatch("scrim_registration_delete", scrim, message, slot)

    # ************************************************************************************************

    @commands.hybrid_command(name="smanager", aliases=("s", "sm", "dsm"), description="Open the esports scrim manager.")
    @commands.bot_has_permissions(embed_links=True, manage_messages=True)
    @commands.bot_has_guild_permissions(manage_channels=True, manage_roles=True, manage_messages=True)
    @commands.cooldown(1, 15, type=commands.BucketType.guild)
    async def smanager(self, ctx: Context):
        """
        Contains commands related to DORAEMON's powerful scrims manager.
        """
        if not any((ctx.author.guild_permissions.manage_guild, Scrim.is_ignorable(ctx.author))):
            message = "You need `scrims-mod` role or `Manage-Server` permissions to use this command."
            if hasattr(ctx, "error"):
                return await ctx.error(message)
            return await ctx.send(message)

        v = ScrimsMain(ctx)
        v.message = await ctx.send(embed=await v.initial_embed(), view=v)

    @commands.command(name="didp", aliases=("idpmanager", "ssidp"), help="Open the IDP control panel.")
    @commands.guild_only()
    @commands.bot_has_permissions(embed_links=True, send_messages=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def didp(self, ctx: Context):
        """Open the tier-wise IDP dashboard for T1, T1Q, T2, T2Q, T3 and Open."""
        if not (ctx.author.guild_permissions.manage_guild or ctx.author.guild_permissions.manage_channels or Scrim.is_ignorable(ctx.author)):
            return await ctx.error("You need Manage Server, Manage Channels, or scrims-mod permission to open the IDP panel.")
        view = IdpDashboard(ctx)
        view.message = await ctx.send(embed=view.make_embed(), view=view)

    @app_commands.command(name="didp", description="Open the IDP control panel.")
    async def didp_slash(self, interaction: discord.Interaction):
        if interaction.guild is None:
            return await interaction.response.send_message("Use this command inside a server.", ephemeral=True)

        # Acknowledge first: dashboard construction, cache lookups or Discord API
        # latency must not leave the interaction unanswered for 3 seconds.
        await interaction.response.defer(thinking=True)
        ctx = await commands.Context.from_interaction(interaction)
        view = IdpDashboard(ctx)
        message = await interaction.followup.send(embed=view.make_embed(), view=view, wait=True)
        view.message = message

    # ************************************************************************************************
    # ************************************************************************************************

    async def _open_tourney_manager(self, ctx: Context):
        """Open the shared tournament manager UI for prefix and slash entry points."""
        if not Tourney.is_ignorable(ctx.author) and not ctx.author.guild_permissions.manage_guild:
            message = "You need either `Manage Server` permissions or `@tourney-mod` role to manage tournaments."
            if getattr(ctx, "interaction", None) is not None:
                return await ctx.send(message, ephemeral=True)
            return await ctx.error(message)

        view = TourneyManager(ctx)
        view.add_item(DORAEMONView.tricky_invite_button())
        view.message = await ctx.send(embed=await view.initial_embed(), view=view)

    @commands.hybrid_command(name="tourney", aliases=("tm", "t", "qt"), description="Open the tournament manager.")
    @commands.bot_has_permissions(embed_links=True, add_reactions=True, manage_messages=True)
    @commands.bot_has_guild_permissions(
        manage_channels=True, manage_permissions=True, manage_roles=True, manage_messages=True
    )
    @commands.cooldown(1, 15, type=commands.BucketType.guild)
    async def tourney(self, ctx: Context):
        """Create & Manage tournaments with DORAEMON."""
        await self._open_tourney_manager(ctx)

    @commands.hybrid_command(
        name="tourney-create",
        aliases=("dt",),
        description="Open the DORAEMON tournament creation wizard.",
    )
    @commands.bot_has_permissions(embed_links=True, add_reactions=True, manage_messages=True)
    @commands.bot_has_guild_permissions(
        manage_channels=True, manage_permissions=True, manage_roles=True, manage_messages=True
    )
    @commands.cooldown(1, 15, type=commands.BucketType.guild)
    async def tourney_create(self, ctx: Context):
        """Open the tournament setup wizard directly, like `scrim-create`."""
        if not Tourney.is_ignorable(ctx.author) and not ctx.author.guild_permissions.manage_guild:
            message = "You need either `Manage Server` permissions or `@tourney-mod` role to create tournaments."
            if getattr(ctx, "interaction", None) is not None:
                return await ctx.send(message, ephemeral=True)
            return await ctx.error(message)

        # Match the existing Create Tournament button's premium limit.
        if not await self.bot.is_premium_guild(ctx.guild.id):
            if await Tourney.filter(guild_id=ctx.guild.id).count() >= 1:
                message = (
                    "You need DORAEMON Premium to create more than one tournament.\n\n"
                    "Buy Prime for just ₹29 here: https://doraemonbot.xyz/premium"
                )
                if getattr(ctx, "interaction", None) is not None:
                    return await ctx.send(message, ephemeral=True)
                return await ctx.error(message)

        wizard = TourneySetupWizard(ctx)
        wizard.message = await ctx.send(embed=wizard.initial_message(), view=wizard)


    @commands.group(name="idpconfig", invoke_without_command=True, help="Configure IDP announcement defaults.")
    @commands.has_guild_permissions(manage_guild=True)
    async def idpconfig(self, ctx: Context):
        """Configure IDP defaults. Use set, show, or reset."""
        await ctx.send_help(ctx.command)

    @idpconfig.command(name="set", description="Set Last Kick, Match Start and Help VC defaults.")
    @commands.has_guild_permissions(manage_guild=True)
    async def idpconfig_set(self, ctx: Context, last_kick: str, match_start: str, help_vc: discord.VoiceChannel):
        """Save the default IDP details for this server."""
        path = "idp_settings.json"
        try:
            with open(path, "r", encoding="utf-8") as fp:
                settings = json.load(fp)
        except (FileNotFoundError, json.JSONDecodeError):
            settings = {}
        settings[str(ctx.guild.id)] = {
            "last_kick": last_kick, "match_start": match_start,
            "help_vc_id": help_vc.id, "help_vc_name": help_vc.name
        }
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(settings, fp, indent=2)
        await ctx.send(f"IDP defaults saved. Last Kick: {last_kick} | Match Start: {match_start} | Help VC: {help_vc.mention}")

    @idpconfig.command(name="manager", description="Set the IDP Manager role and reminder lead time.")
    @commands.has_guild_permissions(manage_guild=True)
    async def idpconfig_manager(self, ctx: Context, role: discord.Role, reminder_minutes: int = 15):
        """Choose who manages IDP and how early match reminders are sent."""
        if not 1 <= reminder_minutes <= 180:
            return await ctx.error("Reminder minutes must be between 1 and 180.")
        path = "idp_settings.json"
        try:
            with open(path, "r", encoding="utf-8") as fp:
                settings = json.load(fp)
        except (FileNotFoundError, json.JSONDecodeError):
            settings = {}
        guild_settings = settings.setdefault(str(ctx.guild.id), {})
        guild_settings["manager_role_id"] = role.id
        guild_settings["reminder_minutes"] = reminder_minutes
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(settings, fp, indent=2)
        await ctx.success(f"IDP Manager role set to {role.mention}. Registered players and this role will receive reminders {reminder_minutes} minutes before match time.")

    @idpconfig.command(name="show", description="Show saved IDP defaults.")
    @commands.has_guild_permissions(manage_guild=True)
    async def idpconfig_show(self, ctx: Context):
        """Show saved IDP defaults."""
        try:
            with open("idp_settings.json", "r", encoding="utf-8") as fp:
                data = json.load(fp).get(str(ctx.guild.id), {})
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        vc = ctx.guild.get_channel(data.get("help_vc_id", 0))
        manager_role = ctx.guild.get_role(data.get("manager_role_id", 0))
        await ctx.send(
            f"Last Kick: {data.get('last_kick', 'Not configured')} | Match Start: {data.get('match_start', 'Not configured')} | "
            f"Help VC: {vc.mention if vc else data.get('help_vc_name', 'Not configured')} | "
            f"IDP Manager: {manager_role.mention if manager_role else 'Not configured'} | "
            f"Reminder: {data.get('reminder_minutes', 15)} minutes before match"
        )

    @idpconfig.command(name="reset", description="Reset saved IDP defaults.")
    @commands.has_guild_permissions(manage_guild=True)
    async def idpconfig_reset(self, ctx: Context):
        """Reset saved IDP defaults."""
        try:
            with open("idp_settings.json", "r", encoding="utf-8") as fp:
                settings = json.load(fp)
        except (FileNotFoundError, json.JSONDecodeError):
            settings = {}
        settings.pop(str(ctx.guild.id), None)
        with open("idp_settings.json", "w", encoding="utf-8") as fp:
            json.dump(settings, fp, indent=2)
        await ctx.send("IDP defaults reset.")

    @commands.command(
        name="idp",
        aliases=("quickidp",),
        description="Share a BGMI room ID and password.",
        extras={"examples": ["idp 1234 pass Miramar", "idp 1234 pass Sanhok @role"]},
    )
    @commands.guild_only()
    @commands.bot_has_permissions(embed_links=True, manage_messages=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def idp(
        self,
        ctx: Context,
        room_id: str,
        password: str,
        map: str,
        role_to_ping: Optional[discord.Role] = None,
        *,
        additional_roles: str = "",
        last_kick: str = "",
        match_start: str = "",
        help_vc: typing.Optional[discord.VoiceChannel] = None,
    ):
        """
        Share Id/pass with embed quickly and DM only registered players
        who hold each specifically pinged IDP role for the current match.
        Message is automatically deleted after 30 minutes.
        """
        # Allow server managers, scrims moderators, or the configured IDP Manager role.
        try:
            with open("idp_settings.json", "r", encoding="utf-8") as fp:
                _all_idp_settings = json.load(fp)
            _guild_idp_settings = _all_idp_settings.get(str(ctx.guild.id), {})
        except (FileNotFoundError, json.JSONDecodeError):
            _guild_idp_settings = {}
        _manager_role = ctx.guild.get_role(_guild_idp_settings.get("manager_role_id", 0))
        _is_manager = bool(_manager_role and _manager_role in ctx.author.roles)
        _is_scrims_mod = Scrim.is_ignorable(ctx.author)
        if not (ctx.author.guild_permissions.manage_guild or _is_scrims_mod or _is_manager):
            return await ctx.error("You need Manage Server, scrims-mod, or the configured IDP Manager role to send IDP.")

        # Capture role mentions before deleting a prefix command message.
        roles = []
        if role_to_ping is not None:
            roles.append(role_to_ping)
        if ctx.message is not None:
            roles.extend(getattr(ctx.message, "role_mentions", ()))
        for role_id in re.findall(r"<@&(\d+)>|\b(\d{15,20})\b", additional_roles or ""):
            raw_id = next((part for part in role_id if part), None)
            if raw_id:
                role = ctx.guild.get_role(int(raw_id))
                if role is not None:
                    roles.append(role)
        # Keep order while avoiding duplicate role pings/DMs.
        roles = list({role.id: role for role in roles}.values())

        idp_settings = _guild_idp_settings
        last_kick = last_kick or idp_settings.get("last_kick", "As announced by the admins")
        match_start = match_start or idp_settings.get("match_start", "As announced by the admins")
        configured_vc = ctx.guild.get_channel(idp_settings.get("help_vc_id", 0))
        help_vc_text = help_vc.mention if help_vc else (configured_vc.mention if configured_vc else idp_settings.get("help_vc_name", "Help VC"))

        if ctx.message is not None:
            await ctx.message.delete(delay=0)
        room_id, password, map = truncate_string(room_id, 100), truncate_string(password, 100), truncate_string(map, 100)

        _e = discord.Embed(color=self.bot.color)
        thumbnail_url = ctx.guild.icon.url if ctx.guild.icon else self.bot.user.display_avatar.url
        _e.set_thumbnail(url=thumbnail_url)
        _e.set_author(name=ctx.author, icon_url=ctx.author.display_avatar.url)
        _e.add_field(name="Room ID", value=room_id)
        _e.add_field(name="Password", value=password)
        _e.add_field(name="Map", value=map)
        _e.add_field(name="Last Kick", value=last_kick, inline=False)
        _e.add_field(name="Match Start", value=match_start, inline=False)
        _e.add_field(name="Help VC", value=help_vc_text, inline=False)
        _e.set_footer(text="Auto-delete time")
        _e.timestamp = self.bot.current_time + timedelta(minutes=30)

        idp_role_text = ' '.join(role.mention for role in roles) or 'Not specified'
        view = IdpView(
            server_name=ctx.guild.name,
            map_name=map,
            room_id=room_id,
            password=password,
            last_kick=last_kick,
            match_start=match_start,
            id_role=idp_role_text,
            help_vc=help_vc_text,
        )
        public_format = (
            f"📌 **__{ctx.guild.name}__**\n"
            f"🟦 ID: **{room_id}**\n🟦 PASS: **{password}**\n🟦 MAP: **{map}**\n"
            f"🟦 LAST KICK: **{last_kick}**\n🟦 Match START: **{match_start}**\n\n"
            "🟦 TEAMS ARE REQUESTED TO JOIN 2 MINUTES BEFORE THE START TIME\n"
            f"🟦 JOIN {help_vc_text}, FOR KICK REQUEST\n\n"
            "🟦 Rules Strictly To Be Followed:\n"
            "🟦 Sit according to the allotted slots !!\n"
            "🟦 POV recording is a must for all players of every team! We may ask for Raw POV with the IMEI number anytime.\n"
            "🟦 NO SS = NO POINTS\n"
            "🟦 Use of Mortar / Self-Aid is strictly prohibited. Strict actions will be taken."
        )
        role_pings = " ".join(role.mention for role in roles)
        msg = await ctx.send(
            content=(public_format + (f"\n\n{role_pings}" if role_pings else ""))[:2000],
            embed=_e,
            view=view,
            allowed_mentions=discord.AllowedMentions(roles=True),
        )

        # Build the registered-player set only from scrims whose match time
        # is close to this IDP send time. This prevents old registrations or
        # unregistered holders of an IDP role from receiving a DM.
        now = self.bot.current_time
        match_scrims = await Scrim.filter(
            guild_id=ctx.guild.id,
            match_time__gte=now - timedelta(hours=12),
            match_time__lte=now + timedelta(hours=12),
        )
        registered_ids = set()
        for scrim in match_scrims:
            for slot in await scrim.assigned_slots.all():
                if slot.user_id:
                    registered_ids.add(slot.user_id)
                registered_ids.update(slot.members or [])

        for role in roles:
            # Resolve only registered IDs, then verify that the player really
            # holds this role. This also works when the guild member cache is
            # incomplete and avoids messaging unrelated role members.
            async for member in self.bot.resolve_member_ids(ctx.guild, registered_ids):
                if member.bot or role not in member.roles:
                    continue
                dm_embed = _e.copy()
                dm_embed.add_field(name="Your IDP Role", value=role.name, inline=False)
                try:
                    dm_view = IdpView(
                        server_name=ctx.guild.name,
                        map_name=map,
                        room_id=room_id,
                        password=password,
                        last_kick=last_kick,
                        match_start=match_start,
                        id_role=role.mention,
                        help_vc=help_vc_text,
                    )
                    await member.send(embed=dm_embed, view=dm_view)
                except (discord.Forbidden, discord.HTTPException):
                    continue

        await self.bot.wait_and_delete(msg, 30 * 60)

    @app_commands.command(name="idp", description="Share a BGMI room ID and password.")
    @app_commands.describe(room_id="Room ID", password="Room password", map="Map name", role_to_ping="Optional IDP role to ping")
    async def idp_slash(
        self, interaction: discord.Interaction, room_id: str, password: str, map: str,
        role_to_ping: discord.Role | None = None
    ):
        if interaction.guild is None:
            return await interaction.response.send_message("Use this command inside a server.", ephemeral=True)
        await interaction.response.defer(thinking=True)
        ctx = await commands.Context.from_interaction(interaction)
        if not (interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.manage_channels
                or Scrim.is_ignorable(interaction.user)):
            return await interaction.followup.send("You need staff permission to send IDP.", ephemeral=True)
        await ScrimManager.idp.callback(self, ctx, room_id, password, map, role_to_ping)

    @commands.group(name="easytag", aliases=("eztag",), invoke_without_command=True)
    async def easytag(self, ctx: Context):
        """Commands related to DORAEMON eztag"""
        await ctx.send_help(ctx.command)

    @easytag.command(name="set", extras={"examples": ["eztag set #channel"]})
    # @checks.has_done_setup()
    @commands.bot_has_guild_permissions(manage_roles=True)
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def set_eztag(self, ctx: Context, *, channel: DoraemonTextChannel):
        """Set a channel as eztag channel."""
        count = await EasyTag.filter(guild_id=ctx.guild.id).count()
        guild = await Guild.get(guild_id=ctx.guild.id)

        if count == 1 and not guild.is_premium:
            return await ctx.error(
                f"Upgrade your server to DORAEMON Premium to setup more than 1 EasyTag channel.\n[Click Me to Purchase]({self.bot.prime_link})"
            )

        if channel.id in self.bot.cache.eztagchannels:
            return await ctx.error(f"This channel is already a easy tag channel.")

        if (
            not channel.permissions_for(ctx.me).send_messages
            or not channel.permissions_for(ctx.me).embed_links
            or not channel.permissions_for(ctx.me).manage_messages
        ):
            return await ctx.error(
                f"I need `send messages`, `embed links` and `manage messages` permission in {channel.mention}"
            )

        role = discord.utils.get(ctx.guild.roles, name=bot_role_name("doraemon-tag-ignore"))
        if not role:
            role = await ctx.guild.create_role(
                name=bot_role_name("doraemon-tag-ignore"), color=self.bot.color, reason=f"Created by {ctx.author}"
            )

        await EasyTag.create(guild_id=ctx.guild.id, channel_id=channel.id)
        self.bot.cache.eztagchannels.add(channel.id)

        embed = self.bot.embed(ctx, title="Easy Tagging")
        embed.description = """
        Unable to mention teammates while registering for scrims or tournaments? DORAEMON is here for the rescue.

        Use `teammate's ID`, `@teammate_name` or `@teammate's_discord_tag` in your registration format. DORAEMON will convert that into an actual discord tag.        
        """
        embed.set_image(url="https://media.discordapp.net/attachments/775707108192157706/850788091236450344/eztags.gif")
        msg = await channel.send(embed=embed)
        await msg.pin()

        await ctx.success(
            f"Successfully added **{channel}** to easy tag channels.\n\nAdd {role.mention} to your roles to ignore your messages in **{channel}**"
        )

    @easytag.command(name="remove", extras={"examples": ["eztag remove #channel"]})
    # @checks.has_done_setup()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def remove_eztag(self, ctx: Context, *, channel: DoraemonTextChannel):
        """Remove a eztag channel"""
        if not channel.id in self.bot.cache.eztagchannels:
            return await ctx.error(f"This is not a EasyTag channel.")

        await EasyTag.filter(channel_id=channel.id).delete()
        self.bot.cache.eztagchannels.discard(channel.id)
        await ctx.success(f"Removed {channel} from EasyTag channels.")

    @easytag.command(name="config")
    # @checks.has_done_setup()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def config_eztag(self, ctx: Context):
        """Get a list of all your easytag channels."""
        records = await EasyTag.filter(guild_id=ctx.guild.id)
        if not records:
            return await ctx.error(
                f"You haven't set any easytag channel yet.\n\nUse `{ctx.prefix}eztag set #{ctx.channel}`"
            )

        eztags = []
        for idx, record in enumerate(records, start=1):
            channel = getattr(record.channel, "mention", record.channel_id)
            eztags.append(
                f"`{idx:02}.` {channel} (Delete After: {record.delete_after if record.delete_after else 'Not Set'})"
            )

        embed = self.bot.embed(ctx, title="EasyTag config", description="\n".join(eztags))
        await ctx.send(embed=embed)

    @easytag.command(name="autodelete", extras={"examples": ["eztag autodelete #channel"]})
    #    @checks.has_done_setup()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def delete_eztag(self, ctx: Context, channel: DoraemonTextChannel):
        """Enable/Disable autodelete for eztag."""
        record = await EasyTag.get_or_none(channel_id=channel.id)
        if not record:
            return await ctx.error(f"This is not a EasyTag Channel.")

        await EasyTag.filter(channel_id=channel.id).update(delete_after=not record.delete_after)
        await ctx.success(
            f"Delete After for **{channel}** turned {'ON' if not record.delete_after else 'OFF'}!\n\nDelete After automatically deletes the format message after some time."
        )

    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************

    @commands.group(name="tagcheck", invoke_without_command=True, aliases=("tc",))
    async def tagcheck(self, ctx: Context):
        """
        Setup tagcheck channels for scrims/tournaments.
        """
        await ctx.send_help(ctx.command)

    @tagcheck.command(name="set", extras={"examples": ["tc set #channel 4", "tagcheck set #channel 2"]})
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    # @checks.has_done_setup()
    async def tagcheck_set(self, ctx: Context, channel: discord.TextChannel, mentions: int = 4):
        """
        Set a channel for tagcheck.
        mentions defines required mentions, It's 4 by default.
        """
        count = await TagCheck.filter(guild_id=ctx.guild.id).count()
        guild = await Guild.get(guild_id=ctx.guild.id)

        if count == 1 and not guild.is_premium:
            return await ctx.error(
                f"Upgrade your server to DORAEMON Premium to setup more than 1 Tagcheck channel.\n[Click Me to Purchase]({self.bot.prime_link})"
            )

        if channel.id in self.bot.cache.tagcheck:
            return await ctx.error(f"This channel is already a tagcheck channel.")

        if (
            not channel.permissions_for(ctx.me).send_messages
            or not channel.permissions_for(ctx.me).embed_links
            or not channel.permissions_for(ctx.me).manage_messages
        ):
            return await ctx.error(
                f"I need `send_messages`, `embed_links` and `manage_messages` permission in {channel.mention}"
            )

        role = discord.utils.get(ctx.guild.roles, name=bot_role_name("doraemon-tag-ignore"))
        if not role:
            role = await ctx.guild.create_role(
                name=bot_role_name("doraemon-tag-ignore"), color=self.bot.color, reason=f"Created by {ctx.author}"
            )

        await TagCheck.create(guild_id=ctx.guild.id, channel_id=channel.id, required_mentions=mentions)
        self.bot.cache.tagcheck.add(channel.id)

        await ctx.success(
            f"Successfully added **{channel}** to tagcheck channels.\n\nAdd {role.mention} to your roles to ignore your messages in **{channel}**"
        )

    @tagcheck.command(name="config")
    # @checks.has_done_setup()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def tagcheck_config(self, ctx: Context):
        """
        Get tagcheck config.
        """
        records = await TagCheck.filter(guild_id=ctx.guild.id)
        if not records:
            return await ctx.error(
                f"You haven't set any tagcheck channel yet.\n\nUse `{ctx.prefix}tagcheck set #{ctx.channel}`"
            )

        tags = []
        for idx, record in enumerate(records, start=1):
            channel = getattr(record.channel, "mention", record.channel_id)
            tags.append(
                f"`{idx:02}.` {channel} (Mentions: {record.required_mentions},Auto-delete: {record.delete_after if record.delete_after else 'Not Set'})"
            )

        embed = self.bot.embed(ctx, title="TagCheck config", description="\n".join(tags))
        await ctx.send(embed=embed)

    @tagcheck.command(name="remove", extras={"examples": ["tagcheck remove #channel"]})
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def tagcheck_remove(self, ctx: Context, *, channel: DoraemonTextChannel):
        """Remove a channel from tagcheck"""
        if not channel.id in self.bot.cache.tagcheck:
            return await ctx.error(f"This is not a TagCheck channel.")

        await TagCheck.filter(channel_id=channel.id).delete()
        self.bot.cache.tagcheck.discard(channel.id)
        await ctx.success(f"Removed {channel} from TagCheck channels.")

    @tagcheck.command(name="autodelete", extras={"examples": ["tagcheck autodelete #channel"]})
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def tagcheck_autodelete(self, ctx: Context, *, channel: DoraemonTextChannel):
        """Enable/Disable autodelete wrong tagchecks."""
        record = await TagCheck.get_or_none(channel_id=channel.id)
        if not record:
            return await ctx.error(f"This is not a TagCheck Channel.")

        await TagCheck.filter(channel_id=channel.id).update(delete_after=not record.delete_after)
        await ctx.success(
            f"Autodelete for **{channel}** turned {'ON' if not record.delete_after else 'OFF'}!\nThis automatically deletes the wrong format message after some time."
        )

    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************
    # ************************************************************************************************

    @commands.hybrid_command(name="slotmanager", aliases=("slotm",), description="Open the scrim slot manager setup.")
    @checks.can_use_sm()
    @commands.bot_has_guild_permissions(embed_links=True, manage_messages=True, manage_channels=True)
    # # @checks.has_done_setup()
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def slotmanager(self, ctx: Context):
        """
        SlotManager helps people to setup scrims-slots cancel and claim manager.
        Users can easily claim and cancel their slots anytime without bothering mods.
        """
        _view = ScrimsSlotManagerSetup(ctx)
        _e = await _view.initial_message(ctx.guild)
        _view.add_item(DORAEMONView.tricky_invite_button())
        _view.message = await ctx.send(embed=_e, view=_view)

    @commands.hybrid_command(name="banlog", description="Set or view the esports ban log channel.")
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    async def _banlog(self, ctx: Context, *, channel: discord.TextChannel = None):
        """
        Set a channel for all scrims ban/unban logs
        """
        if not channel:
            record = await BanLog.get_or_none(guild_id=ctx.guild.id)
            if not record:
                return await ctx.simple(
                    f"You haven't setup any esports ban log channel yet.\n"
                    f"Use `{ctx.prefix}banlog #{ctx.channel}` to do it."
                )
            return await ctx.simple(
                f"Currently {getattr(record.channel, 'mention', 'deleted-channel')} is serving as ban/unban log channel."
            )
        if not channel.permissions_for(ctx.me).embed_links:
            return await ctx.error(f"I need `embed_links` permission in {channel.mention} to send logs.")

        await BanLog.update_or_create(guild_id=ctx.guild.id, defaults={"channel_id": channel.id})
        success_message = f"Successfully set {channel.mention} as esports ban/unban log channel."
        # Prefix commands use the project's custom Context.success helper.
        # Hybrid application-command contexts may be plain discord.py Context objects.
        if hasattr(ctx, "success"):
            await ctx.success(success_message)
        else:
            await ctx.send(success_message)

    @commands.group(name="ssverify", invoke_without_command=True, aliases=("ss",))
    @checks.can_use_tm()
    @commands.cooldown(1, 10, type=commands.BucketType.guild)
    @commands.bot_has_permissions(manage_channels=True, add_reactions=True, embed_links=True, manage_roles=True)
    async def ssverify(self, ctx: Context):
        """
        Setup/Edit ssverification in your server
        """
        if not await ctx.is_premium_guild():
            if not ctx.guild.member_count > 100 and not ctx.guild.id == 779229001986080779:
                return await ctx.error("Your server must have atleast 100 members to setup ssverification.")

        _view = SsmodMainView(ctx)
        _view.message = await ctx.send(embed=await _view.initial_message(), view=_view)

    @commands.hybrid_command(name="esports", description="Show DORAEMON esports features.")
    async def esports(self, ctx: Context):
        embed = discord.Embed(title="🎮 DORAEMON Esports", color=self.bot.color)
        embed.description = (
            "**Scrims:** `smanager`, `create`, `reserve`, `slotinfo`, `slotlist`, `unban`\n"
            "**IDP management:** `didp` (IDP dashboard), `idp`, `idpconfig set`, `idpconfig manager`, `idpconfig show`, `idpconfig reset`\n"
            "**Tournaments:** `tourney`, `slotmanager`\n"
            "**Team tools:** `eztag`, `tagcheck`\n"
            "**Verification:** `ssverify`, team verification\n"
            "**Community:** tickets, levels, leaderboard, moderation"
        )
        await ctx.send(embed=embed)


async def setup(bot: DORAEMON):
    await bot.add_cog(ScrimManager(bot))
    await bot.add_cog(SMError(bot))
    await bot.add_cog(ScrimEvents(bot))
    await bot.add_cog(TourneyEvents(bot))
    await bot.add_cog(TagEvents(bot))
    await bot.add_cog(Ssverification(bot))
    await bot.add_cog(SlotManagerEvents(bot))
    await bot.add_cog(PrefixScrims(bot))
