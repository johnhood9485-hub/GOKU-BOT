from __future__ import annotations

import asyncio
import random
import typing as T
from contextlib import suppress

import discord
from discord import ButtonStyle, Interaction, ui

from core import Context
from models import Scrim
from utils import discord_timestamp, emote, truncate_string

from ._ban import ScrimBanManager
from ._base import ScrimsView
from ._design import ScrimDesign
from ._edit import ScrimsEditor
from ._reserve import ScrimsSlotReserve
from ._slotlist import ManageSlotlist
from ._toggle import ScrimsToggle
from ._wiz import ScrimSetup


class ScrimsMain(ScrimsView):
    def __init__(self, ctx: Context):
        super().__init__(ctx, timeout=100)

        self.ctx = ctx

    async def initial_embed(self):
        # SERVER_LINK may be configured as a Discord server ID. Embed URLs must
        # be absolute HTTP(S) URLs; passing a numeric ID makes Discord reject
        # the entire message with HTTPException.
        server_link = getattr(self.ctx.bot.config, "SERVER_LINK", None)
        if not isinstance(server_link, str) or not server_link.startswith(("https://", "http://")):
            server_link = None

        _e = discord.Embed(
            color=0x00FFB3,
            title="<a:se_roles:1567774266793922680> DORAEMON's Smart Scrims Manager",
            url=server_link,
        )

        to_show = []
        for idx, _r in enumerate(await Scrim.filter(guild_id=self.ctx.guild.id).order_by("open_time"), start=1):
            to_show.append(
                f"`{idx:02}.` <:scrims:1567962701790052352> {str(_r)} - {discord_timestamp(_r.open_time,'t')}"
            )

        _e.description = "\n".join(to_show) if to_show else "```Click Create button for new Scrim.```"
        _e.description = truncate_string(_e.description, 3999)

        _e.set_footer(
            text=f"Total Scrims in this server: {len(to_show)}",
            icon_url=getattr(self.ctx.author.display_avatar, "url", None),
        )

        if not to_show:
            for _ in self.children[1:]:
                _.disabled = True

        return _e

    @discord.ui.button(label="Create Scrim", emoji="<a:add:1569762214733291641>", style=ButtonStyle.green)
    async def create_new_scrim(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()

        if not await self.ctx.is_premium_guild():
            if await Scrim.filter(guild_id=self.ctx.guild.id).count() >= 3:
                return await self.ctx.premium_mango("<a:cross:1568286886537990236> Only 3 scrims can be created with free plan.")

        self.stop()
        v = ScrimSetup(self.ctx)
        v.message = await self.message.edit(embed=v.initial_message(), view=v)

    @discord.ui.button(label="Edit Settings", emoji="<a:utility:1567774294908473344>", style=ButtonStyle.blurple)
    async def edit_scrim(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()
        scrim = await Scrim.show_selector(self.ctx, multi=False)
        self.stop()

        if not scrim:
            return

        v = ScrimsEditor(self.ctx, scrim)
        await v._add_buttons()
        v.message = await self.message.edit(embed=await v.initial_message, view=v)

    @discord.ui.button(label="Instant Start/Stop Reg", emoji="<a:play_pause:1571088590543519855>", style=ButtonStyle.green)
    async def toggle_reg(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()

        scrim = await Scrim.show_selector(
            self.ctx, multi=False, placeholder="<a:se_roles:1567774266793922680> Please select the scrim to stop or start registration."
        )
        self.stop()
        if not scrim:
            return

        v = ScrimsToggle(self.ctx, scrim)
        await v._add_buttons()
        v.message = await self.message.edit(embed=await v.initial_message, view=v)

    @discord.ui.button(label="Reserve Slots", emoji="<a:lock:1569230941044609146>", style=ButtonStyle.green)
    async def reserve_slots(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()
        scrim = await Scrim.show_selector(self.ctx, multi=False)
        self.stop()

        if not scrim:
            return

        view = ScrimsSlotReserve(self.ctx, scrim)
        await view.add_buttons()
        view.message = await self.message.edit(embed=await view.initial_embed, view=view)

    @discord.ui.button(label="Ban/Unban", emoji="<a:ban_unban:1571085887926702100>", style=ButtonStyle.red)
    async def ban_unban(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()

        scrim = await Scrim.show_selector(self.ctx, multi=False)
        self.stop()
        if not scrim:
            return

        v = ScrimBanManager(self.ctx, scrim)
        await v._add_buttons()
        v.message = await self.message.edit(embed=await v.initial_message, view=v)

    @discord.ui.button(label="Design", emoji="<a:design:1571092285742125177>", style=ButtonStyle.red)
    async def change_design(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()

        scrim = await Scrim.show_selector(self.ctx, multi=False)
        self.stop()

        if not scrim:
            return

        view = ScrimDesign(self.ctx, scrim)
        await view._add_buttons()
        view.message = await self.message.edit(embed=await view.initial_embed, view=view)

    @discord.ui.button(label="Manage Slotlist", emoji="✏️", style=ButtonStyle.blurple)
    async def manage_slotlist(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()

        scrim = await Scrim.show_selector(
            self.ctx, multi=False, placeholder="Please select the scrim to manage slotlist."
        )

        self.stop()

        if not scrim:
            return

        v = ScrimsView(self.ctx)
        v.add_item(ManageSlotlist(self.ctx, scrim))
        v.message = await self.message.edit(content="Please choose an action:", embed=None, view=v)

    @discord.ui.button(label="Enable/Disable",emoji="<a:enable:1569233124653797406>", style=discord.ButtonStyle.red)
    async def toggle(self, interaction: Interaction, button: ui.Button):
        await interaction.response.defer()
        scrims = await Scrim.show_selector(self.ctx, multi=True)
        if not scrims:
            return

        scrims = [scrims] if not isinstance(scrims, list) else scrims

        self.stop()
        for scrim in scrims:
            await scrim.make_changes(stoggle=not scrim.stoggle)

        await self.ctx.success(
            f"<a:verifiedorange:1574073171647402104> Done! Note that registration of disabled scrims will not be opened, until they are enabled back.", 6
        )

        v = ScrimsMain(self.ctx)
        v.message = await self.message.edit(embed=await v.initial_embed(), view=v)

    # @discord.ui.button(label="Scrim not working, Need Help!", style=ButtonStyle.red)
    # async def troubleshoot_scrim(self, interaction: Interaction, button: ui.Button):
    #     await interaction.response.defer()

    #     scrim = await Scrim.show_selector(
    #         self.ctx, multi=False, placeholder="Please select the scrim you need help with."
    #     )

    #     if not scrim:
    #         return

    #     _e = discord.Embed(
    #         color=self.bot.color, title="Join Support Server for more assistance", url=self.ctx.config.SERVER_LINK
    #     )
    #     _e.description = "**Analyzing {0}...**".format(scrim)

    #     m = await self.ctx.send(embed=_e)
    #     _results, t, x = [], emote.check, emote.xmark

    #     _results.append(
    #         (f"{<a:wrong:1574073173522255872>} Registration channel not found.", f"{<a:verifiedorange:1574073171647402104>} Registration channel found.")[bool(scrim.registration_channel)]
    #     )
    #     _results.append(
    #         (f"{<a:wrong:1574073173522255872>} Slotlist channel not found.", f"{<a:verifiedorange:1574073171647402104>} Slotlist channel found.")[bool(scrim.slotlist_channel)]
    #     )

    #     perms = False
    #     with suppress(AttributeError):
    #         perms = scrim.registration_channel.permissions_for(self.ctx.guild.me)
    #         perms = all(
    #             (
    #                 perms.manage_channels,
    #                 perms.manage_permissions,
    #                 perms.manage_messages,
    #                 perms.use_external_emojis,
    #                 perms.add_reactions,
    #                 perms.embed_links,
    #             )
    #         )
    #     _results.append(
    #         (f"{<a:wrong:1574073173522255872>} Need permissions in registration channel", f"{<a:verifiedorange:1574073171647402104>} Registration channel permissions are ok.")[perms]
    #     )

    #     _results.append((f"{<a:wrong:1574073173522255872>} Success Role not found.", f"{<a:verifiedorange:1574073171647402104>} Success Role found.")[bool(scrim.role)])
    #     _results.append(
    #         (f"{<a:wrong:1574073173522255872>} `Manage-Roles` perms required.", f"{<a:verifiedorange:1574073171647402104>} `Manage-Roles` perms found.")[
    #             scrim.guild.me.guild_permissions.manage_roles
    #         ]
    #     )

    #     role_perm = False
    #     if scrim.role:
    #         if not scrim.role >= scrim.guild.me.top_role:
    #             role_perm = True

    #     _results.append((f"{<a:wrong:1574073173522255872>} Success Role is above my toprole.", f"{<a:verifiedorange:1574073171647402104>} Success Role is below my toprole.")[role_perm])
    #     _results.append((f"{<a:wrong:1574073173522255872>} Open role not found.", f"{<a:verifiedorange:1574073171647402104>} Open role found.")[bool(scrim.open_role)])
    #     _results.append((f"{<a:wrong:1574073173522255872>} Logs-Channel not found", f"{<a:verifiedorange:1574073171647402104>} Logs-Channel found.")[bool(scrim.logschan)])
    #     _results.append(f"\n <a:loading_2_load:1567774262729904129> Registration open time is {discord_timestamp(scrim.open_time,'f')}")
    #     _results.append(f"{<a:tick_tick:1567774293117509727>} Scrim analyzing complete.")

    #     for _ in _results:
    #         _e.description += "\n" + _
    #         await asyncio.sleep(random.randint(1, 3))
    #         with suppress(discord.HTTPException):
    #             await m.edit(embed=_e)

    #     await self.ctx.safe_delete(m, 8)
