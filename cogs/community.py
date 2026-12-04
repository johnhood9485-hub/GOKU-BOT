from __future__ import annotations
import asyncio, random, re, unicodedata, secrets
from datetime import datetime, timezone
from pathlib import Path
import discord
from discord.ext import commands

XP_COOLDOWN = 45
EMOJI_ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "emoji_pack"


def level_for_xp(xp: int) -> int:
    level = 0
    total = 0
    needed = 100
    while xp >= total + needed:
        total += needed
        level += 1
        needed = 100 + level * 25
    return level


def emoji_key(filename: str) -> str:
    stem = Path(filename).stem.lower()
    stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    return (stem or "custom_emoji")[:32]


class SafeFormatDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def safe_template(template: str, **values) -> str:
    # Keep unknown user-entered placeholders literal instead of breaking ticket creation.
    return template.format_map(SafeFormatDict(values))


def pack_emoji(guild: discord.Guild | None, *names: str, fallback: str = "") -> str:
    if guild:
        for name in names:
            found = discord.utils.get(guild.emojis, name=name)
            if found:
                return str(found)
    return fallback


class TicketView(discord.ui.View):
    def __init__(self, cog, label="Create Ticket", emoji="🎫"):
        super().__init__(timeout=None)
        self.cog = cog
        self.add_item(TicketCreateButton(cog, label, emoji))


class TicketCreateButton(discord.ui.Button):
    def __init__(self, cog, label, emoji):
        super().__init__(label=label[:80], emoji=emoji or None, style=discord.ButtonStyle.green, custom_id="doraemon:ticket:create")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        await self.cog._create_ticket(interaction)


class CloseView(discord.ui.View):
    def __init__(self, cog, label="Close Ticket", emoji="🔒"):
        super().__init__(timeout=None)
        self.cog = cog
        self.add_item(CloseTicketButton(cog, label, emoji))


class CloseTicketButton(discord.ui.Button):
    def __init__(self, cog, label, emoji):
        super().__init__(label=label[:80], emoji=emoji or None, style=discord.ButtonStyle.red, custom_id="doraemon:ticket:close")
        self.cog = cog

    async def callback(self, interaction: discord.Interaction):
        await self.cog._close_ticket(interaction)


