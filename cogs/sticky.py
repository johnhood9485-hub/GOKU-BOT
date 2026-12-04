from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path
from typing import Optional

import discord
from discord.ext import commands, tasks


DB_PATH = Path(__file__).resolve().parent.parent / "sticky.sqlite3"
MAX_CONTENT = 4000


class StickyStore:
    """Small, isolated SQLite store for sticky-message configuration."""

    def __init__(self, path: Path = DB_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS stickies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    owner_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    format TEXT NOT NULL DEFAULT 'embed',
                    threshold INTEGER NOT NULL DEFAULT 5,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    auto_delete INTEGER NOT NULL DEFAULT 0,
                    time_interval INTEGER NOT NULL DEFAULT 0,
                    last_message_id INTEGER,
                    message_count INTEGER NOT NULL DEFAULT 0,
                    last_refresh REAL NOT NULL DEFAULT 0
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_stickies_guild ON stickies(guild_id)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_stickies_channel ON stickies(channel_id)")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def all(self, guild_id: int):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM stickies WHERE guild_id=? ORDER BY id", (guild_id,)
            ).fetchall()]

    def get(self, sticky_id: int, guild_id: int):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM stickies WHERE id=? AND guild_id=?", (sticky_id, guild_id)
            ).fetchone()
            return dict(row) if row else None

    def create(self, guild_id: int, channel_id: int, owner_id: int, content: str):
        with self.connect() as db:
            cur = db.execute(
                "INSERT INTO stickies(guild_id,channel_id,owner_id,content) VALUES(?,?,?,?)",
                (guild_id, channel_id, owner_id, content),
            )
            return cur.lastrowid

    def update(self, sticky_id: int, guild_id: int, **values):
        allowed = {"channel_id", "content", "format", "threshold", "enabled",
                   "auto_delete", "time_interval", "last_message_id",
                   "message_count", "last_refresh"}
        values = {k: v for k, v in values.items() if k in allowed}
        if not values:
            return
        assignments = ", ".join(f"{k}=?" for k in values)
        with self.connect() as db:
            db.execute(
                f"UPDATE stickies SET {assignments} WHERE id=? AND guild_id=?",
                (*values.values(), sticky_id, guild_id),
            )

    def delete(self, sticky_id: int, guild_id: int):
        with self.connect() as db:
            db.execute("DELETE FROM stickies WHERE id=? AND guild_id=?", (sticky_id, guild_id))

    def delete_all(self, guild_id: int):
        with self.connect() as db:
            db.execute("DELETE FROM stickies WHERE guild_id=?", (guild_id,))


def can_manage(member: discord.Member) -> bool:
    return member.guild_permissions.manage_messages or member.guild_permissions.administrator


class StickyContentModal(discord.ui.Modal, title="Set Sticky Content"):
    content = discord.ui.TextInput(
        label="Sticky message content",
        placeholder="Enter the message to keep at the bottom of the channel...",
        style=discord.TextStyle.paragraph,
        max_length=MAX_CONTENT,
        required=True,
    )

    def __init__(self, view: "StickyConfigView"):
        super().__init__()
        self.config_view = view
        self.content.default = view.content or ""

    async def on_submit(self, interaction: discord.Interaction):
        self.config_view.content = str(self.content.value).strip()
        await self.config_view.refresh(interaction, "<a:approved:1569900594011836506> Sticky content updated.")


class StickyTriggerModal(discord.ui.Modal, title="Message Trigger"):
    amount = discord.ui.TextInput(
        label="Refresh after how many messages?",
        placeholder="5",
        default="5",
        min_length=1,
        max_length=4,
    )

    def __init__(self, view: "StickyConfigView"):
        super().__init__()
        self.config_view = view
        self.amount.default = str(view.threshold)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            value = int(self.amount.value)
            if not 1 <= value <= 500:
                raise ValueError
        except ValueError:
            return await interaction.response.send_message(
                "<a:mark_wrong:1567774287312588832> Enter a whole number between 1 and 500.", ephemeral=True
            )
        self.config_view.threshold = value
        await self.config_view.refresh(interaction, f"<a:approved:1569900594011836506> Message trigger set to {value}.")


