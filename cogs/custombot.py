"""Server-specific DORAEMON branding panel (prefix command only)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import discord
from discord.ext import commands

from core import Cog, Context
from models import Guild


def _valid_image_url(value: str) -> bool:
    return value.lower().startswith(("https://", "http://")) and len(value) <= 1000


class BrandingModal(discord.ui.Modal):
    def __init__(self, panel: "CustomBotPanel", setting: str, current: str = ""):
        self.panel = panel
        self.setting = setting
        labels = {
            "avatar": ("Server Embed Avatar URL", "HTTPS image URL; this is shown in this server's embeds"),
            "banner": ("Server Embed Banner URL", "HTTPS image URL; shown in this server's embeds"),
            "footer": ("Embed Footer", "Footer text for bot embeds in this server"),
            "color": ("Embed Colour", "Hex colour, e.g. #5865F2"),
            "bio": ("Server Bot Bio", "Short description shown in bot embeds in this server"),
        }
        label, placeholder = labels[setting]
        super().__init__(title=f"Set Server {setting.title()}", timeout=180)
        self.value = discord.ui.TextInput(
            label=label, placeholder=placeholder, default=current[:4000] if current else None,
            required=(setting != "banner" and setting != "avatar"),
            max_length=1000 if setting in {"avatar", "banner"} else (200 if setting == "footer" else (300 if setting == "bio" else 7)),
            style=discord.TextStyle.paragraph if setting == "bio" else discord.TextStyle.short,
        )
        self.add_item(self.value)

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild_id or (
            interaction.user.id != self.panel.owner_id
            and not getattr(interaction.user.guild_permissions, "manage_guild", False)
        ):
            return await interaction.response.send_message(
                "You need Manage Server permission to change this server's branding.", ephemeral=True
            )
        value = str(self.value.value).strip()
        if self.setting in {"avatar", "banner"} and value and not _valid_image_url(value):
            return await interaction.response.send_message("Please provide a valid HTTP(S) image URL.", ephemeral=True)
        if self.setting == "color":
            raw = value.removeprefix("#")
            if not re.fullmatch(r"[0-9a-fA-F]{6}", raw):
                return await interaction.response.send_message("Use a six-digit hex colour, e.g. `#5865F2`.", ephemeral=True)
            value = str(int(raw, 16))
        await self.panel.cog.set_guild_setting(interaction.guild_id, self.setting, value)
        await interaction.response.send_message(f"Server-specific **{self.setting}** setting saved.", ephemeral=True)
        await self.panel.cog.refresh_panel(self.panel)


class CustomBotPanel(discord.ui.View):
    def __init__(self, cog: "CustomBot", guild_id: int, owner_id: int):
        super().__init__(timeout=300)
        self.cog = cog
        self.guild_id = guild_id
        self.owner_id = owner_id
        self.message = None
        options = [
            discord.SelectOption(label="Avatar", value="avatar", description="Server-specific avatar for bot embeds", emoji="🖼️"),
            discord.SelectOption(label="Banner", value="banner", description="Server-specific banner for bot embeds", emoji="🌄"),
            discord.SelectOption(label="Footer", value="footer", description="Default footer for this server", emoji="📝"),
            discord.SelectOption(label="Embed Colour", value="color", description="Default embed colour for this server", emoji="🎨"),
            discord.SelectOption(label="Bio", value="bio", description="Short bio shown in this server's embeds", emoji="ℹ️"),
        ]
        self.add_item(BrandingSelect(self, options))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.guild_id != self.guild_id:
            await interaction.response.send_message("This panel belongs to another server.", ephemeral=True)
            return False
        if interaction.user.id != self.owner_id and not getattr(interaction.user.guild_permissions, "manage_guild", False):
            await interaction.response.send_message("You need Manage Server permission to use this panel.", ephemeral=True)
            return False
        return True


class BrandingSelect(discord.ui.Select):
    def __init__(self, panel: CustomBotPanel, options):
        self.panel = panel
        super().__init__(placeholder="Choose what to customize…", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        setting = self.values[0]
        current = await self.panel.cog.get_guild_setting(self.panel.guild_id, setting)
        if setting == "color" and current is not None:
            current = f"#{int(current):06X}"
        await interaction.response.send_modal(BrandingModal(self.panel, setting, str(current or "")))


class CustomBot(Cog, name="Bot Customization"):
    def __init__(self, bot):
        self.bot = bot
        self.settings_path = Path(__file__).resolve().parents[1] / "data" / "guild_branding.json"
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.settings = json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.settings = {}
        self.bot.guild_branding = self.settings

    async def _manage_guild(self, ctx: Context) -> bool:
        if not ctx.guild or not ctx.author.guild_permissions.manage_guild:
            await ctx.error("You need **Manage Server** permission to customize this server.")
            return False
        return True

    async def get_guild_setting(self, guild_id: int, key: str):
        if key in {"color", "footer"}:
            # Tortoise ORM get_or_create() returns (instance, created), not
            # the model instance directly. Unpack the tuple before reading fields.
            guild, _created = await Guild.get_or_create(guild_id=int(guild_id))
            return guild.embed_color if key == "color" else guild.embed_footer
        return self.settings.get(str(guild_id), {}).get(key, "")

    async def set_guild_setting(self, guild_id: int, key: str, value: str):
        if key == "color":
            await Guild.get_or_create(guild_id=guild_id)
            await Guild.filter(guild_id=guild_id).update(embed_color=int(value))
            await self.bot.cache.update_guild_cache(guild_id)
        elif key == "footer":
            await Guild.get_or_create(guild_id=guild_id)
            await Guild.filter(guild_id=guild_id).update(embed_footer=value or "none")
            await self.bot.cache.update_guild_cache(guild_id)
        else:
            self.settings.setdefault(str(guild_id), {})[key] = value
            self.settings_path.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        self.bot.guild_branding = self.settings

    async def refresh_panel(self, panel):
        if panel.message:
            await panel.message.edit(embed=await self.make_panel_embed(panel.guild_id), view=panel)

    async def make_panel_embed(self, guild_id: int):
        guild = await self.bot.fetch_guild(guild_id)
        color = await self.get_guild_setting(guild_id, "color")
        embed = discord.Embed(
            title="DORAEMON • Server Bot Customization",
            description=(
                f"Customize how DORAEMON embeds appear **in {guild.name} only**.\n\n"
                "Choose a setting from the menu below. Changes are applied immediately to DORAEMON embeds sent in this server only. "
                "Discord bot account avatar and profile banner are global and cannot be different per server."
            ),
            color=discord.Color(int(color or 0x5865F2)),
        )
        avatar = await self.get_guild_setting(guild_id, "avatar")
        banner = await self.get_guild_setting(guild_id, "banner")
        footer = await self.get_guild_setting(guild_id, "footer")
        bio = await self.get_guild_setting(guild_id, "bio")
        embed.add_field(name="Embed Avatar", value="Custom set" if avatar else "Default DORAEMON avatar", inline=True)
        embed.add_field(name="Banner", value="Custom set" if banner else "Not set", inline=True)
        embed.add_field(name="Footer", value=(footer or "Default")[:200], inline=False)
        embed.add_field(name="Bio", value=(bio or "Not set")[:300], inline=False)
        embed.set_footer(text="Server-specific embed branding • Manage Server required")
        if avatar:
            embed.set_thumbnail(url=avatar)
        if banner:
            embed.set_image(url=banner)
        return embed

    @commands.group(name="custombot", invoke_without_command=True)
    @commands.guild_only()
    async def custombot(self, ctx: Context):
        if not await self._manage_guild(ctx):
            return
        view = CustomBotPanel(self, ctx.guild.id, ctx.author.id)
        msg = await ctx.send(embed=await self.make_panel_embed(ctx.guild.id), view=view)
        view.message = msg

    @custombot.command(name="reset")
    async def reset(self, ctx: Context, setting: str = "all"):
        if not await self._manage_guild(ctx):
            return
        allowed = {"avatar", "banner", "bio", "footer", "color", "all"}
        setting = setting.lower()
        if setting not in allowed:
            return await ctx.error("Choose avatar, banner, bio, footer, color, or all.")
        keys = ["avatar", "banner", "bio", "footer", "color"] if setting == "all" else [setting]
        for key in keys:
            if key in {"color", "footer"}:
                await Guild.get_or_create(guild_id=int(ctx.guild.id))
                if key == "color":
                    await Guild.filter(guild_id=ctx.guild.id).update(embed_color=65459)
                else:
                    await Guild.filter(guild_id=ctx.guild.id).update(embed_footer="DORAEMON • PUBG Mobile Scrims")
            else:
                self.settings.setdefault(str(ctx.guild.id), {}).pop(key, None)
        self.settings_path.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        self.bot.guild_branding = self.settings
        await self.bot.cache.update_guild_cache(ctx.guild.id)
        await ctx.success(f"Reset `{setting}` customization for this server.")

async def setup(bot):
    await bot.add_cog(CustomBot(bot))