class Community(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldowns = {}

    async def cog_load(self):
        # Default persistent views keep existing ticket panels working after restart.
        self.bot.add_view(TicketView(self))
        self.bot.add_view(CloseView(self))

    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild or message.author.bot:
            return
        key = (message.guild.id, message.author.id)
        now = datetime.now(timezone.utc).timestamp()
        if now - self.cooldowns.get(key, 0) < XP_COOLDOWN:
            return
        self.cooldowns[key] = now
        try:
            from models import LevelProfile
            p, _ = await LevelProfile.get_or_create(guild_id=message.guild.id, user_id=message.author.id)
            old = p.level
            p.xp += random.randint(8, 14)
            p.messages += 1
            p.level = level_for_xp(p.xp)
            p.last_xp_at = datetime.now(timezone.utc)
            await p.save()
            if p.level > old:
                await message.channel.send(f"🎉 {message.author.mention} reached **Level {p.level}**!", delete_after=8)
        except Exception:
            pass

    @commands.hybrid_group(name="ticket", aliases=["dticket"], description="Configure and use the DORAEMON ticket system.")
    @commands.guild_only()
    async def ticket(self, ctx):
        await self._create_ticket(ctx)

    @ticket.command(name="create", description="Create a private support ticket.")
    async def ticket_create(self, ctx):
        await self._create_ticket(ctx)

    @ticket.command(name="setup", description="Create or refresh a ticket panel.")
    @commands.has_guild_permissions(manage_guild=True)
    async def ticket_setup(self, ctx, channel: discord.TextChannel | None = None):
        from models import TicketConfig
        channel = channel or ctx.channel
        cfg, _ = await TicketConfig.get_or_create(guild_id=ctx.guild.id)
        cfg.panel_channel_id = channel.id
        embed = discord.Embed(title=cfg.panel_title, description=cfg.panel_description, color=self.bot.color)
        button_emoji = pack_emoji(ctx.guild, "pubg_pan", "pubg_mobile", "pubg", fallback="🎫")
        msg = await channel.send(embed=embed, view=TicketView(self, cfg.create_button_label, button_emoji))
        cfg.panel_message_id = msg.id
        await cfg.save()
        await self._add_pack_reactions(msg, ctx.guild)
        await ctx.reply(f"✅ Ticket panel created in {channel.mention}.")

    @ticket.command(name="customize", description="Customize ticket panel, button, channel name and welcome embed.")
    @commands.has_guild_permissions(manage_guild=True)
    async def ticket_customize(self, ctx, setting: str, *, value: str):
        from models import TicketConfig
        cfg, _ = await TicketConfig.get_or_create(guild_id=ctx.guild.id)
        key = setting.lower().replace("-", "_")
        fields = {
            "panel_title": ("panel_title", 256),
            "panel_description": ("panel_description", 4000),
            "button_name": ("create_button_label", 80),
            "create_button_label": ("create_button_label", 80),
            "channel_name": ("ticket_channel_name", 100),
            "ticket_channel_name": ("ticket_channel_name", 100),
            "welcome_title": ("welcome_title", 256),
            "welcome_message": ("welcome_message", 4000),
            "close_button_name": ("close_button_label", 80),
            "close_button_label": ("close_button_label", 80),
        }
        if key not in fields:
            return await ctx.reply("❌ Unknown setting. Use: `panel_title`, `panel_description`, `button_name`, `channel_name`, `welcome_title`, `welcome_message`, or `close_button_name`.")
        field, limit = fields[key]
        if len(value) > limit:
            return await ctx.reply(f"❌ Maximum length for `{key}` is {limit} characters.")
        if field == "ticket_channel_name":
            if not any(token in value for token in ("{number}", "{user}", "{username}")):
                return await ctx.reply("❌ Channel name must include `{number}`, `{user}`, or `{username}` to keep tickets distinguishable.")
            if re.search(r"[^a-zA-Z0-9{}:_-]", value):
                return await ctx.reply("❌ Channel template may contain only letters, numbers, `{}`, `_`, `-`, and `:`.")
        setattr(cfg, field, value)
        await cfg.save()
        await ctx.reply(f"✅ Ticket setting `{key}` updated. Run `ticket setup` to refresh the public panel.")

    @ticket.command(name="settings", description="Show current ticket customisation.")
    @commands.has_guild_permissions(manage_guild=True)
    async def ticket_settings(self, ctx):
        from models import TicketConfig
        cfg, _ = await TicketConfig.get_or_create(guild_id=ctx.guild.id)
        embed = discord.Embed(title="Ticket Customisation", color=self.bot.color)
        embed.add_field(name="Panel title", value=cfg.panel_title, inline=False)
        embed.add_field(name="Panel description", value=cfg.panel_description[:1024], inline=False)
        embed.add_field(name="Create button", value=cfg.create_button_label, inline=True)
        embed.add_field(name="Channel template", value=cfg.ticket_channel_name, inline=True)
        embed.add_field(name="Welcome title", value=cfg.welcome_title, inline=False)
        embed.add_field(name="Welcome message", value=cfg.welcome_message[:1024], inline=False)
        embed.add_field(name="Close button", value=cfg.close_button_label, inline=True)
        await ctx.reply(embed=embed)

    @ticket.command(name="close", description="Close the current ticket.")
    async def ticket_close(self, ctx):
        await self._close_ticket(ctx)

    @ticket.command(name="add", description="Add a member to this ticket.")
    async def ticket_add(self, ctx, member: discord.Member):
        await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.reply(f"✅ Added {member.mention}.")

    @ticket.command(name="remove", description="Remove a member from this ticket.")
    async def ticket_remove(self, ctx, member: discord.Member):
        await ctx.channel.set_permissions(member, overwrite=None)
        await ctx.reply(f"✅ Removed {member.mention}.")

    async def _create_ticket(self, src):
        from models import TicketConfig, Ticket
        guild = src.guild
        user = src.user if isinstance(src, discord.Interaction) else src.author
        is_interaction = isinstance(src, discord.Interaction)

        async def reply(*args, **kwargs):
            if is_interaction:
                if src.response.is_done():
                    return await src.followup.send(*args, **kwargs)
                return await src.response.send_message(*args, **kwargs)
            kwargs.pop("ephemeral", None)
            return await src.reply(*args, **kwargs)

        if guild is None:
            return await reply("❌ Tickets can only be used inside a server.", ephemeral=True)
        if await Ticket.filter(guild_id=guild.id, owner_id=user.id, status="open").exists():
            return await reply("❌ You already have an open ticket.", ephemeral=True)
        cfg, _ = await TicketConfig.get_or_create(guild_id=guild.id)
        category = guild.get_channel(cfg.category_id) if cfg.category_id else None
        if not isinstance(category, discord.CategoryChannel):
            category = None
        me = guild.me or guild.get_member(self.bot.user.id)
        if me is None:
            return await reply("❌ I cannot resolve my server member. Please reinvite the bot.", ephemeral=True)
        next_number = cfg.counter + 1
        channel_name = safe_template(cfg.ticket_channel_name, number=next_number, user=user.name.lower(), username=user.name.lower())
        channel_name = re.sub(r"[^a-z0-9_-]", "-", channel_name.lower()).strip("-")[:100] or f"ticket-{next_number:04d}"
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        if cfg.support_role_id:
            support = guild.get_role(cfg.support_role_id)
            if support:
                overwrites[support] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        try:
            channel = await guild.create_text_channel(channel_name, category=category, overwrites=overwrites, reason="DORAEMON support ticket")
            cfg.counter = next_number
            await cfg.save()
            record = await Ticket.create(id=secrets.randbelow(2**63 - 1) + 1, guild_id=guild.id, channel_id=channel.id, owner_id=user.id, number=cfg.counter)
            title = safe_template(cfg.welcome_title, number=record.number, user=user.display_name, username=user.name)
            body = safe_template(cfg.welcome_message, number=record.number, user=user.mention, username=user.name, channel=channel.mention)
            ticket_icon = pack_emoji(guild, "pubg_pan", "pubg_mobile", "pubg", fallback="🎫")
            embed = discord.Embed(title=f"{ticket_icon} {title}"[:256], description=body[:4000], color=self.bot.color, timestamp=datetime.now(timezone.utc))
            embed.add_field(name="Ticket channel", value=channel.mention, inline=True)
            embed.add_field(name="Opened by", value=user.mention, inline=True)
            welcome_msg = await channel.send(content=f"{user.mention} • {channel.mention}", embed=embed, view=CloseView(self, cfg.close_button_label, pack_emoji(guild, "cross", "mark_wrong", fallback="🔒")))
            await self._add_pack_reactions(welcome_msg, guild)
            success_icon = pack_emoji(guild, "tick_tick", "verifiedorange", fallback="✅")
            confirm = discord.Embed(title=f"{success_icon} Ticket Created", description=f"{user.mention}, your ticket is ready: {channel.mention}", color=self.bot.color)
            confirm.add_field(name="Ticket", value=channel.mention, inline=True)
            confirm.add_field(name="Opened by", value=user.mention, inline=True)
            await reply(embed=confirm, ephemeral=is_interaction)
        except discord.Forbidden:
            await reply("❌ I need **Manage Channels**, **Manage Roles** (if a support role is configured), and **View/Send Messages** permissions.", ephemeral=is_interaction)
        except Exception as exc:
            print(f"[DORAEMON] Ticket create failed: {type(exc).__name__}: {exc}")
            await reply(f"❌ Ticket creation failed: `{type(exc).__name__}`. Check bot permissions and database schema.", ephemeral=is_interaction)

    async def _close_ticket(self, src):
        from models import Ticket
        channel = src.channel
        is_interaction = isinstance(src, discord.Interaction)
        async def reply(*args, **kwargs):
            if is_interaction:
                if src.response.is_done():
                    return await src.followup.send(*args, **kwargs)
                return await src.response.send_message(*args, **kwargs)
            kwargs.pop("ephemeral", None)
            return await src.reply(*args, **kwargs)
        record = await Ticket.get_or_none(channel_id=channel.id, status="open")
        if not record:
            return await reply("❌ This is not an open DORAEMON ticket.", ephemeral=True)
        # Only the ticket owner or a member with Manage Channels can close it.
        member = src.user if is_interaction else src.author
        if member.id != record.owner_id and not member.guild_permissions.manage_channels:
            return await reply("❌ Only the ticket owner or staff with Manage Channels can close this ticket.", ephemeral=True)
        record.status = "closed"
        await record.save()
        await reply("🔒 Ticket closed. Deleting channel in 5 seconds.", ephemeral=is_interaction)
        await asyncio.sleep(5)
        try:
            await channel.delete(reason="DORAEMON ticket closed")
        except discord.NotFound:
            pass

    async def _add_pack_reactions(self, message, guild):
        # Add the newly installed pack reactions where the bot has permission.
        for emoji in (pack_emoji(guild, "tick_tick", "verifiedorange", fallback="✅"), pack_emoji(guild, "cross", "mark_wrong", fallback="❌")):
            try:
                await message.add_reaction(emoji)
            except (discord.Forbidden, discord.HTTPException):
                break

    @commands.hybrid_group(name="emojipack", aliases=["emoji"], description="Install the supplied DORAEMON emoji pack into this server.")
    @commands.guild_only()
    async def emojipack(self, ctx):
        await ctx.reply("Use `emojipack install` to upload the included emoji pack.")

    @emojipack.command(name="install", description="Upload the included PUBG emoji pack to this server.")
    @commands.has_guild_permissions(manage_emojis_and_stickers=True)
    async def emojipack_install(self, ctx):
        if not EMOJI_ASSET_DIR.exists():
            return await ctx.reply("❌ Emoji pack assets are missing from `assets/emoji_pack`.")
        files = sorted(p for p in EMOJI_ASSET_DIR.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp"})
        if not files:
            return await ctx.reply("❌ No supported emoji images were found.")
        status = await ctx.reply(f"⏳ Installing {len(files)} emoji assets. Discord server emoji limits may stop the upload early.")
        installed, skipped = [], []
        existing = {e.name for e in ctx.guild.emojis}
        for path in files:
            name = emoji_key(path.name)
            if name in existing:
                skipped.append(f"{name} (already exists)")
                continue
            try:
                data = path.read_bytes()
                emoji = await ctx.guild.create_custom_emoji(name=name, image=data, reason="Install DORAEMON supplied emoji pack")
                installed.append(emoji.name)
                existing.add(emoji.name)
            except discord.HTTPException as exc:
                skipped.append(f"{name} ({getattr(exc, 'text', 'Discord upload limit')})")
                if "maximum number" in str(exc).lower() or "maximum" in str(exc).lower():
                    break
            except (discord.Forbidden, OSError) as exc:
                skipped.append(f"{name} ({type(exc).__name__})")
                if isinstance(exc, discord.Forbidden):
                    break
        embed = discord.Embed(title="Emoji Pack Installation", color=self.bot.color)
        embed.add_field(name=f"Installed ({len(installed)})", value=", ".join(f"`{n}`" for n in installed[:30]) or "None", inline=False)
        embed.add_field(name=f"Skipped ({len(skipped)})", value="\n".join(skipped[:10])[:1024] or "None", inline=False)
        await status.edit(content=None, embed=embed)

    @commands.hybrid_command(name="level", aliases=["rank", "xp"], description="Show a user level.")
    async def level(self, ctx, member: discord.Member | None = None):
        from models import LevelProfile
        member = member or ctx.author
        p, _ = await LevelProfile.get_or_create(guild_id=ctx.guild.id, user_id=member.id)
        await ctx.reply(f"🏆 {member.mention}\nLevel: **{p.level}**\nXP: **{p.xp}**\nMessages: **{p.messages}**")

    @commands.hybrid_command(name="leaderboard", aliases=["lb", "levels"], description="Show XP leaderboard.")
    async def leaderboard(self, ctx):
        from models import LevelProfile
        rows = await LevelProfile.filter(guild_id=ctx.guild.id).order_by("-xp").limit(10)
        lines = [f"`{i}.` <@{p.user_id}> — Level **{p.level}** ({p.xp} XP)" for i, p in enumerate(rows, 1)]
        await ctx.reply("\n".join(lines) or "No XP data yet.")

    @commands.hybrid_command(name="setlevelrole", description="Set level reward role.")
    @commands.has_guild_permissions(manage_guild=True)
    async def setlevelrole(self, ctx, role: discord.Role):
        from models import TicketConfig
        cfg, _ = await TicketConfig.get_or_create(guild_id=ctx.guild.id)
        cfg.level_role_id = role.id
        await cfg.save()
        await ctx.reply(f"✅ Level reward role set to {role.mention}.")

    @commands.hybrid_command(name="community", description="Show community features.")
    async def community(self, ctx):
        await ctx.reply("🎫 Tickets\n🏆 XP & Levels\n🎮 PUBG MOBILE / BGMI Esports\n🏆 Scrims & Tournaments")


async def setup(bot):
    await bot.add_cog(Community(bot))
