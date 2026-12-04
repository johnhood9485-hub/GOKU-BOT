from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import discord

CATEGORIES = ("T1", "T1Q", "T2", "T2Q", "T3", "Open")
SETTINGS_FILE = Path("idp_settings.json")


def section_name(guild_id: int, key: str) -> str:
    settings = load_settings(guild_id)
    return str(settings.get("section_names", {}).get(key, key))[:80]


def load_settings(guild_id: int) -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return data.setdefault(str(guild_id), {})
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def save_settings(guild_id: int, settings: dict) -> None:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        data = {}
    data[str(guild_id)] = settings
    SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def parse_channel_id(value: str) -> int | None:
    match = re.search(r"\d{15,22}", value or "")
    return int(match.group()) if match else None


def parse_match_time(value: str, now: datetime) -> datetime:
    """Accept YYYY-MM-DD HH:MM or YYYY-MM-DDTHH:MM in bot local timezone."""
    parsed = datetime.fromisoformat(value.strip().replace(" ", "T", 1))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=now.tzinfo)
    return parsed


def _can_manage_idp(interaction: discord.Interaction, guild_id: int) -> bool:
    guild = interaction.guild
    user = interaction.user
    if guild is None or guild.id != guild_id:
        return False
    permissions = getattr(user, "guild_permissions", None)
    if permissions and (permissions.manage_guild or permissions.manage_channels):
        return True
    settings = load_settings(guild_id)
    manager_role = guild.get_role(int(settings.get("manager_role_id") or 0))
    roles = getattr(user, "roles", ())
    return bool(
        (manager_role and manager_role in roles)
        or any(getattr(role, "name", "").lower() == "scrims-mod" for role in roles)
    )


