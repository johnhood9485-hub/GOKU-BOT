from typing import List

import discord

import config
from models import PremiumPlan, PremiumTxn
from utils import emote


class DonateBtn(discord.ui.Button):
    def __init__(self, label="❤️ Support Us", url="https://test.com", style=discord.ButtonStyle.url):
        super().__init__(label=label, style=style, url=url)


class LegacyView(discord.ui.View):
    def __init__(self, text="This feature is available in DORAEMON for free!"):
        super().__init__(timeout=None)
        self.text = text
        # Add the donate button
        self.add_item(DonateBtn())

    @property
    def legacy_embed(self) -> discord.Embed:
        _e = discord.Embed(color=0x00FFB3)
        _e.title = "<a:emoji_72:1567962754344558724> Welcome to DORAEMON!"
        _e.description = (
            "__**Perks you get with DORAEMON (completely FREE!)**__\n\n"
            f"<a:xt_arrow:1569527735221755934> Access to `DORAEMON` bot.\n"
            f"<a:xt_arrow:1569527735221755934> Unlimited Scrims.\n"
            f"<a:xt_arrow:1569527735221755934> Unlimited Tournaments.\n"
            f"<a:xt_arrow:1569527735221755934> Custom Reactions for Regs.\n"
            f"<a:xt_arrow:1569527735221755934> Smart SSverification.\n"
            f"<a:xt_arrow:1569527735221755934> Cancel-Claim Panel.\n"
            f"<a:xt_arrow:1569527735221755934> Premium Role + more...\n\n"
            "_We provide this for free to honor the memory of John Hood, the original creator of DORAEMON. "
            "If you love what we do and want to support us to keep this alive, you can donate using the button below._"
        )
        _e.set_footer(text="Thank you for being part of the DORAEMON community ❤️")
        return _e
