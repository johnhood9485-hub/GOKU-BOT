from __future__ import annotations

from datetime import datetime, timedelta, timezone
import discord
from discord import app_commands
from discord.ext import commands
from models import Guild

OK = '<a:approved:1569900594011836506>'
ERR = '<a:error:1569904671450075146>'
ARROW = '<a:xt_arrow:1569527735221755934>'

PERMISSION_OPTIONS = [
    ('view_channel', 'View Channel'), ('send_messages', 'Send Messages'),
    ('read_message_history', 'Read Message History'), ('manage_messages', 'Manage Messages'),
    ('connect', 'Connect to Voice'), ('speak', 'Speak'), ('manage_channels', 'Manage Channels'),
    ('manage_roles', 'Manage Roles'), ('mention_everyone', 'Mention Everyone'),
    ('attach_files', 'Attach Files'), ('embed_links', 'Embed Links'),
]

class PermissionPanel(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.channels: list[discord.abc.GuildChannel] = []
        self.permissions: set[str] = set()
        self.roles: list[discord.Role] = []
        self.users: list[discord.Member] = []

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(f'{ERR} Only the person who opened this panel can use it.', ephemeral=True)
            return False
        return True

    @discord.ui.select(cls=discord.ui.ChannelSelect, placeholder='Select channels or categories', min_values=1, max_values=25,
                               channel_types=[discord.ChannelType.text, discord.ChannelType.voice, discord.ChannelType.category,
                                              discord.ChannelType.news, discord.ChannelType.stage_voice])
    async def channel_select(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.channels = list(select.values)
        await interaction.response.send_message(f'{OK} Selected {len(self.channels)} channel(s)/category(ies).', ephemeral=True)

    @discord.ui.select(placeholder='Select permissions to allow', min_values=1, max_values=len(PERMISSION_OPTIONS),
                       options=[discord.SelectOption(label=label, value=key) for key, label in PERMISSION_OPTIONS])
    async def permission_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        self.permissions = set(select.values)
        await interaction.response.send_message(f'{OK} Selected {len(self.permissions)} permission(s).', ephemeral=True)

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder='Select target roles', min_values=0, max_values=10)
    async def role_select(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.roles = list(select.values)
        await interaction.response.send_message(f'{OK} Selected {len(self.roles)} role(s).', ephemeral=True)

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder='Select target users', min_values=0, max_values=10)
    async def user_select(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        self.users = [m for m in select.values if isinstance(m, discord.Member)]
        await interaction.response.send_message(f'{OK} Selected {len(self.users)} member(s).', ephemeral=True)

    @discord.ui.button(label='Save permissions', style=discord.ButtonStyle.success, row=4)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        if not guild or not self.channels or not self.permissions or not (self.roles or self.users):
            return await interaction.response.send_message(f'{ERR} Select channels, permissions, and at least one role or user.', ephemeral=True)
        me = guild.me
        if not me or not me.guild_permissions.manage_roles:
            return await interaction.response.send_message(f'{ERR} I need Manage Roles permission to edit channel overwrites.', ephemeral=True)
        if not me.guild_permissions.manage_channels:
            return await interaction.response.send_message(f'{ERR} I need Manage Channels permission.', ephemeral=True)
        overwrite_values = {key: True for key in self.permissions}
        changed = 0
        try:
            for channel in self.channels:
                targets = self.roles + self.users
                for target in targets:
                    overwrite = channel.overwrites_for(target)
                    for permission_name, allowed in overwrite_values.items():
                        setattr(overwrite, permission_name, allowed)
                    await channel.set_permissions(target, overwrite=overwrite,
                                                  reason=f'Permission panel used by {interaction.user} ({interaction.user.id})')
                    changed += 1
        except discord.Forbidden:
            return await interaction.response.send_message(f'{ERR} Discord denied an overwrite. Check bot permissions and role hierarchy.', ephemeral=True)
        except discord.HTTPException as exc:
            return await interaction.response.send_message(f'{ERR} Discord API error: `{exc}`', ephemeral=True)
        await interaction.response.send_message(f'{OK} Applied permissions to {changed} channel-target pair(s).', ephemeral=True)

    @discord.ui.button(label='Reset selections', style=discord.ButtonStyle.danger, row=4)
    async def reset(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.channels.clear(); self.permissions.clear(); self.roles.clear(); self.users.clear()
        await interaction.response.send_message(f'{OK} Panel selections cleared. Reopen `/manageperms` to choose new values.', ephemeral=True)

    @discord.ui.button(label='Close', style=discord.ButtonStyle.secondary, row=4)
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content='Permission panel closed.', embed=None, view=None)

class AdminPanels(commands.Cog):
    def __init__(self, bot): self.bot = bot

    @app_commands.command(name='manageperms', description='Open the interactive channel and category permission manager.')
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_channels=True)
    async def manageperms(self, interaction: discord.Interaction):
        embed = discord.Embed(title='Manage Permissions of Channels & Categories',
            description=('Select channels/categories, permissions, and target roles/users below.\n\n'
                         '**Selected Channels/Categories:** Choose below\n**Selected Permissions:** Choose below\n'
                         '**Target Roles/Users:** Choose below\n\n'
                         'Only selected permissions are granted. Existing unrelated overwrite values are preserved.'),
            color=discord.Color.from_rgb(237, 45, 48))
        embed.set_footer(text=f'Requested by {interaction.user.display_name}')
        await interaction.response.send_message(embed=embed, view=PermissionPanel(interaction.user.id), ephemeral=False)

    @app_commands.command(name='pmanage', description='Open premium management: status, info, claim, or transfer.')
    @app_commands.guild_only()
    @app_commands.describe(action='Choose a premium action', target='Target server ID for claim/transfer', duration='Duration such as 30d, 90d, 1y, or lifetime')
    @app_commands.choices(action=[app_commands.Choice(name=x, value=x) for x in ['status','info','claim','transfer']])
    async def pmanage(self, interaction: discord.Interaction, action: app_commands.Choice[str], target: str | None = None, duration: str = 'lifetime'):
        current, _ = await Guild.get_or_create(guild_id=interaction.guild_id)
        if action.value in ('status', 'info'):
            expiry = 'Lifetime' if current.premium_end_time is None else discord.utils.format_dt(current.premium_end_time, 'F')
            embed = discord.Embed(title='Premium Management', color=discord.Color.gold())
            embed.add_field(name='Current server', value=f'{interaction.guild.name} (`{interaction.guild_id}`)', inline=False)
            embed.add_field(name='Status', value='Active' if current.is_premium else 'Inactive')
            embed.add_field(name='Expiry', value=expiry)
            embed.add_field(name='Granted by', value=str(current.made_premium_by or 'Not recorded'))
            embed.set_footer(text=f'Requested by {interaction.user.display_name}')
            return await interaction.response.send_message(embed=embed, ephemeral=True)
        if not await self.bot.is_owner(interaction.user):
            return await interaction.response.send_message(f'{ERR} Only the bot owner can claim or transfer premium.', ephemeral=True)
        target_id = interaction.guild_id
        if target:
            try: target_id = int(target)
            except ValueError: return await interaction.response.send_message(f'{ERR} Target must be a numeric server ID.', ephemeral=True)
        if action.value == 'transfer' and target_id == interaction.guild_id:
            return await interaction.response.send_message(f'{ERR} Choose a different target server ID for transfer.', ephemeral=True)
        if action.value == 'transfer':
            target_record, _ = await Guild.get_or_create(guild_id=target_id)
            if not current.is_premium:
                return await interaction.response.send_message(f'{ERR} This server does not have active premium to transfer.', ephemeral=True)
            target_record.is_premium = True
            target_record.premium_end_time = current.premium_end_time
            target_record.made_premium_by = interaction.user.id
            await target_record.save()
            current.is_premium = False; current.premium_end_time = None
            await current.save()
            return await interaction.response.send_message(f'{OK} Premium transferred to server `{target_id}`. Role synchronization may be required there.', ephemeral=True)
        end_time = None
        if duration.lower() != 'lifetime':
            import re
            match = re.fullmatch(r'(\d+)(d|day|days|m|month|months|y|yr|year|years)', duration.lower())
            if not match: return await interaction.response.send_message(f'{ERR} Invalid duration. Use `30d`, `90d`, `1y`, or `lifetime`.', ephemeral=True)
            amount = int(match.group(1)); unit = match.group(2)
            if amount < 1 or amount > 3650: return await interaction.response.send_message(f'{ERR} Duration must be between 1 and 3650 units.', ephemeral=True)
            days = amount * (365 if unit in ('y','yr','year','years') else 30 if unit in ('m','month','months') else 1)
            end_time = datetime.now(timezone.utc) + timedelta(days=days)
        current.is_premium = True; current.premium_end_time = end_time; current.made_premium_by = interaction.user.id; current.premium_notified = False
        await current.save()
        await interaction.response.send_message(f'{OK} Premium activated for **{interaction.guild.name}**. Duration: **{duration}**.', ephemeral=True)

    @app_commands.command(name='createrole', description='Create a role with a name, colour, and selected permissions.')
    @app_commands.guild_only()
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(name='New role name', colour='Hex colour, e.g. #8A2BE2', permissions='Comma-separated permission names, e.g. view_channel,send_messages')
    async def createrole(self, interaction: discord.Interaction, name: str, colour: str = '#5865F2', permissions: str = 'view_channel,send_messages'):
        guild = interaction.guild; me = guild.me
        if not me or not me.guild_permissions.manage_roles:
            return await interaction.response.send_message(f'{ERR} I need Manage Roles permission.', ephemeral=True)
        if len(name) > 100: return await interaction.response.send_message(f'{ERR} Role name must be 100 characters or fewer.', ephemeral=True)
        try: color = discord.Color(int(colour.strip().lstrip('#'), 16))
        except ValueError: return await interaction.response.send_message(f'{ERR} Invalid colour. Use a hex value such as `#8A2BE2`.', ephemeral=True)
        allowed = {key for key, _ in PERMISSION_OPTIONS}
        selected = {item.strip().lower() for item in permissions.split(',') if item.strip()}
        invalid = selected - allowed
        if invalid: return await interaction.response.send_message(f'{ERR} Unsupported permission(s): `{", ".join(sorted(invalid))}`. Allowed: `{", ".join(sorted(allowed))}`.', ephemeral=True)
        perms = discord.Permissions.none()
        for key in selected: setattr(perms, key, True)
        try:
            role = await guild.create_role(name=name, colour=color, permissions=perms, reason=f'Created by {interaction.user} using /createrole')
        except discord.Forbidden:
            return await interaction.response.send_message(f'{ERR} Discord denied role creation. Move my highest role above the position where the new role should be.', ephemeral=True)
        await interaction.response.send_message(f'{OK} Created {role.mention} with permissions: `{", ".join(sorted(selected)) or "none"}`.', ephemeral=True)

async def setup(bot):
    await bot.add_cog(AdminPanels(bot))
