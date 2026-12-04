from __future__ import annotations

import discord

__all__ = ("IdpView",)


class IdpView(discord.ui.View):
    def __init__(
        self,
        server_name: str,
        map_name: str,
        room_id: str,
        password: str,
        last_kick: str,
        match_start: str,
        id_role: str,
        help_vc: str = 'Help VC',
    ):
        self.server_name = server_name
        self.map_name = map_name
        self.room_id = room_id
        self.password = password
        self.last_kick = last_kick
        self.match_start = match_start
        self.id_role = id_role
        self.help_vc = help_vc
        super().__init__(timeout=None)

    @discord.ui.button(label="Get in Copy Format", emoji="<a:tick_tick:1567774293117509727>", style=discord.ButtonStyle.green)
    async def copy_format(self, interaction: discord.Interaction, button: discord.Button):
        content = (
            f"<a:se_roles:1567774266793922680> **__{self.server_name}__**\n"
            f"<a:arrow_arrow_1:1567774269461762158> ID: {self.room_id}\n"
            f"<a:arrow_arrow_1:1567774269461762158> PASS: {self.password}\n"
            f"<a:arrow_arrow_1:1567774269461762158> MAP: {self.map_name}\n"
            f"<a:arrow_arrow_1:1567774269461762158> LAST KICK: {self.last_kick}\n"
            f"<a:arrow_arrow_1:1567774269461762158> Match START: {self.match_start}\n\n"
            "<a:arrow_arrow_1:1567774269461762158> TEAMS ARE REQUESTED TO JOIN 2 MINUTES BEFORE THE START TIME\n"
            f"<a:arrow_arrow_1:1567774269461762158> JOIN {self.help_vc}, FOR KICK REQUEST\n\n"
            "<a:arrow_arrow_1:1567774269461762158> Rules Strictly To Be Followed:\n"
            "<a:arrow_arrow_1:1567774269461762158>  Sit according to the allotted slots !!\n"
            "<a:arrow_arrow_1:1567774269461762158> POV recording is a must for all players of every team! We may ask for 'Raw Pov' with the IMEI number anytime.\n"
            "<a:arrow_arrow_1:1567774269461762158> NO SS = NO POINTS\n"
            "<a:arrow_arrow_1:1567774269461762158> Use of Mortar / Self-Aid is strictly prohibited, if found using it Strict actions will be taken.\n\n"
            f"<a:arrow_arrow_1:1567774269461762158> {self.id_role}"
        )
        await interaction.response.send_message(content, ephemeral=False)
