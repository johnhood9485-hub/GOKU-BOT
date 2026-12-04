from __future__ import annotations

import json
import re
import sqlite3
import uuid
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import discord
from discord import app_commands
from discord.ext import commands

from core import Cog, Context
from utils.contact_delivery import send_email

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_FILE = BASE_DIR / "data" / "team_verifications.json"
DB_FILE = BASE_DIR / "data" / "uscrims.db"

# ---------------------------------------------------------------------------
# Team verification: modal -> searchable member selector -> player details
# -> pending admin review -> approve / reject.
# ---------------------------------------------------------------------------
def read_records() -> list[dict[str, Any]]:
    try:
        value = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def write_records(records: list[dict[str, Any]]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = DATA_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(DATA_FILE)


def save_record(record: dict[str, Any]) -> None:
    records = read_records()
    records.append(record)
    write_records(records)


def update_record(record_id: str, **changes: Any) -> dict[str, Any] | None:
    records = read_records()
    for record in records:
        if record.get("record_id") == record_id:
            record.update(changes)
            write_records(records)
            return record
    return None


def get_record(record_id: str) -> dict[str, Any] | None:
    return next((r for r in read_records() if r.get("record_id") == record_id), None)


def _valid_email(value: str) -> bool:
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))


def _valid_phone(value: str) -> bool:
    digits = re.sub(r"[\s().-]", "", value)
    if digits.startswith("+"):
        digits = digits[1:]
    return digits.isdigit() and 7 <= len(digits) <= 15


def _valid_uid(value: str) -> bool:
    return value.isdigit() and 8 <= len(value) <= 15


class TeamDetailsModal(discord.ui.Modal, title="Team Verification Details"):
    def __init__(self, setup_id: int | None = None, settings: dict[str, Any] | None = None):
        super().__init__(timeout=300)
        self.setup_id = setup_id
        self.settings = settings or {}
        self.full_name = discord.ui.TextInput(label="Full Name", placeholder="Enter captain's full name", max_length=100)
        self.email = discord.ui.TextInput(label="Email", placeholder="Enter email address", max_length=120)
        self.phone = discord.ui.TextInput(label="Phone Number", placeholder="With country code (e.g. +91...)", max_length=20)
        self.team_name = discord.ui.TextInput(label="Team Name", placeholder="Enter team name", max_length=80)
        for item in (self.full_name, self.email, self.phone, self.team_name):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        full_name, email = str(self.full_name).strip(), str(self.email).strip()
        phone, team_name = str(self.phone).strip(), str(self.team_name).strip()
        if not _valid_email(email):
            return await interaction.response.send_message("Please enter a valid email address.", ephemeral=True)
        if not _valid_phone(phone):
            return await interaction.response.send_message("Enter a valid phone number with country code (7–15 digits).", ephemeral=True)
        if not all((full_name, team_name)):
            return await interaction.response.send_message("Full Name and Team Name are required.", ephemeral=True)
        draft = {
            "guild_id": interaction.guild_id,
            "setup_id": self.setup_id,
            "submitted_by": interaction.user.id,
            "captain_name": full_name,
            "owner_email": email,
            "phone": phone,
            "team_name": team_name,
            "players": [],
        }
        # Email is the only supported verification channel. WhatsApp is disabled.
        code = f"{secrets.randbelow(1_000_000):06d}"
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await send_email(
                email,
                "DORAEMON Team Verification Code",
                f"Your DORAEMON team verification code is: {code}\nThis code expires in 10 minutes. Do not share it with anyone.",
            )
        except RuntimeError as exc:
            return await interaction.followup.send(
                f"Email verification could not be started: {exc}", ephemeral=True
            )
        otp_view = EmailOTPView(draft, self.settings, code)
        await interaction.followup.send(
            "A 6-digit verification code was sent to your email. Select **Enter Code** to continue. The code expires in 10 minutes.",
            view=otp_view, ephemeral=True
        )


class EmailOTPView(discord.ui.View):
    def __init__(self, draft: dict[str, Any], settings: dict[str, Any], code: str):
        super().__init__(timeout=600)
        self.draft, self.settings = draft, settings
        self.code, self.expires_at, self.attempts = code, time.monotonic() + 600, 0

    @discord.ui.button(label="Enter Code", style=discord.ButtonStyle.primary)
    async def enter_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(EmailOTPModal(self))


class EmailOTPModal(discord.ui.Modal, title="Verify Email Address"):
    def __init__(self, parent: EmailOTPView):
        super().__init__(timeout=300)
        self.parent_view = parent
        self.entered_code = discord.ui.TextInput(
            label="Email verification code", placeholder="Enter the 6-digit code sent to your email",
            min_length=6, max_length=6, required=True
        )
        self.add_item(self.entered_code)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.parent_view.attempts += 1
        if time.monotonic() > self.parent_view.expires_at:
            return await interaction.response.send_message("<a:rejected:1569900581362073620> That code has expired. Start team verification again to receive a new code.", ephemeral=True)
        if self.parent_view.attempts > 5:
            return await interaction.response.send_message("<a:rejected:1569900581362073620> Too many incorrect attempts. Start team verification again.", ephemeral=True)
        if not re.fullmatch(r"\d{6}", str(self.entered_code).strip()) or str(self.entered_code).strip() != self.parent_view.code:
            return await interaction.response.send_message("<a:rejected:1569900581362073620> Incorrect email verification code. Please try again.", ephemeral=True)
        self.parent_view.stop()
        selector = TeamPlayerSelectorView(interaction.user.id, self.parent_view.draft, self.parent_view.settings)
        await interaction.response.send_message(
            "<a:tick:1568604801539768484> Email verified. Continue with your team roster.",
            embed=selector.embed(), view=selector, ephemeral=True
        )


