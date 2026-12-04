from __future__ import annotations

from string import ascii_uppercase

from core import Context
from models import Tourney

from ._base import TourneyView
from ._buttons import *


class TourneySetupWizard(TourneyView):
    record: Tourney

    def __init__(self, ctx: Context):
        super().__init__(ctx)

        self.ctx = ctx
        self.record = None

        self.add_item(AutoCreateTourneyChannels(ctx))
        self.add_item(SetTourneyname(ctx, "a"))
        self.add_item(RegChannel(ctx, "b"))
        self.add_item(ConfirmChannel(ctx, "c"))
        self.add_item(SetRole(ctx, "d"))
        self.add_item(SetMentions(ctx, "e"))
        self.add_item(SetGroupSize(ctx, "f"))
        self.add_item(SetSlots(ctx, "g"))
        self.add_item(SetEmojis(ctx, "h"))
        self.add_item(DiscardButton(ctx))
        self.add_item(SaveTourney(ctx))

    def initial_message(self):
        if not self.record:
            self.record = Tourney(guild_id=self.ctx.guild.id, host_id=self.ctx.author.id)

        fields = {
            "<a:arrow_arrow_1:1567774269461762158> Tournament Name": f"`{self.record.name}`",
            "<a:arrow_arrow_1:1567774269461762158> Registration Channel": getattr(self.record.registration_channel, "mention", "`Not-Set`"),
            "<a:arrow_arrow_1:1567774269461762158> Confirm Channel": getattr(self.record.confirm_channel, "mention", "`Not-Set`"),
            "<a:arrow_arrow_1:1567774269461762158> Success Role": getattr(self.record.role, "mention", "`Not-Set`"),
            "<a:arrow_arrow_1:1567774269461762158> Required Mentions": f"`{self.record.required_mentions}`",
            "<a:arrow_arrow_1:1567774269461762158> Teams per Group": f"`{self.record.group_size or 'Not-Set'}`",
            "<a:arrow_arrow_1:1567774269461762158> Total Slots": f"`{self.record.total_slots or 'Not-Set'}`",
            f"<a:arrow_arrow_1:1567774269461762158> Reactions {self.bot.config.PRIME_EMOJI}": f"{self.record.check_emoji},{self.record.cross_emoji}",
        }

        _e = discord.Embed(color=0x00FFB3, title="Enter details & Press Save", url=self.bot.config.SERVER_LINK)

        for idx, (name, value) in enumerate(fields.items()):
            _e.add_field(
                name=f"{ri(ascii_uppercase[idx])} {name}:",
                value=value,
            )

        return _e

    async def refresh_view(self):
        _e = self.initial_message()

        if all(
            (
                self.record.registration_channel_id,
                self.record.role_id,
                self.record.confirm_channel_id,
                self.record.total_slots,
                self.record.group_size,
            )
        ):
            self.children[-1].disabled = False

        try:
            self.message = await self.message.edit(embed=_e, view=self)
        except discord.HTTPException:
            await self.on_timeout()
