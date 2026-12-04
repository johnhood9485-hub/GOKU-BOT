from __future__ import annotations

from difflib import get_close_matches
from typing import List, Mapping

import discord
from discord.ext import commands

import config
from models import Guild, User
from utils import LinkButton, LinkType, DoraemonPaginator, truncate_string

from .Cog import Cog


class HelpModuleSelect(discord.ui.Select):
    """Dropdown that displays commands from the actual loaded cogs."""

    def __init__(self, mapping: Mapping[Cog, List[commands.Command]], prefix: str):
        self.mapping = mapping
        self.prefix = prefix
        options = []
        for cog, cmds in mapping.items():
            if not cog:
                continue
            visible = [cmd for cmd in cmds if not cmd.hidden]
            if not visible:
                continue
            label = cog.qualified_name[:100]
            options.append(discord.SelectOption(
                label=label,
                value=label,
                description=f"{len(visible)} commands"[:100],
            ))
        if not options:
            options = [discord.SelectOption(label="No modules available", value="none")]
        super().__init__(
            placeholder="Select a module to view commands...",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]
        if selected == "none":
            return await interaction.response.send_message("No command modules are available.", ephemeral=True)
        cog = next((c for c in self.mapping if c and c.qualified_name == selected), None)
        if cog is None:
            return await interaction.response.send_message("That module is no longer loaded.", ephemeral=True)
        commands_list = [cmd for cmd in self.mapping.get(cog, []) if not cmd.hidden]
        lines = []
        for command in sorted(commands_list, key=lambda item: item.qualified_name.lower()):
            description = truncate_string(command.short_doc or "No description", 70)
            lines.append(f"`{self.prefix}{command.qualified_name}` — {description}")
        description = "\n".join(lines) or "No visible commands in this module."
        if len(description) > 4000:
            description = description[:3990] + "..."
        embed = discord.Embed(
            title=f" {cog.qualified_name.title()} Commands",
            description=f"⬩➤ <:slash:1568293361637531668> COMMAND DIRECTORY\n\n{description}",
            color=discord.Color.from_rgb(220, 53, 69),
        )
        embed.set_footer(text="DORAEMON • PUBG MOBILE / BGMI")
        if interaction.client.user:
            embed.set_thumbnail(url=interaction.client.user.display_avatar.url)
        await interaction.response.edit_message(embed=embed, view=self.view)