class StickyTimeModal(discord.ui.Modal, title="Time Trigger"):
    seconds = discord.ui.TextInput(
        label="Refresh interval in seconds (0 disables)",
        placeholder="0",
        default="0",
        min_length=1,
        max_length=6,
    )

    def __init__(self, view: "StickyConfigView"):
        super().__init__()
        self.config_view = view
        self.seconds.default = str(view.time_interval)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            value = int(self.seconds.value)
            if value != 0 and not 30 <= value <= 86400:
                raise ValueError
        except ValueError:
            return await interaction.response.send_message(
                "<a:mark_wrong:1567774287312588832> Use 0 to disable, or choose 30–86400 seconds.", ephemeral=True
            )
        self.config_view.time_interval = value
        await self.config_view.refresh(interaction, "<a:tick_tick:1567774293117509727> Time trigger updated.")


class StickyConfigView(discord.ui.View):
    def __init__(self, cog: "Sticky", ctx_or_interaction, sticky_id: Optional[int] = None):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild = ctx_or_interaction.guild
        self.owner_id = (ctx_or_interaction.author.id if isinstance(ctx_or_interaction, commands.Context)
                         else ctx_or_interaction.user.id)
        self.sticky_id = sticky_id
        self.channel_id = None
        self.content = ""
        self.format = "embed"
        self.threshold = 5
        self.enabled = True
        self.auto_delete = False
        self.time_interval = 0
        if sticky_id:
            row = cog.store.get(sticky_id, self.guild.id)
            if row:
                self.channel_id = row["channel_id"]
                self.content = row["content"]
                self.format = row["format"]
                self.threshold = row["threshold"]
                self.enabled = bool(row["enabled"])
                self.auto_delete = bool(row["auto_delete"])
                self.time_interval = row["time_interval"]
        self.add_item(StickyChannelSelect(self))
        self._build_buttons()

    def _build_buttons(self):
        self.add_item(StickyConfigButton(self, "Set Content", "📋", discord.ButtonStyle.primary, "content"))
        self.add_item(StickyConfigButton(self, "Toggle Format", "<a:swap:1569230953191186452>", discord.ButtonStyle.success, "format"))
        self.add_item(StickyConfigButton(self, "Message Trigger", "<a:box:1569527788007067668>", discord.ButtonStyle.secondary, "messages"))
        self.add_item(StickyConfigButton(self, "Time Trigger", "<a:timer:1569527820806266911>", discord.ButtonStyle.secondary, "time"))
        self.add_item(StickyConfigButton(self, "Auto Delete", "<a:sync:1569759401101889617>", discord.ButtonStyle.secondary, "delete"))
        self.add_item(StickyConfigButton(self, "Save Sticky", "<a:verifiedorange:1574073171647402104>", discord.ButtonStyle.success, "save"))
        self.add_item(StickyConfigButton(self, "Close", "<a:cross:1568286886537990236>", discord.ButtonStyle.danger, "close"))

    def embed(self, notice: str = ""):
        channel = self.guild.get_channel(self.channel_id) if self.channel_id else None
        embed = discord.Embed(
            title="New Sticky Configuration",
            description=notice or "Configure your sticky message below.",
            color=self.cog.bot.color,
        )
        embed.add_field(name="Channel", value=channel.mention if channel else "Not set", inline=True)
        embed.add_field(name="Content", value=(self.content[:900] if self.content else "Not set"), inline=False)
        embed.add_field(name="Format", value=self.format.title(), inline=True)
        embed.add_field(name="Triggers", value=f"Messages: {self.threshold}" + (
            f"\nTime: {self.time_interval}s" if self.time_interval else ""
        ), inline=True)
        embed.add_field(name="Auto Delete", value="Enabled" if self.auto_delete else "Disabled", inline=True)
        embed.add_field(name="Status", value="<a:add:1569762214733291641> Enabled" if self.enabled else "<a:Subtract:1569762218650763386> Disabled", inline=True)
        embed.set_footer(text="DORAEMON • Sticky Messages")
        return embed

    async def refresh(self, interaction: discord.Interaction, notice: str):
        await interaction.response.edit_message(embed=self.embed(notice), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id and not can_manage(interaction.user):
            await interaction.response.send_message("<a:mark_wrong:1567774287312588832> Only the panel creator or server staff can use this panel.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True


class StickyChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, config_view: StickyConfigView):
        super().__init__(
            placeholder="<a:announcement:1568605766557106217> Set Channel",
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            min_values=1,
            max_values=1,
            row=0,
        )
        self.config_view = config_view

    async def callback(self, interaction: discord.Interaction):
        channel = self.values[0]
        self.config_view.channel_id = channel.id
        await self.config_view.refresh(interaction, f"<a:tick_tick:1567774293117509727> Target channel set to {channel.mention}.")


class StickyConfigButton(discord.ui.Button):
    def __init__(self, view: StickyConfigView, label, emoji, style, action):
        rows = {"content": 1, "format": 1, "messages": 2, "time": 2,
                "delete": 3, "save": 4, "close": 4}
        super().__init__(label=label, emoji=emoji, style=style, row=rows[action])
        self.config_view = view
        self.action = action

    async def callback(self, interaction: discord.Interaction):
        v = self.config_view
        if self.action == "content":
            return await interaction.response.send_modal(StickyContentModal(v))
        if self.action == "format":
            v.format = "text" if v.format == "embed" else "embed"
            return await v.refresh(interaction, f"<a:tick_tick:1567774293117509727> Format changed to **{v.format.title()}**.")
        if self.action == "messages":
            return await interaction.response.send_modal(StickyTriggerModal(v))
        if self.action == "time":
            return await interaction.response.send_modal(StickyTimeModal(v))
        if self.action == "delete":
            v.auto_delete = not v.auto_delete
            return await v.refresh(interaction, f"<a:tick_tick:1567774293117509727> Auto Delete {'enabled' if v.auto_delete else 'disabled'}.")
        if self.action == "close":
            return await interaction.response.edit_message(content="Sticky configuration closed.", embed=None, view=None)
        if self.action == "save":
            if not v.channel_id or not v.content:
                return await interaction.response.send_message(
                    "<a:mark_wrong:1567774287312588832> Set both a channel and content before saving.", ephemeral=True
                )
            channel = v.guild.get_channel(v.channel_id)
            if not isinstance(channel, discord.TextChannel):
                return await interaction.response.send_message("<a:mark_wrong:1567774287312588832> That channel is unavailable.", ephemeral=True)
            me = v.guild.me
            perms = channel.permissions_for(me)
            if not (perms.view_channel and perms.send_messages and perms.read_message_history):
                return await interaction.response.send_message(
                    f"<a:mark_wrong:1567774287312588832> I need View Channel, Send Messages and Read Message History in {channel.mention}.",
                    ephemeral=True,
                )
            if v.sticky_id:
                v.cog.store.update(v.sticky_id, v.guild.id, channel_id=v.channel_id,
                                  content=v.content, format=v.format, threshold=v.threshold,
                                  enabled=int(v.enabled), auto_delete=int(v.auto_delete),
                                  time_interval=v.time_interval)
                sticky_id = v.sticky_id
            else:
                sticky_id = v.cog.store.create(v.guild.id, v.channel_id, v.owner_id, v.content)
                v.cog.store.update(sticky_id, v.guild.id, format=v.format,
                                   threshold=v.threshold, enabled=int(v.enabled),
                                   auto_delete=int(v.auto_delete), time_interval=v.time_interval)
            await v.cog.refresh_sticky(v.guild, sticky_id)
            return await interaction.response.edit_message(
                content=f"<a:tick_tick:1567774293117509727> Sticky **#{sticky_id}** saved.", embed=None, view=None
            )


class StickyManageSelect(discord.ui.View):
    def __init__(self, cog: "Sticky", guild: discord.Guild, action: str, user_id: int):
        super().__init__(timeout=120)
        self.cog, self.guild, self.action, self.user_id = cog, guild, action, user_id
        rows = cog.store.all(guild.id)
        self.add_item(StickyRecordSelect(self, rows))

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id and not can_manage(interaction.user):
            await interaction.response.send_message("<a:mark_wrong:1567774287312588832> You cannot use this menu.", ephemeral=True)
            return False
        return True


class StickyRecordSelect(discord.ui.Select):
    def __init__(self, view: StickyManageSelect, rows):
        options = [
            discord.SelectOption(
                label=f"Sticky #{r['id']} • {r['content'][:70]}",
                value=str(r["id"]),
                description=f"<#{r['channel_id']}> • {r['format'].title()}",
            ) for r in rows[:25]
        ]
        super().__init__(placeholder="Choose a sticky message", options=options, min_values=1, max_values=1)
        self.parent_view = view

    async def callback(self, interaction: discord.Interaction):
        v = self.parent_view
        sticky_id = int(self.values[0])
        row = v.cog.store.get(sticky_id, v.guild.id)
        if not row:
            return await interaction.response.send_message("<a:mark_wrong:1567774287312588832> Sticky no longer exists.", ephemeral=True)
        if v.action == "edit":
            config = StickyConfigView(v.cog, interaction, sticky_id)
            return await interaction.response.send_message(embed=config.embed(), view=config, ephemeral=True)
        if v.action == "remove":
            await v.cog.delete_sticky(v.guild, sticky_id)
            return await interaction.response.edit_message(content=f"<a:trash:1569527810643460227> Sticky **#{sticky_id}** removed.", embed=None, view=None)
        if v.action == "toggle":
            enabled = not bool(row["enabled"])
            v.cog.store.update(sticky_id, v.guild.id, enabled=int(enabled))
            if enabled:
                await v.cog.refresh_sticky(v.guild, sticky_id)
            return await interaction.response.edit_message(
                content=f"<a:tick_tick:1567774293117509727> Sticky **#{sticky_id}** is now {'enabled' if enabled else 'disabled'}.",
                embed=None, view=None,
            )
        if v.action == "details":
            channel = v.guild.get_channel(row["channel_id"])
            embed = discord.Embed(title=f"Sticky Details • #{sticky_id}", color=v.cog.bot.color)
            embed.add_field(name="Channel", value=channel.mention if channel else "Deleted channel")
            embed.add_field(name="Format", value=row["format"].title())
            embed.add_field(name="Messages", value=str(row["threshold"]))
            embed.add_field(name="Time trigger", value=f"{row['time_interval']}s" if row["time_interval"] else "Disabled")
            embed.add_field(name="Auto Delete", value="Enabled" if row["auto_delete"] else "Disabled")
            embed.add_field(name="Status", value="Enabled" if row["enabled"] else "Disabled")
            return await interaction.response.send_message(embed=embed, ephemeral=True)


class StickyPanelView(discord.ui.View):
    def __init__(self, cog: "Sticky", user_id: int):
        super().__init__(timeout=180)
        self.cog, self.user_id = cog, user_id

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id and not can_manage(interaction.user):
            await interaction.response.send_message("<a:mark_wrong:1567774287312588832> Only the panel creator or staff can use this panel.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Create Sticky", emoji="<a:add:1569762214733291641>", style=discord.ButtonStyle.success, row=0)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button):
        config = StickyConfigView(self.cog, interaction)
        await interaction.response.send_message(embed=config.embed(), view=config, ephemeral=True)

    @discord.ui.button(label="Edit Sticky", emoji="<a:edit:1569527775176695838>", style=discord.ButtonStyle.primary, row=0)
    async def edit(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._select(interaction, "edit")

    @discord.ui.button(label="Remove Sticky", emoji="<a:cross:1568286886537990236>", style=discord.ButtonStyle.danger, row=1)
    async def remove(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._select(interaction, "remove")

    @discord.ui.button(label="Toggle Status", emoji="<a:utility:1567774294908473344>", style=discord.ButtonStyle.secondary, row=2)
    async def toggle(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._select(interaction, "toggle")

    @discord.ui.button(label="View Details", emoji="<a:misc:1569527798094237706>", style=discord.ButtonStyle.secondary, row=2)
    async def details(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._select(interaction, "details")

    @discord.ui.button(label="Remove All", emoji="<a:trash:1569527810643460227>", style=discord.ButtonStyle.danger, row=3)
    async def remove_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        rows = self.cog.store.all(interaction.guild.id)
        for row in rows:
            await self.cog.delete_sticky(interaction.guild, row["id"])
        await interaction.response.send_message(f"<a:trash:1569527810643460227> Removed **{len(rows)}** sticky message(s).", ephemeral=True)

    async def _select(self, interaction: discord.Interaction, action: str):
        rows = self.cog.store.all(interaction.guild.id)
        if not rows:
            return await interaction.response.send_message("There are no sticky messages in this server yet.", ephemeral=True)
        await interaction.response.send_message(
            "Select the sticky message to manage:",
            view=StickyManageSelect(self.cog, interaction.guild, action, interaction.user.id),
            ephemeral=True,
        )


class Sticky(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = StickyStore()
        self._locks: dict[int, asyncio.Lock] = {}
        self.time_refresh.start()

    def cog_unload(self):
        self.time_refresh.cancel()

    @commands.command(name="sticky", aliases=["stickies"], help="Open the server sticky-message manager.")
    @commands.guild_only()
    async def sticky(self, ctx: commands.Context):
        if not can_manage(ctx.author):
            return await ctx.reply("<a:mark_wrong:1567774287312588832> You need **Manage Messages** permission to manage stickies.")
        rows = self.store.all(ctx.guild.id)
        embed = discord.Embed(
            title="Doreamon - Sticky Messages",
            description=("Click **Create Sticky** to create your first sticky message."
                         if not rows else "Manage this server's sticky messages using the buttons below."),
            color=self.bot.color,
        )
        if self.bot.user and self.bot.user.display_avatar:
            embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        embed.set_footer(text=f"Total Stickies in this server: {len(rows)}")
        await ctx.reply(embed=embed, view=StickyPanelView(self, ctx.author.id))

    async def delete_sticky(self, guild: discord.Guild, sticky_id: int):
        row = self.store.get(sticky_id, guild.id)
        if not row:
            return
        channel = guild.get_channel(row["channel_id"])
        if channel and row["last_message_id"]:
            try:
                await channel.get_partial_message(row["last_message_id"]).delete()
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass
        self.store.delete(sticky_id, guild.id)

    async def refresh_sticky(self, guild: discord.Guild, sticky_id: int):
        row = self.store.get(sticky_id, guild.id)
        if not row or not row["enabled"]:
            return
        channel = guild.get_channel(row["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        lock = self._locks.setdefault(sticky_id, asyncio.Lock())
        async with lock:
            row = self.store.get(sticky_id, guild.id)
            if not row or not row["enabled"]:
                return
            if row["last_message_id"]:
                try:
                    await channel.get_partial_message(row["last_message_id"]).delete()
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            try:
                if row["format"] == "text":
                    sent = await channel.send(row["content"], allowed_mentions=discord.AllowedMentions.none())
                else:
                    embed = discord.Embed(description=row["content"], color=self.bot.color)
                    embed.set_footer(text="DORAEMON • Sticky Message")
                    sent = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            except (discord.Forbidden, discord.HTTPException):
                return
            import time
            self.store.update(sticky_id, guild.id, last_message_id=sent.id,
                              message_count=0, last_refresh=time.time())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild or message.author.bot:
            return
        for row in self.store.all(message.guild.id):
            if not row["enabled"] or row["channel_id"] != message.channel.id:
                continue
            count = row["message_count"] + 1
            self.store.update(row["id"], message.guild.id, message_count=count)
            if count >= row["threshold"]:
                await self.refresh_sticky(message.guild, row["id"])

    @tasks.loop(seconds=15)
    async def time_refresh(self):
        import time
        await self.bot.wait_until_ready()
        now = time.time()
        for guild in list(self.bot.guilds):
            for row in self.store.all(guild.id):
                interval = row["time_interval"]
                if row["enabled"] and interval and now - row["last_refresh"] >= interval:
                    await self.refresh_sticky(guild, row["id"])

    @time_refresh.before_loop
    async def before_time_refresh(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Sticky(bot))