class CategorySelect(discord.ui.Select):
    def __init__(self, dashboard: "IdpDashboard"):
        # discord.ui.Item already defines a read-only `parent` property.
        # Keep the owning dashboard under a distinct attribute.
        self.dashboard = dashboard
        super().__init__(
            placeholder="Select IDP section (T1 / T1Q / T2 / T2Q / T3 / Open)",
            min_values=1, max_values=1,
            options=[discord.SelectOption(label=section_name(dashboard.guild_id, x), value=x, description=f"Manage {section_name(dashboard.guild_id, x)} IDP channel and schedule") for x in CATEGORIES],
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        self.dashboard.category = self.values[0]
        await interaction.response.edit_message(embed=self.dashboard.make_embed(), view=self.dashboard)


class CategoryConfigModal(discord.ui.Modal):
    def __init__(self, view: "IdpDashboard"):
        self.dashboard = view
        category = view.category
        current = load_settings(view.guild_id).get("categories", {}).get(category, {})
        super().__init__(title=f"Configure {section_name(view.guild_id, category)} IDP"[:45])
        self.channel = discord.ui.TextInput(label="IDP Text Channel (mention or ID)", placeholder="#t1-idp or channel ID", default=str(current.get("channel_id", "")), required=True, max_length=25)
        self.match_time = discord.ui.TextInput(label="Match Date & Time (Asia/Kolkata)", placeholder="2026-11-12 19:30", default=current.get("match_time", ""), required=True, max_length=32)
        self.last_kick = discord.ui.TextInput(label="Last Kick", placeholder="7:25 PM", default=current.get("last_kick", ""), required=False, max_length=40)
        self.match_start = discord.ui.TextInput(label="Match Start", placeholder="7:30 PM", default=current.get("match_start", ""), required=False, max_length=40)
        self.help_vc = discord.ui.TextInput(label="Help Voice Channel (mention or ID)", placeholder="Voice channel ID (optional)", default=str(current.get("help_vc_id") or ""), required=False, max_length=25)
        for item in (self.channel, self.match_time, self.last_kick, self.match_start, self.help_vc):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        channel_id = parse_channel_id(str(self.channel.value))
        channel = interaction.guild.get_channel(channel_id) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("Please provide a valid text channel mention or ID.", ephemeral=True)
        try:
            match_time = parse_match_time(str(self.match_time.value), interaction.client.current_time)
        except ValueError:
            return await interaction.response.send_message("Invalid date/time. Use `YYYY-MM-DD HH:MM` (24-hour format).", ephemeral=True)
        if match_time <= interaction.client.current_time:
            return await interaction.response.send_message("Match date/time must be in the future.", ephemeral=True)
        help_vc_id = parse_channel_id(str(self.help_vc.value)) if self.help_vc.value else None
        if help_vc_id and not isinstance(interaction.guild.get_channel(help_vc_id), discord.VoiceChannel):
            return await interaction.response.send_message("Help VC must be a valid voice channel mention or ID.", ephemeral=True)
        settings = load_settings(interaction.guild_id)
        categories = settings.setdefault("categories", {})
        categories[self.dashboard.category] = {
            "channel_id": channel.id,
            "match_time": match_time.isoformat(),
            "last_kick": str(self.last_kick.value).strip(),
            "match_start": str(self.match_start.value).strip(),
            "help_vc_id": help_vc_id,
        }
        save_settings(interaction.guild_id, settings)
        await interaction.response.send_message(f"Saved **{self.dashboard.category}** IDP configuration: {channel.mention} · <t:{int(match_time.timestamp())}:F>", ephemeral=True)
        await self.dashboard.refresh_message()


class CreateIdpModal(discord.ui.Modal):
    def __init__(self, view: "IdpDashboard"):
        self.dashboard = view
        super().__init__(title=f"Create {section_name(view.guild_id, view.category)} IDP"[:45])
        self.room_id = discord.ui.TextInput(label="Room ID", max_length=100)
        self.password = discord.ui.TextInput(label="Room Password", max_length=100)
        self.map_name = discord.ui.TextInput(label="Map", placeholder="Erangel / Miramar / Sanhok", max_length=50)
        self.role = discord.ui.TextInput(label="Role to ping (optional)", placeholder="Role mention or role ID", required=False, max_length=30)
        for item in (self.room_id, self.password, self.map_name, self.role):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        settings = load_settings(interaction.guild_id)
        config = settings.get("categories", {}).get(self.dashboard.category, {})
        channel = interaction.guild.get_channel(config.get("channel_id", 0))
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(f"Configure the **{self.dashboard.category}** IDP channel first using **Configure Channel & Time**.", ephemeral=True)
        role_id = parse_channel_id(str(self.role.value))
        role = interaction.guild.get_role(role_id) if role_id else None
        match_time = config.get("match_time", "")
        try:
            when = parse_match_time(match_time, interaction.client.current_time)
        except (ValueError, TypeError):
            return await interaction.response.send_message("This section has an invalid match time. Reconfigure it first.", ephemeral=True)
        help_vc = interaction.guild.get_channel(config.get("help_vc_id", 0))
        embed = discord.Embed(title=f"📌 {section_name(interaction.guild_id, self.dashboard.category)} · {interaction.guild.name} IDP", color=0x00D6A0)
        embed.add_field(name="Room ID", value=str(self.room_id.value), inline=True)
        embed.add_field(name="Password", value=str(self.password.value), inline=True)
        embed.add_field(name="Map", value=str(self.map_name.value), inline=True)
        embed.add_field(name="Last Kick", value=config.get("last_kick") or "Not set", inline=True)
        embed.add_field(name="Match Start", value=config.get("match_start") or f"<t:{int(when.timestamp())}:t>", inline=True)
        embed.add_field(name="Match Time", value=f"<t:{int(when.timestamp())}:F> (<t:{int(when.timestamp())}:R>)", inline=False)
        embed.add_field(name="Help VC", value=help_vc.mention if isinstance(help_vc, discord.VoiceChannel) else "Not configured", inline=False)
        embed.set_footer(text=f"DORAEMON IDP • {section_name(interaction.guild_id, self.dashboard.category)}")
        content = role.mention if role else None
        try:
            await channel.send(content=content, embed=embed, allowed_mentions=discord.AllowedMentions(roles=True))
        except discord.Forbidden:
            return await interaction.response.send_message(f"I cannot send messages in {channel.mention}. Check View Channel, Send Messages and Embed Links permissions.", ephemeral=True)
        except discord.HTTPException as exc:
            return await interaction.response.send_message(f"Discord rejected the IDP message (HTTP {exc.status}, code {exc.code}). Check the channel permissions and message fields.", ephemeral=True)
        await interaction.response.send_message(f"{self.dashboard.category} IDP posted in {channel.mention}.", ephemeral=True)


class RenameSectionModal(discord.ui.Modal):
    def __init__(self, view: "IdpDashboard"):
        self.dashboard = view
        current = section_name(view.guild_id, view.category)
        super().__init__(title=f"Rename {current} section"[:45])
        self.new_name = discord.ui.TextInput(
            label="New section name", default=current, min_length=1, max_length=80
        )
        self.add_item(self.new_name)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.guild is None or not _can_manage_idp(interaction, self.dashboard.guild_id):
            return await interaction.response.send_message("Only IDP staff can rename sections.", ephemeral=True)
        settings = load_settings(self.dashboard.guild_id)
        names = settings.setdefault("section_names", {})
        value = str(self.new_name.value).strip()
        if not value:
            return await interaction.response.send_message("Section name cannot be empty.", ephemeral=True)
        names[self.dashboard.category] = value
        save_settings(self.dashboard.guild_id, settings)
        await interaction.response.send_message(
            f"Renamed section **{self.dashboard.category}** to **{value}**.", ephemeral=True
        )
        await self.dashboard.refresh_message()


class IdpDashboard(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=600)
        self.ctx = ctx
        self.guild_id = ctx.guild.id
        self.category = "T1"
        self.message = None
        self.add_item(CategorySelect(self))

    def make_embed(self) -> discord.Embed:
        settings = load_settings(self.guild_id)
        categories = settings.get("categories", {})
        lines = []
        for name in CATEGORIES:
            display_name = section_name(self.guild_id, name)
            cfg = categories.get(name, {})
            channel = self.ctx.guild.get_channel(cfg.get("channel_id", 0))
            if cfg:
                try:
                    when = parse_match_time(cfg.get("match_time", ""), self.ctx.bot.current_time)
                    time_text = f"<t:{int(when.timestamp())}:f>"
                except (ValueError, TypeError):
                    time_text = "Invalid time"
                lines.append(f"**{display_name}** · {channel.mention if channel else '⚠️ Channel not found'} · {time_text}")
            else:
                lines.append(f"**{display_name}** · Not configured")
        selected = categories.get(self.category, {})
        channel = self.ctx.guild.get_channel(selected.get("channel_id", 0))
        try:
            when = parse_match_time(selected.get("match_time", ""), self.ctx.bot.current_time)
            selected_time = f"<t:{int(when.timestamp())}:F>"
        except (ValueError, TypeError):
            selected_time = "Not configured"
        embed = discord.Embed(title="📌 DORAEMON's IDP Manager", color=0x00D6A0)
        embed.description = "Create and schedule IDPs independently for each tier. Select a section, configure its channel/time, then create its IDP or schedule a reminder."
        embed.add_field(name="IDP Sections", value="\n".join(lines), inline=False)
        embed.add_field(name=f"Selected: {section_name(self.guild_id, self.category)}", value=f"**Channel:** {channel.mention if channel else 'Not configured'}\n**Match:** {selected_time}\n**Reminder:** {settings.get('reminder_minutes', 15)} minutes before match", inline=False)
        embed.set_footer(text="DORAEMON • IDP Control Panel")
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if _can_manage_idp(interaction, self.guild_id):
            return True
        if not interaction.response.is_done():
            await interaction.response.send_message(
                "You need Manage Server, Manage Channels, scrims-mod, or the configured IDP Manager role to use this panel.",
                ephemeral=True,
            )
        return False

    async def refresh_message(self):
        if self.message:
            try:
                await self.message.edit(embed=self.make_embed(), view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Create IDP", emoji="➕", style=discord.ButtonStyle.success, row=1)
    async def create_idp(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreateIdpModal(self))

    @discord.ui.button(label="Configure Channel & Time", emoji="⚙️", style=discord.ButtonStyle.primary, row=1)
    async def configure(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CategoryConfigModal(self))

    @discord.ui.button(label="Rename Section", emoji="✏️", style=discord.ButtonStyle.secondary, row=2)
    async def rename_section(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(RenameSectionModal(self))

    @discord.ui.button(label="Set Reminder", emoji="🔔", style=discord.ButtonStyle.secondary, row=1)
    async def reminder(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = load_settings(self.guild_id)
        config = settings.get("categories", {}).get(self.category, {})
        try:
            when = parse_match_time(config.get("match_time", ""), interaction.client.current_time)
        except (ValueError, TypeError):
            return await interaction.response.send_message("Configure this section's match date/time first.", ephemeral=True)
        lead = int(settings.get("reminder_minutes", 15))
        from datetime import timedelta
        remind_at = when - timedelta(minutes=lead)
        if remind_at <= interaction.client.current_time:
            return await interaction.response.send_message("Reminder time has already passed. Update the match time or reminder lead time.", ephemeral=True)
        reminder_service = getattr(interaction.client, "reminders", None)
        if reminder_service is None:
            return await interaction.response.send_message(
                "The Reminders service is not loaded. Enable the Reminders extension and restart the bot.",
                ephemeral=True,
            )
        try:
            await reminder_service.create_timer(remind_at, "idp_category_reminder", guild_id=self.guild_id, category=self.category)
        except Exception as exc:
            return await interaction.response.send_message(f"Could not schedule reminder: {type(exc).__name__}: {exc}", ephemeral=True)
        await interaction.response.send_message(f"🔔 **{self.category}** reminder scheduled for <t:{int(remind_at.timestamp())}:F>.", ephemeral=True)

    @discord.ui.button(label="Reminder Lead Time", emoji="⏱️", style=discord.ButtonStyle.secondary, row=2)
    async def reminder_lead(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ReminderLeadModal(self))


class ReminderLeadModal(discord.ui.Modal):
    def __init__(self, view: IdpDashboard):
        self.dashboard = view
        super().__init__(title="IDP Reminder Lead Time")
        self.minutes = discord.ui.TextInput(label="Minutes before match (1-180)", default=str(load_settings(view.guild_id).get("reminder_minutes", 15)), max_length=3)
        self.add_item(self.minutes)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            minutes = int(str(self.minutes.value))
        except ValueError:
            return await interaction.response.send_message("Enter a whole number from 1 to 180.", ephemeral=True)
        if not 1 <= minutes <= 180:
            return await interaction.response.send_message("Reminder lead time must be between 1 and 180 minutes.", ephemeral=True)
        settings = load_settings(self.dashboard.guild_id)
        settings["reminder_minutes"] = minutes
        save_settings(self.dashboard.guild_id, settings)
        await interaction.response.send_message(f"IDP reminders will be sent {minutes} minutes before each section's match.", ephemeral=True)
        await self.dashboard.refresh_message()