class OldMenuSelect(discord.ui.Select):
    """Legacy help dropdown with working module, slash-command and home entries."""

    MODULE_PRESENTATION = {
        "scrims": ("<:scrims:1567962701790052352>", "Create and manage scrims, slots and team reservations."),
        "esports": ("<:esports:1567962659482107995>", "Esports, tournaments, team tools and match management."),
        "mod": ("<:Moderator:1556268267771789392>", "Server moderation and staff management commands."),
        "premium": ("<a:emoji_72:1567962754344558724>", "Premium status, benefits and server premium tools."),
        "premiumcog": ("<a:emoji_72:1567962754344558724>", "Premium status, benefits and server premium tools."),
        "stablemisc": ("<a:misc:1569527798094237706>", "General bot features and miscellaneous utilities."),
        "commandsync": ("<a:sync:1569759401101889617>", "Manage and synchronize registered application commands."),
        "sync": ("<a:sync:1569759401101889617>", "Manage and synchronize registered application commands."),
        "utility": ("<a:utility:1567774294908473344>", "Useful server, member and bot utility commands."),
        "community": ("<:community:1567962829397557420>", "Community tools and member engagement features."),
        "emojigallery": ("<a:pubg_pan:1567774290143740027>", "Browse and manage the server emoji gallery."),
        "health": ("<:health:1567962848943149086>", "Check bot health, status and system information."),
        "sticky": ("<a:emoji_13:1570852307158179960>", "Create and manage automatically refreshed sticky messages."),
        "teamverify": ("<a:tick_tick:1567774293117509727>", "Team registration, player details and verification requests."),
        "teamverification": ("<a:tick_tick:1567774293117509727>", "Team registration, player details and verification requests."),
        "reminder": ("<:reminder:1568292485795545232>", "Set reminders and manage scheduled notifications."),
        "ticket": ("<:ticket:1568291876388343808>", "Support tickets and staff assistance tools."),
    }

    def __init__(self, mapping, prefix, main_embed):
        self.mapping = mapping
        self.prefix = prefix
        self.main_embed = main_embed
        options = []
        for cog, cmds in mapping.items():
            if not cog:
                continue
            visible = [cmd for cmd in cmds if not cmd.hidden]
            if not visible:
                continue
            name = cog.qualified_name
            label = name[:100]
            key = name.lower().replace("_", "").replace(" ", "")
            emoji, description = self.MODULE_PRESENTATION.get(
                key, ("<a:pubg_pan:1567774290143740027>", f"View {name} commands and available features.")
            )
            options.append(discord.SelectOption(
                label=label,
                value=f"module:{name}",
                description=description[:100],
                emoji=emoji,
            ))

        # Keep both navigation pages available even when many cogs are loaded.
        options = options[:23]
        options.extend([
            discord.SelectOption(
                label="Slash Commands",
                value="slash_commands",
                description="⚡ Browse all registered slash commands.",
                emoji="<a:prime_emoji:1568926450520948816>",
            ),
            discord.SelectOption(
                label="Go Main Menu",
                value="main_menu",
                description="🏠 Return to the main DORAEMON help menu.",
                emoji="<a:exit:1569004115168591953>",
            ),
        ])
        super().__init__(
            placeholder="Choose a module or help page...",
            min_values=1,
            max_values=1,
            options=options[:25],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]

        if selected == "main_menu":
            main_view = HelpMenuView(self.mapping, self.prefix, self.main_embed)
            return await interaction.response.edit_message(
                embed=discord.Embed.from_dict(self.main_embed.to_dict()),
                view=main_view,
            )

        if selected == "slash_commands":
            try:
                slash_commands = await interaction.client.tree.fetch_commands()
                lines = [
                    f"`/{command.name}` — {command.description or 'No description'}"
                    for command in slash_commands
                ]
                description = "\n".join(lines) or "No slash commands are currently registered."
            except (discord.HTTPException, discord.Forbidden):
                description = "Unable to retrieve registered slash commands right now."
            embed = discord.Embed(
                title="⚡ Slash Commands",
                description=description[:4000],
                color=discord.Color.from_rgb(220, 53, 69),
            )
            embed.set_footer(text="DORAEMON • PUBG MOBILE / BGMI")
            if interaction.client.user:
                embed.set_thumbnail(url=interaction.client.user.display_avatar.url)
            return await interaction.response.edit_message(embed=embed, view=self.view)

        if selected.startswith("module:"):
            module_name = selected.partition(":")[2]
            cog = next(
                (item for item in self.mapping if item and item.qualified_name == module_name),
                None,
            )
            if cog is None:
                return await interaction.response.send_message(
                    "That module is no longer loaded. Please reopen the help menu.",
                    ephemeral=True,
                )

            commands_list = [cmd for cmd in self.mapping.get(cog, []) if not cmd.hidden]
            lines = []
            for command in sorted(commands_list, key=lambda item: item.qualified_name.lower()):
                description = truncate_string(command.short_doc or "No description", 70)
                lines.append(f"`{self.prefix}{command.qualified_name}` — {description}")
            command_text = "\n".join(lines) or "No visible commands in this module."
            if len(command_text) > 3600:
                command_text = command_text[:3590] + "..."

            key = cog.qualified_name.lower().replace("_", "").replace(" ", "")
            emoji, module_description = self.MODULE_PRESENTATION.get(
                key, ("<a:pubg_pan:1567774290143740027>", f"Commands and features available in {cog.qualified_name}.")
            )
            embed = discord.Embed(
                title=f"{emoji} {cog.qualified_name.title()} Commands",
                description=(
                    f"{module_description}\n\n"
                    f"╭・<a:help:1568604783965769838> COMMAND DIRECTORY\n\n"
                    f"{command_text}"
                )[:4000],
                color=discord.Color.from_rgb(220, 53, 69),
            )
            embed.set_footer(text="DORAEMON • PUBG MOBILE / BGMI")
            if interaction.client.user:
                embed.set_thumbnail(url=interaction.client.user.display_avatar.url)
            return await interaction.response.edit_message(embed=embed, view=self.view)

        return await interaction.response.send_message(
            "Invalid help menu selection. Please reopen the help menu.",
            ephemeral=True,
        )


class OldMenuDropdownView(discord.ui.View):
    def __init__(self, mapping, prefix, main_embed):
        super().__init__(timeout=180)
        self.add_item(OldMenuSelect(mapping, prefix, main_embed))