class TeamPlayerUserSelect(discord.ui.UserSelect):
    def __init__(self, parent: "TeamPlayerSelectorView"):
        self.parent_view = parent
        minimum = max(4, min(6, int(parent.settings.get("min_players", 4))))
        maximum = max(minimum, min(6, int(parent.settings.get("max_players", 6))))
        super().__init__(placeholder=f"Search and select {minimum}–{maximum} team players...", min_values=minimum, max_values=maximum, row=0)

    async def callback(self, interaction: discord.Interaction) -> None:
        previous = {int(p["user_id"]): p for p in self.parent_view.draft.get("players", [])}
        players = []
        for user in self.values:
            if user.bot:
                continue
            old = previous.get(user.id, {})
            players.append({"user_id": user.id, "display_name": user.display_name,
                            "ign": old.get("ign", ""), "uid": old.get("uid", "")})
        minimum = max(4, min(6, int(self.parent_view.settings.get("min_players", 4))))
        maximum = max(minimum, min(6, int(self.parent_view.settings.get("max_players", 6))))
        if not minimum <= len(players) <= maximum:
            return await interaction.response.send_message(f"Select **{minimum} to {maximum} real server members**. Bots cannot be registered as players.", ephemeral=True)
        self.parent_view.draft["players"] = players
        details = PlayerDetailsView(self.parent_view.owner_id, self.parent_view.draft, self.parent_view.settings)
        details.message = interaction.message
        await interaction.response.edit_message(embed=details.embed(), view=details)


class TeamPlayerSelectorView(discord.ui.View):
    def __init__(self, owner_id: int, draft: dict[str, Any], settings: dict[str, Any] | None = None):
        super().__init__(timeout=900)
        self.owner_id, self.draft, self.settings = owner_id, draft, settings or {}
        self.add_item(TeamPlayerUserSelect(self))

    def embed(self) -> discord.Embed:
        embed = discord.Embed(title="Select Team Players", description="Search your server members and select **at least 4 and at most 6 players**.", color=discord.Color.blurple())
        embed.add_field(name="Team", value=discord.utils.escape_markdown(self.draft["team_name"]), inline=False)
        embed.set_footer(text="Bots cannot be selected • You can change the roster before submitting")
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This team registration belongs to another user.", ephemeral=True)
            return False
        return True


class PlayerDetailsBatchModal(discord.ui.Modal):
    def __init__(self, parent: "PlayerDetailsView", start: int):
        super().__init__(title="Set Player Details", timeout=300)
        self.parent_view, self.start = parent, start
        self.fields: list[tuple[int, discord.ui.TextInput, discord.ui.TextInput]] = []
        players = parent.draft["players"][start:start + 2]
        mandatory = parent.settings.get("require_ign_uid") == "mandatory"
        for offset, player in enumerate(players):
            index = start + offset
            label_name = str(player.get("display_name") or f"Player {index + 1}")
            ign = discord.ui.TextInput(
                label=f"IGN • {label_name}"[:45], placeholder="In-game name", default=player.get("ign", ""),
                required=mandatory, max_length=32, row=offset * 2
            )
            uid = discord.ui.TextInput(
                label=f"UID • {label_name}"[:45], placeholder="8–15 digit player UID", default=player.get("uid", ""),
                required=mandatory, max_length=15, row=offset * 2 + 1
            )
            self.add_item(ign); self.add_item(uid)
            self.fields.append((index, ign, uid))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        for index, ign_field, uid_field in self.fields:
            ign, uid = str(ign_field).strip(), str(uid_field).strip()
            if uid and not _valid_uid(uid):
                return await interaction.response.send_message(f"UID for player {index + 1} must contain 8–15 digits.", ephemeral=True)
            self.parent_view.draft["players"][index]["ign"] = ign
            self.parent_view.draft["players"][index]["uid"] = uid
        self.parent_view.details_cursor = self.start + len(self.fields)
        await interaction.response.defer(ephemeral=True)
        if self.parent_view.message:
            await self.parent_view.message.edit(embed=self.parent_view.embed(), view=self.parent_view)
        await interaction.followup.send("Player details updated.", ephemeral=True)


