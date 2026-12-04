from __future__ import annotations

import json
from pathlib import Path
import discord

from models import Scrim


class TeamDropModal(discord.ui.Modal, title="Mark Your Team Drop"):
    scrim_id = discord.ui.TextInput(label="Scrim ID", placeholder="Enter the Scrim ID", max_length=20)
    map_name = discord.ui.TextInput(label="Map", placeholder="Erangel / Miramar / Rondo / Bermuda / ...", max_length=30)
    location = discord.ui.TextInput(label="Drop location / map grid", placeholder="Example: Pochinki or D4", max_length=80)

    def __init__(self, record):
        super().__init__(timeout=180)
        self.record = record

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            sid = int(str(self.scrim_id.value).strip())
        except ValueError:
            return await interaction.followup.send("Scrim ID must be a number.", ephemeral=True)
        if sid not in self.record.scrim_ids:
            return await interaction.followup.send("That Scrim ID is not part of this Scrims Manager.", ephemeral=True)
        scrim = await Scrim.get_or_none(pk=sid, guild_id=interaction.guild_id)
        if not scrim:
            return await interaction.followup.send("Scrim not found.", ephemeral=True)
        slots = await scrim.assigned_slots.all()
        team = next((slot for slot in slots if slot.user_id == interaction.user.id or interaction.user.id in (slot.members or [])), None)
        if not team:
            return await interaction.followup.send("Only a member of a registered team in this Scrim ID can mark its drop.", ephemeral=True)
        map_name = str(self.map_name.value).strip()
        allowed_maps = {
            "erangel", "miramar", "rondo",
            "bermuda", "purgatory", "kalahari", "alpine", "nexterra",
        }
        if map_name.casefold() not in allowed_maps:
            return await interaction.followup.send(
                "Unsupported map. PUBG Mobile: Erangel, Miramar, Rondo. Free Fire: Bermuda, Purgatory, Kalahari, Alpine, NeXTerra.",
                ephemeral=True,
            )
        location = str(self.location.value).strip()
        if not map_name or not location:
            return await interaction.followup.send("Map and drop location are required.", ephemeral=True)
        path = Path(__file__).resolve().parents[5] / "data" / "team_drop_locations.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except (OSError, json.JSONDecodeError):
            data = {}
        key = f"{interaction.guild_id}:{sid}:{team.num}"
        data[key] = {
            "guild_id": interaction.guild_id, "scrim_id": sid, "slot": team.num,
            "team_name": team.team_name or f"Team {team.num}", "map": map_name,
            "location": location, "marked_by": interaction.user.id,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        visible = [v for v in data.values() if v.get("guild_id") == interaction.guild_id and v.get("scrim_id") == sid]
        visible.sort(key=lambda v: int(v.get("slot", 0)))
        lines = [f"**Slot {v.get('slot')} — {v.get('team_name') or 'Team'}:** {v.get('map')} · {v.get('location')}" for v in visible]
        await interaction.followup.send(
            f"📍 Drop saved for **{team.team_name or f'Team {team.num}'}** (Slot {team.num})\n"
            f"**Scrim:** `{sid}`\n\n**Registered teams' drop locations**\n" + "\n".join(lines) +
            "\n\nAny registered teammate can update their own team's marker.", ephemeral=True
        )


class TeamDropLocationButton(discord.ui.Button):
    def __init__(self, record):
        super().__init__(label="Mark / View Drop", emoji="📍", style=discord.ButtonStyle.primary,
                         custom_id="scrims_team_mark_drop")
        self.record = record

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TeamDropModal(self.record))
