from __future__ import annotations

import typing as T
from enum import Enum

import discord

import config
from core import Context
from core.embeds import EmbedBuilder
from models import Scrim
from utils import regional_indicator as ri

from ._base import ScrimsButton, ScrimsView
from ._btns import Discard
from ._cdn import ScrimsCDN
from ._formatter import show_slotlist_formatter
from ._pages import *


class MsgType(Enum):
    open = "1"
    close = "2"
    countdown = "3"


class ScrimDesign(ScrimsView):
    def __init__(self, ctx: Context, scrim: Scrim):
        super().__init__(ctx, timeout=60.0)

        self.record = scrim
        self.ctx = ctx

    @staticmethod
    def default_open_msg():
        return discord.Embed(
            color=config.COLOR,
            title=" <a:se_roles:1567774266793922680> Registration is now open!",
            description=f" <a:announcement:1568605766557106217> **`<<mentions>>`** mentions required.\n"
            f" <a:announcement:1568605766557106217> Total slots: **`<<slots>>`** [`<<reserved>>` slots reserved]",
        )

    @staticmethod
    def default_close_msg():
        return discord.Embed(color=config.COLOR, description="<a:cross:1568286886537990236> **Registration is now Closed!**")
    @staticmethod
    def default_countdown_msg():
        return discord.Embed(color=config.COLOR, description="<a:loading_2_load:1567774262729904129> *Registration is starting in* **`<<t>>` seconds.**")

    @property
    async def initial_embed(self):
        _e = discord.Embed(color=0x00FFB3)
        _e.description = (
            f"<a:se_roles:1567774266793922680> [**Scrims - Design Settings**]({self.ctx.bot.config.SERVER_LINK}) {self.record}\n"
            "<a:arrow_arrow:1567774277644845139> What do you want to design today?\n\n"
            f"{ri('a')} - <a:xt_arrow:1569527735221755934> Registration Open Message\n"
            f"{ri('b')} - <a:xt_arrow:1569527735221755934> Registration Close Message\n"
            f"{ri('c')} - <a:xt_arrow:1569527735221755934> Registration Open Countdown\n"
            f"{ri('d')} - <a:xt_arrow:1569527735221755934> Slotlist Design\n"
        )
        _e.set_footer(text=f"Page - {' / '.join(await self.record.scrim_posi())}")
        return _e

    async def _add_buttons(self):
        self.clear_items()

        self.add_item(OpenMessage())
        self.add_item(CloseMessage())
        self.add_item(CDNmsg())
        self.add_item(SlotlistFormat())

        if await Scrim.filter(guild_id=self.ctx.guild.id).count() >= 2:
            self.add_item(Prev(self.ctx, 2))
            self.add_item(SkipTo(self.ctx, 2))
            self.add_item(Next(self.ctx, 2))

        self.add_item(Discard(self.ctx, "Main Menu", 2))

    async def refresh_view(self):
        await self._add_buttons()
        try:
            self.message = await self.message.edit(embed=await self.initial_embed, view=self)
        except discord.HTTPException:
            await self.on_timeout()


class OpenMessage(ScrimsButton):
    def __init__(self):
        super().__init__(emoji=ri("a"))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()

        await self.view.record.refresh_from_db()

        if len(self.view.record.open_message) <= 1:
            _e = ScrimDesign.default_open_msg()

        else:
            _e = discord.Embed.from_dict(self.view.record.open_message)

        self.view.stop()

        embed = discord.Embed(color=self.view.bot.color, title="Click me to Get Help", url=config.SERVER_LINK)
        embed.description = (
            f"\n <a:xt_arrow:1569527735221755934> *You are editing registration open message for {self.view.record}*\n\n"
            "<a:xt_arrow:1569527735221755934> **__Keywords you can use in design:__**\n"
            "`<<mentions>>` - <a:xt_arrow:1569527735221755934> Number of mentions required\n"
            "`<<slots>>` - <a:xt_arrow:1569527735221755934> Total slots in this scrim\n"
            "`<<reserved>>` - <a:xt_arrow:1569527735221755934> Number of Reserved slots\n"
            "`<<slotlist>>` - <a:xt_arrow:1569527735221755934> Slotlist Channel mention.\n"
            "`<<mention_banned>>` - <a:xt_arrow:1569527735221755934> Mention banned users.\n"
            "`<<mention_reserved>>` - <a:xt_arrow:1569527735221755934> Mention reserved slot owners.\n"
        )
        await self.view.message.edit(embed=embed, content="", view=None)

        _v = EmbedBuilder(
            self.view.ctx,
            items=[
                SaveMessageBtn(self.view.ctx, self.view.record, MsgType.open, self.view.message),
                BackBtn(self.view.ctx, self.view.record, self.view.message),
                SetDefault(self.view.ctx, self.view.record, MsgType.open),
            ],
        )

        await _v.rendor(embed=_e)