class PlayerDetailsView(discord.ui.View):
    def __init__(self, owner_id: int, draft: dict[str, Any], settings: dict[str, Any] | None = None):
        super().__init__(timeout=900)
        self.owner_id, self.draft, self.settings = owner_id, draft, settings or {}
        self.message: discord.Message | None = None
        self.details_cursor = 0

    def embed(self) -> discord.Embed:
        embed = discord.Embed(title="DORAEMON Team Verify • Player Details", description=f"**Team:** {discord.utils.escape_markdown(self.draft['team_name'])}\n**Captain:** <@{self.owner_id}>\n\nReview your roster and add each player's IGN and UID.", color=discord.Color.blurple())
        for index, player in enumerate(self.draft["players"], 1):
            ign = discord.utils.escape_markdown(player.get("ign") or "Optional / Not entered")
            uid = player.get("uid") or "Optional / Not entered"
            embed.add_field(name=f"<a:offline:1572623500160794705> {index}. {discord.utils.escape_markdown(player['display_name'])} (<@{player['user_id']}>)", value=f"➤ **UID:** `{uid}`\n➤ **IGN:** `{ign}`", inline=False)
        embed.set_footer(text=f"{len(self.draft['players'])}/6 players • UID and IGN: {self.settings.get('require_ign_uid', 'optional').title()}")
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This registration belongs to another user.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Set Player Details", style=discord.ButtonStyle.primary, row=0, emoji="📝")
    async def set_details(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.details_cursor >= len(self.draft["players"]):
            self.details_cursor = 0
        await interaction.response.send_modal(PlayerDetailsBatchModal(self, self.details_cursor))

    @discord.ui.button(label="Add/Remove Player", style=discord.ButtonStyle.secondary, row=0, emoji="<a:edit:1569527775176695838>")
    async def edit_players(self, interaction: discord.Interaction, button: discord.ui.Button):
        selector = TeamPlayerSelectorView(self.owner_id, self.draft, self.settings)
        await interaction.response.edit_message(content="Search and select the updated roster (4–6 players).", embed=selector.embed(), view=selector)

    @discord.ui.button(label="Submit", style=discord.ButtonStyle.success, row=1, emoji="<a:tick:1568604801539768484>")
    async def submit(self, interaction: discord.Interaction, button: discord.ui.Button):
        players = self.draft["players"]
        minimum = max(4, min(6, int(self.settings.get("min_players", 4))))
        maximum = max(minimum, min(6, int(self.settings.get("max_players", 6))))
        if not minimum <= len(players) <= maximum:
            return await interaction.response.send_message(f"Your roster must contain {minimum}–{maximum} players.", ephemeral=True)
        if self.settings.get("require_ign_uid") == "mandatory":
            missing = [p["display_name"] for p in players if not p.get("ign") or not p.get("uid")]
            if missing:
                return await interaction.response.send_message("Add both IGN and UID for every player before submitting. Missing: " + ", ".join(missing[:6]), ephemeral=True)
        if not interaction.guild or not interaction.guild_id:
            return await interaction.response.send_message("This registration must be submitted inside a server.", ephemeral=True)
        existing = [r for r in read_records() if r.get("guild_id") == interaction.guild_id]
        if self.settings and not self.settings.get("multiple_teams", 0) and any(r.get("submitted_by") == self.owner_id and r.get("status") in ("pending", "verified") for r in existing):
            return await interaction.response.send_message("You already have a pending or verified team. Multiple Teams is disabled.", ephemeral=True)
        if self.settings and not self.settings.get("fake_users", 0):
            used_ids = {int(p.get("user_id")) for r in existing if r.get("status") in ("pending", "verified") for p in r.get("players", []) if p.get("user_id")}
            duplicate = next((p for p in players if int(p["user_id"]) in used_ids), None)
            if duplicate:
                return await interaction.response.send_message(f"{duplicate['display_name']} is already registered in another pending/verified team. Fake Users is disabled.", ephemeral=True)
        record_id = uuid.uuid4().hex[:12]
        record = {
            **self.draft,
            "record_id": record_id,
            "players": [{**p, "user_id": int(p["user_id"])} for p in players],
            "status": "pending",
            "created_at": discord.utils.utcnow().isoformat(),
            "reviewed_by": None,
            "review_reason": None,
        }
        target = interaction.guild.get_channel(self.settings.get("confirmation_channel_id")) if self.settings.get("confirmation_channel_id") else interaction.channel
        if not isinstance(target, discord.TextChannel):
            return await interaction.response.send_message("The configured confirmation channel is unavailable. Please contact an administrator.", ephemeral=True)
        review_embed = build_review_embed(record)
        review_view = TeamReviewView(record_id)
        try:
            review_message = await target.send(embed=review_embed, view=review_view)
            record["review_channel_id"] = target.id
            record["review_message_id"] = review_message.id
            save_record(record)
        except (discord.Forbidden, discord.HTTPException, OSError):
            return await interaction.response.send_message("I could not submit this team for review. Check the confirmation-channel permissions and try again.", ephemeral=True)
        await interaction.response.edit_message(content="Your team has been submitted and is **PENDING ADMIN REVIEW**.", embed=None, view=None)

    @discord.ui.button(label="Discard", style=discord.ButtonStyle.danger, row=1, emoji="🗑️")
    async def discard(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Team registration discarded.", embed=None, view=None)
        self.stop()


# ---------------------------------------------------------------------------
# Admin review controls
# ---------------------------------------------------------------------------
def build_review_embed(record: dict[str, Any]) -> discord.Embed:
    status = str(record.get("status", "pending")).upper()
    color = discord.Color.orange() if status == "PENDING" else (discord.Color.green() if status == "VERIFIED" else discord.Color.red())
    embed = discord.Embed(title="XT ESPORTS • TEAM VERIFICATION REVIEW", description=f"**Team:** {discord.utils.escape_markdown(record.get('team_name', 'Unknown'))}\n**Captain:** <@{record.get('submitted_by')}>\n**Captain Name:** {discord.utils.escape_markdown(record.get('captain_name', 'Not supplied'))}", color=color)
    lines = []
    for i, player in enumerate(record.get("players", []), 1):
        lines.append(f"**{i}.** <@{player['user_id']}> • **IGN:** `{player.get('ign') or 'Not entered'}` • **UID:** `{player.get('uid') or 'Not entered'}`")
    embed.add_field(name=f"Roster ({len(lines)}/6)", value="\n".join(lines)[:1024] or "No players", inline=False)
    embed.add_field(name="Verification Status", value=f"**{status}**", inline=False)
    if record.get("reviewed_by"):
        embed.add_field(name="Reviewed By", value=f"<@{record['reviewed_by']}>", inline=True)
    if record.get("review_reason"):
        embed.add_field(name="Reason", value=record["review_reason"][:1024], inline=False)
    embed.set_footer(text=f"Registration ID: {record.get('record_id', 'unknown')} • XT ESPORTS")
    return embed


class TeamReviewButton(discord.ui.Button):
    def __init__(self, record_id: str, approve: bool):
        self.record_id, self.approve = record_id, approve
        label = "Approve" if approve else "Reject"
        super().__init__(label=label, style=discord.ButtonStyle.success if approve else discord.ButtonStyle.danger,
                         emoji="✅" if approve else "❌", custom_id=f"xt_team_review:{record_id}:{'approve' if approve else 'reject'}")

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild or not (interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator):
            return await interaction.response.send_message("Only server administrators or members with Manage Server can review teams.", ephemeral=True)
        record = get_record(self.record_id)
        if not record:
            return await interaction.response.send_message("This verification record could not be found.", ephemeral=True)
        if record.get("status") != "pending":
            return await interaction.response.send_message(f"This team has already been {record.get('status', 'processed')}.", ephemeral=True)
        if self.approve:
            settings = get_setup(record.get("setup_id"), interaction.guild_id) if record.get("setup_id") else None
            role_id = settings.get("verified_role_id") if settings else None
            role = interaction.guild.get_role(role_id) if role_id else None
            if not role:
                return await interaction.response.send_message("The Verified Role is not configured or no longer exists. Update the /uscrims setup first.", ephemeral=True)
            if role >= interaction.guild.me.top_role:
                return await interaction.response.send_message("I cannot assign this role because it is equal to or higher than my highest role. Move my role above the Verified Role.", ephemeral=True)
            failed = []
            for player in record.get("players", []):
                member = interaction.guild.get_member(int(player["user_id"]))
                if member is None:
                    try:
                        member = await interaction.guild.fetch_member(int(player["user_id"]))
                    except (discord.NotFound, discord.HTTPException):
                        failed.append(str(player.get("display_name", player["user_id"])))
                        continue
                try:
                    await member.add_roles(role, reason=f"Team verification {self.record_id} approved by {interaction.user}")
                except (discord.Forbidden, discord.HTTPException):
                    failed.append(member.display_name)
            if failed:
                return await interaction.response.send_message("Could not assign the Verified Role to: " + ", ".join(failed) + ". No approval was recorded; fix permissions/roles and retry.", ephemeral=True)
            record = update_record(self.record_id, status="verified", reviewed_by=interaction.user.id, reviewed_at=discord.utils.utcnow().isoformat(), review_reason=None) or record
            await interaction.response.edit_message(embed=build_review_embed(record), view=TeamReviewView(self.record_id, disabled=True))
            await notify_captain(interaction.guild, record, "approved", None)
            return
        await interaction.response.send_modal(RejectTeamModal(self.record_id, interaction.message))


class TeamReviewView(discord.ui.View):
    def __init__(self, record_id: str, disabled: bool = False):
        super().__init__(timeout=None)
        self.add_item(TeamReviewButton(record_id, True))
        self.add_item(TeamReviewButton(record_id, False))
        if disabled:
            for child in self.children:
                child.disabled = True


class RejectTeamModal(discord.ui.Modal, title="Reject Team Verification"):
    reason = discord.ui.TextInput(label="Reason for rejection", placeholder="Explain what needs to be corrected", required=False, max_length=500, style=discord.TextStyle.paragraph)
    def __init__(self, record_id: str, review_message: discord.Message | None = None):
        super().__init__(timeout=300)
        self.record_id = record_id
        self.review_message = review_message
    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.guild or not (interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator):
            return await interaction.response.send_message("Only server administrators can reject team registrations.", ephemeral=True)
        record = get_record(self.record_id)
        if not record or record.get("status") != "pending":
            return await interaction.response.send_message("This verification is no longer pending.", ephemeral=True)
        reason = str(self.reason).strip() or "No reason provided."
        record = update_record(self.record_id, status="rejected", reviewed_by=interaction.user.id, reviewed_at=discord.utils.utcnow().isoformat(), review_reason=reason) or record
        if self.review_message:
            try:
                await self.review_message.edit(embed=build_review_embed(record), view=TeamReviewView(self.record_id, disabled=True))
            except discord.HTTPException:
                pass
        await interaction.response.send_message("Team verification rejected and the decision has been recorded.", ephemeral=True)
        await notify_captain(interaction.guild, record, "rejected", reason)


async def notify_captain(guild: discord.Guild, record: dict[str, Any], decision: str, reason: str | None) -> None:
    try:
        member = guild.get_member(int(record["submitted_by"])) or await guild.fetch_member(int(record["submitted_by"]))
        text = f"Your team **{record.get('team_name', 'Unknown')}** verification in **{guild.name}** was **{decision.upper()}**."
        if reason:
            text += f"\nReason: {reason}"
        await member.send(text)
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        pass


class TeamVerifyView(discord.ui.View):
    def __init__(self, setup_id: int | None = None):
        super().__init__(timeout=None)
        self.setup_id = setup_id

    @discord.ui.button(label="Verify Team", style=discord.ButtonStyle.primary, emoji="🛡️", custom_id="doraemon_teamverify:submit")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        settings = get_setup(self.setup_id, interaction.guild_id) if self.setup_id and interaction.guild_id else None
        await interaction.response.send_modal(TeamDetailsModal(self.setup_id, settings))

    @discord.ui.button(label="Manage Team", style=discord.ButtonStyle.secondary, emoji="✏️", custom_id="doraemon_teamverify:manage")
    async def manage(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("To change a pending registration, contact an administrator. You can submit an updated roster after the current registration is rejected.", ephemeral=True)

    @discord.ui.button(label="Manage (Admin Only)", style=discord.ButtonStyle.secondary, emoji="⚙️", custom_id="doraemon_teamverify:admin")
    async def admin(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("This button is for server administrators only.", ephemeral=True)
        records = [r for r in read_records() if r.get("guild_id") == interaction.guild_id and r.get("status") == "pending"]
        await interaction.response.send_message(f"There are **{len(records)}** pending team verification submission(s). Review them in the configured confirmation channel.", ephemeral=True)


# ---------------------------------------------------------------------------
# Ultimate Scrims configuration persistence
# ---------------------------------------------------------------------------
def _connect() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS setups (
        id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL,
        verification_channel_id INTEGER, confirmation_channel_id INTEGER, verified_role_id INTEGER,
        multiple_teams INTEGER NOT NULL DEFAULT 0, fake_users INTEGER NOT NULL DEFAULT 0,
        min_players INTEGER NOT NULL DEFAULT 4, max_players INTEGER NOT NULL DEFAULT 6,
        require_ign_uid TEXT NOT NULL DEFAULT 'optional', owner_details INTEGER NOT NULL DEFAULT 1,
        contact_verification TEXT NOT NULL DEFAULT 'off', contact_requirement TEXT NOT NULL DEFAULT 'optional',
        required_scrims TEXT NOT NULL DEFAULT '', required_tourneys TEXT NOT NULL DEFAULT '',
        panel_title TEXT NOT NULL DEFAULT 'XT ESPORTS • TEAM VERIFICATION',
        panel_description TEXT NOT NULL DEFAULT '🛡️ **Verify your team**\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review.',
        enabled INTEGER NOT NULL DEFAULT 1, panel_message_id INTEGER, created_by INTEGER,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    # Migrate databases created by earlier versions of this cog.
    existing_columns = {row[1] for row in con.execute("PRAGMA table_info(setups)").fetchall()}
    if "panel_title" not in existing_columns:
        con.execute("ALTER TABLE setups ADD COLUMN panel_title TEXT NOT NULL DEFAULT 'XT ESPORTS • TEAM VERIFICATION'")
    if "panel_description" not in existing_columns:
        con.execute("ALTER TABLE setups ADD COLUMN panel_description TEXT NOT NULL DEFAULT '🛡️ **Verify your team**\\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review.'")
    if "contact_verification" not in existing_columns:
        con.execute("ALTER TABLE setups ADD COLUMN contact_verification TEXT NOT NULL DEFAULT 'off'")
    if "contact_requirement" not in existing_columns:
        con.execute("ALTER TABLE setups ADD COLUMN contact_requirement TEXT NOT NULL DEFAULT 'optional'")
    # Upgrade older 4–5 player setups to the requested 4–6 roster limit.
    con.execute("UPDATE setups SET max_players=6 WHERE min_players=4 AND max_players=5")
    con.commit()
    return con


@contextmanager
def _db():
    con = _connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def get_setups(guild_id: int) -> list[dict[str, Any]]:
    with _db() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM setups WHERE guild_id=? ORDER BY id", (guild_id,)).fetchall()]
        for row in rows:
            if row.get("contact_verification") in {"whatsapp", "both", "off"}:
                row["contact_verification"] = "email"
                row["contact_requirement"] = "mandatory"
        return rows


def get_setup(setup_id: int, guild_id: int) -> dict[str, Any] | None:
    with _db() as con:
        row = con.execute("SELECT * FROM setups WHERE id=? AND guild_id=?", (setup_id, guild_id)).fetchone()
        if not row:
            return None
        result = dict(row)
        if result.get("contact_verification") in {"whatsapp", "both", "off"}:
            result["contact_verification"] = "email"
            result["contact_requirement"] = "mandatory"
        return result


def save_setup(guild_id: int, user_id: int, data: dict[str, Any], setup_id: int | None = None) -> int:
    fields = ("verification_channel_id", "confirmation_channel_id", "verified_role_id", "multiple_teams",
              "fake_users", "min_players", "max_players", "require_ign_uid", "owner_details",
              "required_scrims", "required_tourneys", "panel_title", "panel_description",
              "contact_verification", "contact_requirement")
    data["contact_verification"] = "email"
    data["contact_requirement"] = "mandatory"
    values = [data.get(k) for k in fields]
    with _db() as con:
        if setup_id:
            con.execute("UPDATE setups SET " + ",".join(f"{k}=?" for k in fields) + ",updated_at=CURRENT_TIMESTAMP WHERE id=? AND guild_id=?",
                        (*values, setup_id, guild_id))
            return setup_id
        cur = con.execute("INSERT INTO setups (guild_id,created_by," + ",".join(fields) + ") VALUES (?,?," + ",".join("?" for _ in fields) + ")",
                          (guild_id, user_id, *values))
        return int(cur.lastrowid)


def update_setup(guild_id: int, setup_id: int, field: str, value: Any) -> None:
    allowed = {"enabled", "panel_message_id"}
    if field not in allowed:
        raise ValueError("Unsupported setup field")
    with _db() as con:
        con.execute(f"UPDATE setups SET {field}=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND guild_id=?", (value, setup_id, guild_id))


def delete_setup(guild_id: int, setup_id: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM setups WHERE id=? AND guild_id=?", (setup_id, guild_id))


def _channel_label(guild: discord.Guild, channel_id: int | None) -> str:
    channel = guild.get_channel(channel_id) if channel_id else None
    return channel.mention if channel else "Not configured"


def dashboard_embed(guild: discord.Guild, requester: discord.abc.User, bot_user: discord.ClientUser | None) -> discord.Embed:
    setups = get_setups(guild.id)
    lines = []
    for index, item in enumerate(setups, 1):
        channel = guild.get_channel(item.get("verification_channel_id")) if item.get("verification_channel_id") else None
        status = "✅" if item["enabled"] else "<a:rejected:1569900581362073620>"
        label = channel.mention if channel else f"`setup-{item['id']}`"
        lines.append(f"{index:02}. {status} : {label} (ID: {item['id']})")
    description = "\n".join(lines) if lines else "No setups configured yet. Select **Create** to add your first verification setup."
    embed = discord.Embed(title="DORAEMON's Ultimate Scrims", description=description, color=discord.Color.blurple())
    if bot_user:
        embed.set_thumbnail(url=bot_user.display_avatar.url)
    embed.set_footer(text=f"Requested by {requester.display_name}")
    return embed


class SetupChoice(discord.ui.Select):
    def __init__(self, parent: "UltimateScrimsView", action: str):
        self.parent_view, self.action = parent, action
        setups = get_setups(parent.guild_id)
        options = []
        for row in setups[:25]:
            guild = parent.guild
            ch = guild.get_channel(row.get("verification_channel_id")) if guild and row.get("verification_channel_id") else None
            name = (ch.name if ch else f"Setup {row['id']}")[:100]
            prefix = "XT ESPORTS "
            detail = f"{prefix}{'Team Verification' if row['id'] else 'Verification'} (ID: {row['id']})"
            options.append(discord.SelectOption(label=name, description=detail[:100], value=str(row["id"])))
        super().__init__(placeholder=f"Select setup to {action}...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        setup_id = int(self.values[0])
        item = get_setup(setup_id, self.parent_view.guild_id)
        if not item:
            return await interaction.response.send_message("That setup no longer exists.", ephemeral=True)
        if self.action == "edit":
            view = SetupEditorView(interaction.guild, interaction.user.id, item)
            await interaction.response.edit_message(content=None, embed=view.embed(), view=view)
        elif self.action == "toggle":
            update_setup(self.parent_view.guild_id, setup_id, "enabled", 0 if item["enabled"] else 1)
            await interaction.response.edit_message(embed=dashboard_embed(interaction.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(interaction.guild))
        elif self.action == "delete":
            delete_setup(self.parent_view.guild_id, setup_id)
            await interaction.response.edit_message(embed=dashboard_embed(interaction.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(interaction.guild))
        elif self.action == "data":
            role = interaction.guild.get_role(item["verified_role_id"]) if item.get("verified_role_id") else None
            embed = discord.Embed(title=f"Setup Data • ID {setup_id}", color=discord.Color.blurple())
            embed.add_field(name="Verification Channel", value=_channel_label(interaction.guild, item.get("verification_channel_id")), inline=False)
            embed.add_field(name="Confirmation Channel", value=_channel_label(interaction.guild, item.get("confirmation_channel_id")), inline=False)
            embed.add_field(name="Verified Role", value=role.mention if role else "Not configured", inline=False)
            embed.add_field(name="Team size", value=f"{item['min_players']} - {item['max_players']}")
            embed.add_field(name="Multiple teams / Fake users", value=f"{'On' if item['multiple_teams'] else 'Off'} / {'On' if item['fake_users'] else 'Off'}")
            embed.add_field(name="IGN/UID", value=item["require_ign_uid"].title())
            embed.add_field(name="Owner details", value="Yes" if item["owner_details"] else "No")
            embed.add_field(name="Contact verification", value="Email OTP only • Mandatory")
            embed.add_field(name="Required for", value=f"Scrim: {item['required_scrims'] or 'None'}\nTourney: {item['required_tourneys'] or 'None'}", inline=False)
            await interaction.response.send_message(embed=embed, ephemeral=True)


class SetupPickerView(discord.ui.View):
    def __init__(self, guild: discord.Guild, action: str):
        super().__init__(timeout=180)
        self.guild_id, self.guild = guild.id, guild
        setups = get_setups(guild.id)
        if setups:
            self.add_item(SetupChoice(self, action))


class PlayerRangeModal(discord.ui.Modal, title="Mini-Max Players"):
    minimum = discord.ui.TextInput(label="Minimum players", default="4", max_length=2)
    maximum = discord.ui.TextInput(label="Maximum players", default="5", max_length=2)
    def __init__(self, parent: "SetupEditorView"):
        super().__init__(); self.parent_view = parent
        self.minimum.default = str(parent.data["min_players"]); self.maximum.default = str(parent.data["max_players"])
    async def on_submit(self, interaction: discord.Interaction):
        try:
            low, high = int(str(self.minimum)), int(str(self.maximum))
            if not (4 <= low <= high <= 6): raise ValueError
        except ValueError:
            return await interaction.response.send_message("Enter valid limits: 4 ≤ minimum ≤ maximum ≤ 6.", ephemeral=True)
        self.parent_view.data["min_players"], self.parent_view.data["max_players"] = low, high
        if self.parent_view.message:
            await self.parent_view.message.edit(embed=self.parent_view.embed(), view=self.parent_view)
        await interaction.response.send_message("<a:tick_tick:1567774293117509727> Player limits updated.", ephemeral=True)


class RequiredForModal(discord.ui.Modal, title="Required for Scrims / Tourneys"):
    scrims = discord.ui.TextInput(label="Scrim IDs (comma separated)", required=False, max_length=500)
    tourneys = discord.ui.TextInput(label="Tourney IDs (comma separated)", required=False, max_length=500)
    def __init__(self, parent: "SetupEditorView"):
        super().__init__(); self.parent_view = parent
        self.scrims.default = parent.data.get("required_scrims", "")
        self.tourneys.default = parent.data.get("required_tourneys", "")
    async def on_submit(self, interaction: discord.Interaction):
        self.parent_view.data["required_scrims"] = str(self.scrims).strip()
        self.parent_view.data["required_tourneys"] = str(self.tourneys).strip()
        if self.parent_view.message:
            await self.parent_view.message.edit(embed=self.parent_view.embed(), view=self.parent_view)
        await interaction.response.send_message("<a:tick_tick:1567774293117509727> Scrim and Tourney requirements updated.", ephemeral=True)


class PanelContentModal(discord.ui.Modal):
    def __init__(self, parent: "SetupEditorView"):
        super().__init__(title="Edit Verification Panel")
        self.parent_view = parent
        self.panel_title = discord.ui.TextInput(
            label="Panel Title", default=parent.data.get("panel_title") or "XT ESPORTS • TEAM VERIFICATION",
            max_length=256, required=True
        )
        self.panel_description = discord.ui.TextInput(
            label="Panel Description", style=discord.TextStyle.paragraph,
            default=parent.data.get("panel_description") or "🛡️ **Verify your team**\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review.",
            max_length=4000, required=True
        )
        self.add_item(self.panel_title)
        self.add_item(self.panel_description)

    async def on_submit(self, interaction: discord.Interaction):
        title = str(self.panel_title).strip()
        description = str(self.panel_description).strip()
        if not title or not description:
            return await interaction.response.send_message("Panel title and description cannot be empty.", ephemeral=True)
        self.parent_view.data["panel_title"] = title
        self.parent_view.data["panel_description"] = description
        if self.parent_view.message:
            await self.parent_view.message.edit(embed=self.parent_view.embed(), view=self.parent_view)
        await interaction.response.send_message("Verification panel title and description updated. The preview is shown in the setup panel; click **Send Panel** when ready.", ephemeral=True)


class QuickSettingsSelect(discord.ui.Select):
    def __init__(self, parent: "SetupEditorView"):
        self.parent_view = parent
        options = [
            discord.SelectOption(label="Multiple Teams: On/Off", value="multiple_teams"),
            discord.SelectOption(label="Fake Users: On/Off", value="fake_users"),
            discord.SelectOption(label="Mini-Max Players", value="players"),
            discord.SelectOption(label="Require IGN/UID: Optional/Mandatory", value="require_ign_uid"),
            discord.SelectOption(label="Owner Details: Yes/No", value="owner_details"),
            discord.SelectOption(label="Required for Scrims/Tourneys", value="required"),
        ]
        super().__init__(placeholder="Configure team options...", min_values=1, max_values=1, options=options, row=3)
    async def callback(self, interaction: discord.Interaction):
        key = self.values[0]
        self.parent_view.message = interaction.message
        if key in ("multiple_teams", "fake_users", "owner_details"):
            self.parent_view.data[key] = 0 if self.parent_view.data[key] else 1
            await self.parent_view.refresh(interaction)
        elif key == "require_ign_uid":
            self.parent_view.data[key] = "mandatory" if self.parent_view.data[key] == "optional" else "optional"
            await self.parent_view.refresh(interaction)
        elif key == "players":
            await interaction.response.send_modal(PlayerRangeModal(self.parent_view))
        else:
            await interaction.response.send_modal(RequiredForModal(self.parent_view))


class ContactChoiceSelect(discord.ui.Select):
    def __init__(self, parent: "SetupEditorView", key: str, options: list[discord.SelectOption]):
        self.parent_view, self.key = parent, key
        super().__init__(placeholder="Select a verification policy...", min_values=1, max_values=1, options=options)
    async def callback(self, interaction: discord.Interaction):
        self.parent_view.data[self.key] = self.values[0]
        await interaction.response.edit_message(content=f"Updated **{self.key.replace('_', ' ').title()}** to **{self.values[0].title()}**.", view=None)
        if self.parent_view.message:
            await self.parent_view.message.edit(embed=self.parent_view.embed(), view=self.parent_view)

class ContactChoiceView(discord.ui.View):
    def __init__(self, parent: "SetupEditorView", key: str, options: list[discord.SelectOption]):
        super().__init__(timeout=120)
        self.add_item(ContactChoiceSelect(parent, key, options))


class SetupEditorView(discord.ui.View):
    def __init__(self, guild: discord.Guild, user_id: int, data: dict[str, Any] | None = None):
        super().__init__(timeout=300)
        self.guild, self.guild_id, self.user_id = guild, guild.id, user_id
        self.message = None
        self.setup_id = data.get("id") if data else None
        self.data = dict(data or {"verification_channel_id": None, "confirmation_channel_id": None,
            "verified_role_id": None, "multiple_teams": 0, "fake_users": 0, "min_players": 4,
            "max_players": 6, "require_ign_uid": "optional", "owner_details": 1,
            "required_scrims": "", "required_tourneys": "",
            "contact_verification": "email", "contact_requirement": "mandatory",
            "panel_title": "XT ESPORTS • TEAM VERIFICATION",
            "panel_description": "🛡️ **Verify your team**\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review."})
        self.add_item(QuickSettingsSelect(self))

    def embed(self) -> discord.Embed:
        role = self.guild.get_role(self.data.get("verified_role_id")) if self.data.get("verified_role_id") else None
        scrim, tourney = self.data.get("required_scrims") or "None", self.data.get("required_tourneys") or "None"
        embed = discord.Embed(title="Quo's Team Verify Setup", color=discord.Color.blurple())
        embed.description = (
            "🔻 **Verification Channel:**\n" + _channel_label(self.guild, self.data.get("verification_channel_id")) + "\n\n"
            "🔻 **Confirmation Channel:**\n" + _channel_label(self.guild, self.data.get("confirmation_channel_id")) + "\n\n"
            "🔻 **Verified Role:**\n" + (role.mention if role else "Not selected") + "\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🔻 **Multiple Teams:** {'On' if self.data['multiple_teams'] else 'Off'}\nWant to allow same user to form multiple teams?\n\n"
            f"🔻 **Fake users:** {'On' if self.data['fake_users'] else 'Off'}\nWant to allow same user in another team as a fake user?\n\n"
            f"🔻 **Mini-Max players:** {self.data['min_players']} - {self.data['max_players']}\nMinimum & Maximum number of players required to form a team.\n\n"
            f"🔻 **Require IGN/UID:** {self.data['require_ign_uid'].title()}\nDo you want IGN (In-game name) & UID (User-ID) of players as mandatory?\n\n"
            f"🔻 **Owner details:** {'Yes' if self.data['owner_details'] else 'No'}\nDo you want to collect owner details?\n\n"
            f"🔻 **Contact verification:** Email OTP only\nWhatsApp verification is disabled\n\n"

            f"🔻 **Required for:** Select\nScrim: {scrim} | Tourney: {tourney}"
        )
        embed.add_field(name="Verification Panel Title (Preview)", value=self.data.get("panel_title") or "XT ESPORTS • TEAM VERIFICATION", inline=False)
        panel_description = self.data.get("panel_description") or "🛡️ **Verify your team**\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review."
        embed.add_field(name="Verification Panel Description (Preview)", value=panel_description[:1024], inline=False)
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id and not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Only the setup creator or a server manager can edit this setup.", ephemeral=True)
            return False
        return True

    async def refresh(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=self.embed(), view=self)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item[Any]):
        await interaction.followup.send("Something went wrong while updating this setup. Please try again.", ephemeral=True)

    @discord.ui.button(label="Back", style=discord.ButtonStyle.secondary, row=4)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(embed=dashboard_embed(self.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(self.guild))

    @discord.ui.button(label="Discard", style=discord.ButtonStyle.danger, row=4)
    async def discard(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Setup changes discarded.", embed=None, view=None)

    @discord.ui.button(label="Save", style=discord.ButtonStyle.success, row=4)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.data.get("verification_channel_id") or not self.data.get("confirmation_channel_id") or not self.data.get("verified_role_id"):
            return await interaction.response.send_message("Select the verification channel, confirmation channel and verified role before saving.", ephemeral=True)
        setup_id = save_setup(self.guild_id, interaction.user.id, self.data, self.setup_id)
        self.setup_id = setup_id
        await interaction.response.edit_message(content=f"<a:tick_tick:1567774293117509727> Setup **{setup_id}** saved successfully.", embed=dashboard_embed(self.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(self.guild))

    @discord.ui.button(label="Edit Panel Text", style=discord.ButtonStyle.secondary, row=4, emoji="📝")
    async def edit_panel_text(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.message = interaction.message
        await interaction.response.send_modal(PanelContentModal(self))

    @discord.ui.button(label="Send Panel", style=discord.ButtonStyle.primary, row=4)
    async def send_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.data.get("verification_channel_id") or not self.data.get("confirmation_channel_id") or not self.data.get("verified_role_id"):
            return await interaction.response.send_message("Select the verification channel, confirmation channel and verified role first.", ephemeral=True)
        setup_id = save_setup(self.guild_id, interaction.user.id, self.data, self.setup_id)
        channel = self.guild.get_channel(self.data["verification_channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("The selected verification channel is unavailable.", ephemeral=True)
        panel = discord.Embed(
            title=self.data.get("panel_title") or "XT ESPORTS • TEAM VERIFICATION",
            description=self.data.get("panel_description") or "🛡️ **Verify your team**\nComplete the captain details, select **4–6 server members**, then enter the in-game name (IGN) and UID for every player. Your registration will be sent for admin review.",
            color=discord.Color.blurple()
        )
        panel.add_field(name="Team size", value=f"{self.data['min_players']}–{self.data['max_players']} players")
        panel.add_field(name="IGN / UID", value=self.data["require_ign_uid"].title())
        panel.set_footer(text=f"DORAEMON • Verification Setup ID: {setup_id}")
        if interaction.client.user:
            panel.set_thumbnail(url=interaction.client.user.display_avatar.url)
        try:
            msg = await channel.send(embed=panel, view=TeamVerifyView(setup_id))
            update_setup(self.guild_id, setup_id, "panel_message_id", msg.id)
        except discord.Forbidden:
            return await interaction.response.send_message("I cannot send messages or embeds in the selected verification channel.", ephemeral=True)
        await interaction.response.edit_message(content=f"<a:tick_tick:1567774293117509727> Setup **{setup_id}** saved and verification panel sent to {channel.mention}.", embed=dashboard_embed(self.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(self.guild))

    @discord.ui.select(cls=discord.ui.ChannelSelect, placeholder="Select Verification Channel...", channel_types=[discord.ChannelType.text], row=0)
    async def verification_channel(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.data["verification_channel_id"] = select.values[0].id
        await self.refresh(interaction)

    @discord.ui.select(cls=discord.ui.ChannelSelect, placeholder="Select Confirmation Channel...", channel_types=[discord.ChannelType.text], row=1)
    async def confirmation_channel(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.data["confirmation_channel_id"] = select.values[0].id
        await self.refresh(interaction)

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder="Select Verified Role...", row=2)
    async def verified_role(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.data["verified_role_id"] = select.values[0].id
        await self.refresh(interaction)


class UltimateScrimsView(discord.ui.View):
    def __init__(self, guild: discord.Guild):
        super().__init__(timeout=300)
        self.guild = guild

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("You need **Manage Server** permission to use this panel.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Create", style=discord.ButtonStyle.primary, emoji="<a:add:1569762214733291641>", row=0)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = SetupEditorView(self.guild, interaction.user.id)
        await interaction.response.edit_message(embed=view.embed(), view=view)

    @discord.ui.button(label="Edit Settings", style=discord.ButtonStyle.secondary, emoji="<a:utility:1567774294908473344>", row=0)
    async def edit(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = SetupPickerView(self.guild, "edit")
        await interaction.response.send_message("Select setup to edit...", view=view, ephemeral=True) if view.children else await interaction.response.send_message("No setups to edit yet.", ephemeral=True)

    @discord.ui.button(label="Get Data", style=discord.ButtonStyle.secondary, emoji="📊", row=1)
    async def data(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = SetupPickerView(self.guild, "data")
        await interaction.response.send_message("Select setup to view its data...", view=view, ephemeral=True) if view.children else await interaction.response.send_message("No setups are configured.", ephemeral=True)

    @discord.ui.button(label="Enable/Disable", style=discord.ButtonStyle.success, emoji="<a:enable:1569233124653797406>", row=1)
    async def toggle(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = SetupPickerView(self.guild, "toggle")
        await interaction.response.send_message("Select setup to toggle...", view=view, ephemeral=True) if view.children else await interaction.response.send_message("No setups are configured.", ephemeral=True)

    @discord.ui.button(label="Delete", style=discord.ButtonStyle.danger, emoji="<a:trash:1569527810643460227>", row=2)
    async def delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = SetupPickerView(self.guild, "delete")
        await interaction.response.send_message("Select setup to delete...", view=view, ephemeral=True) if view.children else await interaction.response.send_message("No setups are configured.", ephemeral=True)

    @discord.ui.button(label="Help", style=discord.ButtonStyle.secondary, emoji="<a:misc:1569527798094237706>", row=2)
    async def help_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("**Ultimate Scrims Help**\n• Create a setup and choose its channels and verified role.\n• Use Configure team options to change team rules.\n• Save stores the setup; Send Panel also posts the team verification panel.\n• Edit, Get Data, Enable/Disable and Delete act on the selected setup.\n• Requires Manage Server permission.", ephemeral=True)


class TeamVerify(Cog, name="Team Verification"):
    def __init__(self, bot):
        self.bot = bot
        # Re-register each public panel against its setup ID after a restart.
        try:
            with _db() as con:
                panels = con.execute("SELECT id, panel_message_id FROM setups WHERE panel_message_id IS NOT NULL").fetchall()
            for row in panels:
                bot.add_view(TeamVerifyView(int(row["id"])), message_id=int(row["panel_message_id"]))
        except sqlite3.Error:
            bot.add_view(TeamVerifyView())
        # Restore pending approval buttons on their original confirmation messages.
        for record in read_records():
            if record.get("status") == "pending" and record.get("record_id") and record.get("review_message_id"):
                try:
                    bot.add_view(TeamReviewView(record["record_id"]), message_id=int(record["review_message_id"]))
                except (TypeError, ValueError):
                    continue

    @app_commands.command(name="uscrims", description="Open the Ultimate Scrims setup manager")
    @app_commands.guild_only()
    @app_commands.default_permissions(manage_guild=True)
    async def uscrims(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("You need **Manage Server** permission to use /uscrims.", ephemeral=True)
        await interaction.response.send_message(embed=dashboard_embed(interaction.guild, interaction.user, interaction.client.user), view=UltimateScrimsView(interaction.guild))


async def setup(bot):
    await bot.add_cog(TeamVerify(bot))