class HelpMenuView(discord.ui.View):
    def __init__(self, mapping, prefix, main_embed):
        super().__init__(timeout=180)
        self.mapping = mapping
        self.prefix = prefix
        self.main_embed = main_embed

    @discord.ui.button(label="Main Menu", emoji="<a:box:1569527788007067668>", style=discord.ButtonStyle.primary)
    async def old_menu(self, interaction: discord.Interaction, button: discord.ui.Button):
        dropdown_view = OldMenuDropdownView(self.mapping, self.prefix, self.main_embed)
        await interaction.response.edit_message(
            embed=discord.Embed(
                title="DORAEMON • Main Help Menu",
                description="Select a module from the dropdown to view its commands. You can also browse slash commands or return to the main menu.",
                color=getattr(interaction.client, "color", discord.Color.blurple()),
            ),
            view=dropdown_view,
        )

    @discord.ui.button(label="Links", emoji="<a:link:1569527765361762406>", style=discord.ButtonStyle.primary)
    async def free_custom(self, interaction: discord.Interaction, button: discord.ui.Button):
        support = getattr(config, "SERVER_LINK", "")
        invite = getattr(config, "BOT_INVITE", "")
        links = []
        if invite.startswith("https://"):
            links.append(f"[Invite Me]({invite})")
        if support.startswith("https://") or support.startswith("http://"):
            links.append(f"[Support Server]({support})")
        text = "Custom John hood include tickets and community tools where enabled."
        if links:
            text += "\n\n" + " | ".join(links)
        await interaction.response.send_message(text, ephemeral=True)

    @discord.ui.button(emoji="<a:cross:1568286886537990236>", style=discord.ButtonStyle.danger)
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await interaction.response.defer()
            await interaction.message.delete()
        except discord.HTTPException:
            if not interaction.response.is_done():
                await interaction.response.send_message("I couldn't delete this help message.", ephemeral=True)