class CloseMessage(ScrimsButton):
    def __init__(self):
        super().__init__(emoji=ri("b"))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()

        await self.view.record.refresh_from_db()

        if len(self.view.record.close_message) <= 1:
            _e = ScrimDesign.default_close_msg()

        else:
            _e = discord.Embed.from_dict(self.view.record.close_message)

        self.view.stop()
        embed = discord.Embed(
            color=self.view.bot.color, title="Click Me if you need Help", url=self.view.bot.config.SERVER_LINK
        )
        embed.description = (
            f"\n <a:xt_arrow:1569527735221755934> *You are editing registration close message for {self.view.record}*\n\n"
            "<a:xt_arrow:1569527735221755934> **__Keywords you can use in design:__**\n"
            "`<<slots>>` - <a:xt_arrow:1569527735221755934> Total slots in this scrim.\n"
            "`<<filled>>` - <a:xt_arrow:1569527735221755934> Number of slots filled during registration.\n"
            "`<<time_taken>>` - <a:xt_arrow:1569527735221755934> Time taken in registration.\n"
            "`<<open_time>>` - <a:xt_arrow:1569527735221755934> Next day's registration time."
        )
        await self.view.message.edit(embed=embed, content="", view=None)

        _v = EmbedBuilder(
            self.view.ctx,
            items=[
                SaveMessageBtn(self.view.ctx, self.view.record, MsgType.close, self.view.message),
                BackBtn(self.view.ctx, self.view.record, self.view.message),
                SetDefault(self.view.ctx, self.view.record, MsgType.close),
            ],
        )

        await _v.rendor(embed=_e)


class CDNmsg(ScrimsButton):
    def __init__(self):
        super().__init__(emoji=ri("c"))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()

        self.view.stop()
        v = ScrimsCDN(self.view.ctx, self.view.record)
        v.message = await self.view.message.edit(embed=v.initial_embed, view=v)


class SlotlistFormat(ScrimsButton):
    def __init__(self):
        super().__init__(emoji=ri("d"))

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        self.view.stop()
        await show_slotlist_formatter(self.view.ctx, self.view.record, self.view.message)


class SaveMessageBtn(discord.ui.Button):
    view: EmbedBuilder

    def __init__(self, ctx: Context, scrim: Scrim, _type: MsgType, msg: discord.Message = None):
        super().__init__(style=discord.ButtonStyle.green, emoji="<a:tick:1568604801539768484>")
        self.scrim = scrim

        self.ctx = ctx
        self.msg = msg
        self._type = _type

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()

        await self.ctx.simple(f"<a:loading_2_load:1567774262729904129> Saving Changes...", 2)

        if self._type == MsgType.open:
            await self.scrim.make_changes(open_message=self.view.formatted)
            await self.scrim.confirm_all_scrims(self.ctx, open_message=self.view.formatted)

        elif self._type == MsgType.close:
            await self.scrim.make_changes(close_message=self.view.formatted)
            await self.scrim.confirm_all_scrims(self.ctx, close_message=self.view.formatted)

        elif self._type == MsgType.countdown:
            self.scrim.cdn["msg"] = self.view.formatted
            await self.scrim.make_changes(cdn=self.scrim.cdn)
            await self.scrim.confirm_all_scrims(self.ctx, cdn=self.scrim.cdn)

        await self.ctx.success(f"<a:tick:1568604801539768484> Saved!", 2)

        self.view.stop()

        if self.msg:
            await self.ctx.safe_delete(self.msg)

        v = ScrimDesign(self.ctx, self.scrim)
        await v._add_buttons()
        v.message = await self.view.message.edit(embed=await v.initial_embed, view=v)


class BackBtn(discord.ui.Button):
    view: EmbedBuilder

    def __init__(self, ctx: Context, scrim: Scrim, msg: discord.Message = None):
        super().__init__(style=discord.ButtonStyle.red, emoji="<a:exit:1569004115168591953>")
        self.ctx = ctx
        self.scrim = scrim

        self.msg = msg

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        prompt = await self.ctx.prompt("<a:verifiedorange:1574073171647402104> All unsaved changes will be lost forever. Do you still want to continue?")
        if not prompt:
            return await self.ctx.simple("<a:wrong:1574073173522255872> OK. Not Exiting.", 4)

        self.view.stop()

        if self.msg:
            await self.ctx.safe_delete(self.msg)
        v = ScrimDesign(self.ctx, self.scrim)
        await v._add_buttons()
        v.message = await self.view.message.edit(embed=await v.initial_embed, view=v)


class SetDefault(discord.ui.Button):
    view: EmbedBuilder

    def __init__(self, ctx: Context, scrim: Scrim, _type: MsgType):
        super().__init__(style=discord.ButtonStyle.blurple, emoji="<a:cross:1568286886537990236>")
        self._type = _type
        self.scrim = scrim
        self.ctx = ctx

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()
        prompt = await self.ctx.prompt("<a:verifiedorange:1574073171647402104> All changes will be lost. Do you still want to continue?")
        if not prompt:
            return await self.ctx.simple("<a:wrong:1574073173522255872> OK, not reseting.", 3)

        if self._type == MsgType.open:
            self.view.embed = ScrimDesign.default_open_msg()

        elif self._type == MsgType.close:
            self.view.embed = ScrimDesign.default_close_msg()

        else:
            self.view.embed = ScrimDesign.default_countdown_msg()

        self.view.content = ""
        await self.view.refresh_view()
        await self.ctx.success("<a:arrow_arrow:1567774277644845139> Message set to default. Click `Save` to save this design.", 4)
