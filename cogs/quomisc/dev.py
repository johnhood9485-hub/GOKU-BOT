from __future__ import annotations

import typing as T

if T.TYPE_CHECKING:
    from core import DORAEMON

import asyncio
import datetime

import discord
from discord.ext import commands
from prettytable import PrettyTable

from core import Cog, Context
from models import BlockIdType, BlockList, Commands, User
from utils import get_ipm

from .helper import tabulate_query

__all__ = ("Dev",)


class Dev(Cog):
    def __init__(self, bot: DORAEMON):
        self.bot = bot

    async def cog_check(self, ctx: Context):
        """Restrict every command in this cog to configured developers/owner."""
        configured = set(getattr(self.bot.config, "DEVS", []) or [])
        owner_id = int(getattr(self.bot.config, "OWNER_ID", 0) or 0)
        if ctx.author.id == owner_id and owner_id:
            return True
        if ctx.author.id in configured:
            return True
        user = await User.get_or_none(user_id=ctx.author.id)
        return bool(user and user.is_dev)

    @commands.group(hidden=True, invoke_without_command=True, aliases=["blacklist"])
    async def bl(self, ctx: Context):
        """Blocklist commands."""
        await ctx.send_help(ctx.command)

    @bl.command(name="add")
    async def bl_add(self, ctx: Context, item: discord.User | int, *, reason: str = None):
        """Block a user or guild from using the bot."""
        block_id_type = BlockIdType.USER if isinstance(item, discord.User) else BlockIdType.GUILD
        block_id = item.id if isinstance(item, discord.User) else item

        record = await BlockList.get_or_none(block_id=block_id, block_id_type=block_id_type)
        if record:
            return await ctx.error(f"{item} is already blocked.")

        await BlockList.create(block_id=block_id, block_id_type=block_id_type, reason=reason)
        self.bot.cache.blocked_ids.add(block_id)
        await ctx.success(f"{item} has been blocked.")

    @bl.command(name="remove")
    async def bl_remove(self, ctx: Context, item: discord.User | int):
        """Unblock a user or guild from using the bot."""
        block_id = item.id if isinstance(item, discord.User) else item

        record = await BlockList.get_or_none(block_id=block_id)
        if not record:
            return await ctx.error(f"{item} is not blocked.")

        await record.delete()
        self.bot.cache.blocked_ids.discard(block_id)
        await ctx.success(f"{item} has been unblocked.")

    @bl.command(name="debug")
    async def bl_debug(self, ctx: Context, *, code: str):
        """Evaluate Python code (dev-only)."""

        import io, textwrap, traceback
        from contextlib import redirect_stdout

        code = code.strip("` ")
        if code.startswith("py\n"):
            code = code[3:]

        env = {
            "bot": self.bot,
            "ctx": ctx,
            "discord": discord,
            "commands": commands,
            "asyncio": asyncio,
            "datetime": datetime,
            "T": T,
            "self": self,
            "user": ctx.author,
            "_": getattr(self, "_last_eval_result", None),
        }

        stdout = io.StringIO()
        try:
            wrapped = f"async def _eval():\n{textwrap.indent(code, '    ')}"
            exec(wrapped, env)
            func = env["_eval"]
            with redirect_stdout(stdout):
                result = await func()
        except Exception as e:
            value = stdout.getvalue()
            error = "".join(traceback.format_exception(type(e), e, e.__traceback__))
            return await ctx.error(f"```py\n{value}{error}```")

        self._last_eval_result = result
        value = stdout.getvalue()
        output = f"{value}{result!r}" if result is not None else value
        if not output.strip():
            output = "No output."

        if len(output) > 1900:
            await ctx.send(file=discord.File(io.BytesIO(output.encode()), filename="output.txt"))
        else:
            await ctx.success(f"```py\n{output}```")


    @commands.group(hidden=True, invoke_without_command=True)
    async def botupdate(self, ctx: Context):
        await ctx.send_help(ctx.command)

    @botupdate.command(name="on")
    async def botmaintenance_on(self, ctx: Context, *, msg: str = None):
        self.bot.lockdown = True
        self.bot.lockdown_msg = msg
        await ctx.success("Now in maintenance mode")
        await asyncio.sleep(120)

        if not self.bot.lockdown:
            return await ctx.error("Lockdown mode has been cancelled")

        await ctx.success("Reloading...")
        self.bot.reboot()

    @botupdate.command(name="off")
    async def botmaintenance_off(self, ctx: Context):
        self.bot.lockdown, self.bot.lockdown_msg = False, None
        await ctx.success("Okay, stopped reload.")

    @commands.command(hidden=True)
    async def cmds(self, ctx: Context):
        total_uses = await Commands.all().count()

        records = await ctx.db.fetch(
            "SELECT cmd, COUNT(*) AS uses FROM commands GROUP BY cmd ORDER BY uses DESC LIMIT 15 "
        )

        table = PrettyTable()
        table.field_names = ["Command", "Invoke Count"]
        for record in records:
            table.add_row([record["cmd"], record["uses"]])

        table = table.get_string()
        embed = self.bot.embed(ctx, title=f"Command Usage ({total_uses})")
        embed.description = f"```{table}```"

        cmds = sum(1 for i in self.bot.walk_commands())

        embed.set_footer(text="Total Commands: {}  | Invoke rate per minute: {}".format(cmds, round(get_ipm(ctx.bot), 2)))

        await ctx.send(embed=embed)

    @commands.group(hidden=True, invoke_without_command=True, name="history")
    async def command_history(self, ctx):
        """Command history."""
        # SQLite-compatible equivalent of the original PostgreSQL query.
        query = """SELECT
                        CASE WHEN failed THEN cmd || ' [!]' ELSE cmd END AS "cmd",
                        datetime(used_at, 'localtime') AS "invoked",
                        user_id,
                        guild_id
                   FROM commands
                   ORDER BY used_at DESC
                   LIMIT 15;
                """
        await tabulate_query(ctx, query)

    @commands.command(hidden=True)
    async def update(self, ctx: Context, mode: str = "pull"):
        """
        Update the bot from GitHub.
        Modes:
        - pull  → Normal git pull
        - reset → git reset --hard origin/main
        - force → fetch + hard reset + pull
        """

        import os
        import subprocess

        REPO_URL = "https://github.com/CycloneAddons/DORAEMON"
        BRANCH = "main"

        def run(cmd):
            return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        log = []

        log.append(f"📌 Working directory: {os.getcwd()}")
        log.append(f"🛠 Mode: {mode}")

        # Step 1 — init git if needed
        if not os.path.exists(".git"):
            log.append("🟡 No .git found → initializing repository...")
            run(["git", "init"])
        else:
            log.append("🟢 Git repo detected.")

        # Step 2 — add remote if needed
        remotes = run(["git", "remote"]).stdout.strip().split("\n")
        if "origin" not in remotes:
            log.append(f"🟡 Adding origin → {REPO_URL}")
            run(["git", "remote", "add", "origin", REPO_URL])
        else:
            log.append("🟢 Remote 'origin' exists.")

        # ---- MODE HANDLING ----

        if mode.lower() == "pull":
            log.append("🔄 Running normal git pull...")
            result = run(["git", "pull"])

        elif mode.lower() == "reset":
            log.append("♻️ Running hard reset to origin/main...")
            result = run(["git", "fetch", "origin"])
            log.append(result.stdout)
            result = run(["git", "reset", "--hard", f"origin/{BRANCH}"])

        elif mode.lower() == "force":
            log.append("🚨 FORCE MODE: Full fetch + hard reset + pull")
            result = run(["git", "fetch", "--all"])
            log.append(result.stdout)
            result = run(["git", "reset", "--hard", f"origin/{BRANCH}"])
            log.append(result.stdout)
            result = run(["git", "pull"])

        else:
            return await ctx.error(
                "❌ Invalid mode.\nUse: `qupdate`, `qupdate reset`, or `qupdate force`."
            )

        log.append(result.stdout)
        log.append("✅ Update complete!")

        final_output = "\n".join(log)

        if len(final_output) > 1800:
            import io
            await ctx.send(file=discord.File(io.BytesIO(final_output.encode()), filename="qupdate_log.txt"))
        else:
            await ctx.success(f"```py\n{final_output}```")


    @command_history.command(name="for")
    async def command_history_for(self, ctx, days: T.Optional[int] = 7, *, command: str):
        """Command history for a command."""
        days = max(1, min(int(days or 7), 3650))
        query = """SELECT guild_id,
                          SUM(CASE WHEN failed THEN 0 ELSE 1 END) AS success,
                          SUM(CASE WHEN failed THEN 1 ELSE 0 END) AS failed,
                          COUNT(*) AS total
                   FROM commands
                   WHERE cmd = $1 AND used_at >= datetime('now', $2)
                   GROUP BY guild_id
                   ORDER BY total DESC
                   LIMIT 30;"""
        await tabulate_query(ctx, query, command, f'-{days} days')

    @command_history.command(name="guild", aliases=["server"])
    async def command_history_guild(self, ctx, guild_id: int):
        """Command history for a guild."""
        query = """SELECT
                        CASE failed
                            WHEN TRUE THEN cmd || ' [!]'
                            ELSE cmd
                        END AS "cmd",
                        channel_id,
                        user_id,
                        used_at
                   FROM commands
                   WHERE guild_id=$1
                   ORDER BY used_at DESC
                   LIMIT 15;
                """
        await tabulate_query(ctx, query, guild_id)

    @command_history.command(name="user", aliases=["member"])
    async def command_history_user(self, ctx, user_id: int):
        """Command history for a user."""
        query = """SELECT
                        CASE failed
                            WHEN TRUE THEN cmd || ' [!]'
                            ELSE cmd
                        END AS "cmd",
                        guild_id,
                        used_at
                   FROM commands
                   WHERE user_id=$1
                   ORDER BY used_at DESC
                   LIMIT 20;
                """
        await tabulate_query(ctx, query, user_id)

    @command_history.command(name="cog")
    async def command_history_cog(self, ctx, days: T.Optional[int] = 7, *, cog: str = None):
        """Command history for a cog or grouped by a cog."""
        days = max(1, min(int(days or 7), 3650))
        interval = f'-{days} days'
        if cog is not None:
            cog_name = cog
            cog = self.bot.get_cog(cog_name)
            if cog is None:
                return await ctx.send(f"Unknown cog: {cog_name}")

            command_names = [c.qualified_name for c in cog.walk_commands()]
            if not command_names:
                return await ctx.send("This cog has no registered commands.")
            placeholders = ", ".join(f'${i}' for i in range(1, len(command_names) + 1))
            query = f"""SELECT cmd,
                              SUM(CASE WHEN failed THEN 0 ELSE 1 END) AS success,
                              SUM(CASE WHEN failed THEN 1 ELSE 0 END) AS failed,
                              COUNT(*) AS total
                       FROM commands
                       WHERE cmd IN ({placeholders})
                         AND used_at >= datetime('now', ${len(command_names) + 1})
                       GROUP BY cmd
                       ORDER BY total DESC
                       LIMIT 30;"""
            return await tabulate_query(ctx, query, *command_names, interval)


    @commands.command(name="listservers", hidden=True)
    async def listservers(self, ctx: Context):
        """List servers the bot is currently connected to."""
        rows = [f"{index}. {guild.name} — `{guild.id}` ({guild.member_count or 0} members)"
                for index, guild in enumerate(sorted(self.bot.guilds, key=lambda g: g.name.lower()), 1)]
        content = "\n".join(rows) or "The bot is not in any servers."
        if len(content) > 1800:
            import io
            return await ctx.send(file=discord.File(io.BytesIO(content.encode()), filename="doraemon_servers.txt"))
        await ctx.send(f"**Connected servers: {len(self.bot.guilds)}**\n{content}")

    @commands.command(name="leaveserver", hidden=True)
    async def leaveserver(self, ctx: Context, server_id: int):
        """Leave a server by its exact Discord server ID."""
        guild = self.bot.get_guild(server_id)
        if guild is None:
            return await ctx.error("I am not currently in a server with that ID.")
        await ctx.send(f"Confirm leaving **{discord.utils.escape_markdown(guild.name)}** (`{guild.id}`) by replying `confirm` within 30 seconds.")
        def check(message):
            return message.author.id == ctx.author.id and message.channel.id == ctx.channel.id and message.content.strip().lower() == "confirm"
        try:
            await self.bot.wait_for("message", check=check, timeout=30)
        except asyncio.TimeoutError:
            return await ctx.send("Cancelled; no server was left.")
        await guild.leave()
        await ctx.success(f"Left server `{server_id}`.")

    @commands.command(name="rempremium", hidden=True)
    async def rempremium(self, ctx: Context, target_type: str, target_id: int):
        """Remove premium from a user or server. Usage: rempremium user|server ID."""
        target_type = target_type.lower()
        if target_type in {"server", "guild"}:
            from models import Guild
            record = await Guild.get_or_none(guild_id=target_id)
            if record is None:
                return await ctx.error("No saved server record exists for that ID.")
            record.is_premium = False
            record.made_premium_by = None
            record.premium_end_time = None
            record.premium_notified = False
            await record.save(update_fields=["is_premium", "made_premium_by", "premium_end_time", "premium_notified"])
            return await ctx.success(f"Removed premium from server `{target_id}`.")
        if target_type == "user":
            record = await User.get_or_none(user_id=target_id)
            if record is None:
                return await ctx.error("No saved user record exists for that ID.")
            record.is_premium = False
            record.premium_expire_time = None
            record.premium_notified = False
            record.made_premium = []
            await record.save(update_fields=["is_premium", "premium_expire_time", "premium_notified", "made_premium"])
            return await ctx.success(f"Removed user premium from `{target_id}`.")
        await ctx.error("Choose `user` or `server`: `rempremium user 123456789`.")