class HelpCommand(commands.HelpCommand):
    def __init__(self) -> None:
        super().__init__(
            verify_checks=False,
            command_attrs={
                "cooldown": commands.CooldownMapping.from_cooldown(1, 8.0, commands.BucketType.member),
                "help": "Shows help about the bot, a command, or a category",
            },
        )

    @property
    def color(self):
        return getattr(self.context.bot, "color", discord.Color.red())

    async def _get_premium_text(self, ctx: commands.Context) -> str:
        if ctx.guild is None:
            return "Unavailable in DMs"
        try:
            record = await Guild.get_or_none(guild_id=ctx.guild.id)
            if record and record.is_premium:
                return "Active"
        except Exception:
            pass
        return "None"

    async def send_bot_help(self, mapping: Mapping[Cog, List[commands.Command]]):
        ctx = self.context
        prefix = ctx.prefix if isinstance(ctx.prefix, str) else str(config.PREFIX)

        # Filter command visibility without querying the user table once per cog.
        is_dev = False
        try:
            user = await User.get_or_none(user_id=ctx.author.id)
            is_dev = bool(user and user.is_dev)
        except Exception:
            is_dev = False

        visible_mapping = {}
        hidden = {"HelpCog", "Dev"}
        for cog, cmds in mapping.items():
            if cog and not is_dev and cog.qualified_name in hidden:
                continue
            try:
                filtered = cmds if is_dev else await self.filter_commands(cmds, sort=True)
            except Exception:
                filtered = [cmd for cmd in cmds if not cmd.hidden]
            if filtered:
                visible_mapping[cog] = filtered

        premium = await self._get_premium_text(ctx)
        embed = discord.Embed(
            title=" <:pubg_mobile:1567774288684122134> Help Menu",
            description=(
                "Select a module below to view its commands."
            ),
            color=self.color,
        )
        bot_user = ctx.bot.user
        if bot_user:
            embed.set_author(name="DORAEMON • OFFICIAL HELP CENTER", icon_url=bot_user.display_avatar.url)
            embed.set_thumbnail(url=bot_user.display_avatar.url)
        embed.add_field(
            name="╭┈➤<a:se_roles:1567774266793922680> BASIC INFORMATION",
            value=f" <a:arrow_arrow:1567774277644845139> **Prefix:** `{prefix}`\n <a:arrow_arrow:1567774277644845139> **Prime emoji:** <a:prime_emoji:1568926450520948816>\n <a:arrow_arrow:1567774277644845139> **Badge:** <a:doraemon:1568924462357680128>\n <a:arrow_arrow:1567774277644845139> **Premium:** {'<a:emoji_72:1567962754344558724>' if premium == 'Active' else ''}{premium} \n ╰┈➤───────────────────────",
            inline=False,
        )

        module_names = [c.qualified_name.title() for c in visible_mapping if c]
        def module_icon(name: str) -> str:
            key = name.lower()
            if "esport" in key: 
                return "<:esports:1567962659482107995>"
            if "scrim" in key: 
                return "<:scrims:1567962701790052352>"
            if "tourney" in key: 
                return "<:PUBGtournament:1513742871050850425>"  
            if "mod" in key:
                return "<:Moderator:1556268267771789392>"
            if "premium" in key:
                return "<a:emoji_72:1567962754344558724>"
            if "emojigallery" in key or "emoji" in key or "gallery" in key:
                return "<a:pubg_pan:1567774290143740027>"
            if "stablemisc" in key: 
                return "<a:misc:1569527798094237706>"
            if "sync" in key: 
                return "<a:sync:1569759401101889617>"
            if "ticket" in key:
                return "<:ticket:1568291876388343808>"
            if "community" in key: 
                return "<:community:1567962829397557420>"  
            if "utility" in key:
                return "<a:utility:1567774294908473344>"
            if "reminder" in key:
                return "<:reminder:1568292485795545232>"
            if "teamverification" in key or "team" in key or "verification" in key:
                return "<a:tick_tick:1567774293117509727>"
            if "health" in key: 
                return "<:health:1567962848943149086>"  
            if "sticky" in key or "stickies" in key or "stickey" in key or "dstickey" in key:
                return "<a:emoji_13:1570852307158179960>"
        module_text = "\n".join(f"{module_icon(name)}  **{name}**" for name in module_names)
        embed.add_field(name="╭┈➤<:pubg_mobile:1567774288684122134> MODULES <:pubg_mobile:1567774288684122134>", value=module_text[:1024] or "No modules loaded.", inline=False)

        links = []
        if getattr(config, "BOT_INVITE", "").startswith("https://"):
            links.append(f"[Invite Me]({config.BOT_INVITE})")
        if getattr(config, "SERVER_LINK", "").startswith(("https://", "http://")):
            links.append(f"[Support Server]({config.SERVER_LINK})")
        if getattr(config, "WEBSITE", "").startswith("https://"):
            links.append(f"[Website]({config.WEBSITE})")
        embed.add_field(name="╰┈➤ <a:globe:1568926461576876032> OFFICIAL LINKS", value="  |  ".join(links) if links else "Links are not configured.", inline=False)
        embed.set_footer(text=f"Requested by {ctx.author.display_name} • DORAEMON PUBG MOBILE / BGMI", icon_url=ctx.author.display_avatar.url)
        embed.timestamp = discord.utils.utcnow()

        view = HelpMenuView(visible_mapping, prefix, embed)
        await ctx.send(embed=embed, view=view, embed_perms=True)

    async def send_group_help(self, group: commands.Group):
        prefix = self.context.prefix
        if not group.commands:
            return await self.send_command_help(group)
        embed = discord.Embed(color=self.color, title=f"{group.qualified_name} {group.signature}")
        description = group.help or "No description provided..."
        commands_text = "\n".join(
            f"`{prefix}{command.qualified_name}` : {truncate_string(command.short_doc, 60)}"
            for command in group.commands if not command.hidden
        )
        embed.description = f"> {description}\n\n**Subcommands**\n{commands_text or 'No visible subcommands.'}"
        embed.set_footer(text=f'Use "{prefix}help <command>" for more information.')
        if group.aliases:
            embed.add_field(name="Aliases", value=", ".join(f"`{alias}`" for alias in group.aliases), inline=False)
        if group.extras:
            gif = group.extras.get("gif")
            if gif:
                embed.set_image(url=gif)
        await self.context.send(embed=embed, embed_perms=True)

    async def send_cog_help(self, cog: Cog):
        paginator = DoraemonPaginator(self.context, per_page=14)
        count = 0
        for command in cog.get_commands():
            if not command.hidden:
                brief = truncate_string(command.short_doc or "No Information...", 60)
                paginator.add_line(f"`{command.qualified_name}` : {brief}")
                count += 1
        paginator.title = f"{cog.qualified_name.title()} ({count})"
        await paginator.start()

    async def send_command_help(self, cmd: commands.Command):
        embed = discord.Embed(color=self.color, title="Command: " + cmd.qualified_name)
        aliases = ", ".join(f"`{alias}`" for alias in cmd.aliases) if cmd.aliases else "No aliases"
        description = (
            f"**Description:** {cmd.help or 'No help found...'}\n"
            f"**Usage:** `{self.get_command_signature(cmd)}`\n"
            f"**Aliases:** {aliases}"
        )
        examples = cmd.extras.get("examples") if cmd.extras else None
        if examples:
            description += "\n**Examples:**\n```" + "\n".join(f"{self.context.prefix}{item}" for item in examples) + "```"
        else:
            description += "\n**Examples:** Command has no examples."
        embed.description = description[:4000]
        gif = cmd.extras.get("gif") if cmd.extras else None
        if gif:
            embed.set_image(url=gif)
        await self.context.send(embed=embed, embed_perms=True)

    async def command_not_found(self, string: str):
        message = f"Could not find the `{string}` command. "
        commands_list = (str(command) for command in self.context.bot.walk_commands())
        matches = get_close_matches(string, commands_list)
        if matches:
            message += "Did you mean...\n" + "\n".join(matches)
        return message
