from __future__ import annotations

import asyncio
import io
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Callable, Generic, Optional, TypeVar, Union

import aiohttp
import discord
from discord.ext import commands

import config as cfg
import utils

BotT = TypeVar("BotT", bound=commands.Bot)


__all__ = ("Context",)


class Context(commands.Context["commands.Bot"], Generic[BotT]):
    if TYPE_CHECKING:
        from .Bot import DORAEMON

    bot: DORAEMON

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

    @property
    def db(self):
        return self.bot.db

    @property
    def session(self) -> aiohttp.ClientSession:
        return self.bot.session

    @property
    def guild_color(self):
        return self.bot.cache.guild_color(self.guild.id)

    @property
    def config(self) -> cfg:
        return self.bot.config

    @property
    async def banlog_channel(self):
        from models import BanLog

        record = await BanLog.get_or_none(guild_id=self.guild.id)
        if record:
            return record.channel

    @discord.utils.cached_property
    def replied_reference(self) -> Optional[discord.MessageReference]:
        ref = self.message.reference
        if ref and isinstance(ref.resolved, discord.Message):
            return ref.resolved.to_reference()
        return None

    async def prompt(self, message: str, title: Optional[str] = None, delete_after=True):
        """
        An interactive reaction confirmation dialog.
        """

        embed = discord.Embed(description=message, color=self.bot.color)
        if title is not None:
            embed.title = title

        view = utils.Prompt(self.author.id)
        msg: Optional[discord.Message] = await self.send(embed=embed, view=view)
        await view.wait()

        try:
            if delete_after and msg is not None:
                await msg.delete(delay=0)
        finally:
            return view.value

    def _apply_guild_branding(self, embed: discord.Embed) -> discord.Embed:
        """Apply this server's saved branding to every embed sent through Context.send."""
        if self.guild is None or not isinstance(embed, discord.Embed):
            return embed

        branding = getattr(self.bot, "guild_branding", {}).get(str(self.guild.id), {})
        bot_user = self.bot.user
        avatar_url = branding.get("avatar")
        banner_url = branding.get("banner")
        bio = branding.get("bio")

        # Apply the server's selected embed colour and footer from the live guild cache.
        try:
            embed.color = self.guild_color
        except (AttributeError, KeyError, TypeError):
            pass
        try:
            footer = self.bot.cache.guild_footer(self.guild.id)
            if footer is not None:
                footer = None if str(footer).strip().lower() == "none" else str(footer)
                icon_url = embed.footer.icon_url
                embed.set_footer(text=footer, icon_url=icon_url or discord.utils.MISSING)
        except (AttributeError, KeyError, TypeError):
            pass

        # Keep an embed's own author text/link, but use the customized server avatar.
        if avatar_url:
            author_name = embed.author.name or (bot_user.display_name if bot_user else "DORAEMON")
            author_url = embed.author.url or discord.utils.MISSING
            embed.set_author(name=author_name, url=author_url, icon_url=avatar_url)
            if not embed.thumbnail.url:
                embed.set_thumbnail(url=avatar_url)

        # Do not replace an embed's content image; use the server banner when no image exists.
        if banner_url and not embed.image.url:
            embed.set_image(url=banner_url)

        if bio and bio not in (embed.description or ""):
            embed.description = f"> {bio}\n\n{embed.description or ''}".strip()
        return embed

    async def send(self, content: Any = None, **kwargs: Any) -> Optional[discord.Message]:
        """Send messages with server branding applied to all embeds from prefix commands."""
        embed = kwargs.get("embed")
        if isinstance(embed, discord.Embed):
            kwargs["embed"] = self._apply_guild_branding(embed)
        embeds = kwargs.get("embeds")
        if embeds:
            kwargs["embeds"] = [self._apply_guild_branding(item) for item in embeds]
        return await super().send(content, **kwargs)

    def _branded_embed(self, title: str, message: str, color: discord.Colour, marker: str) -> discord.Embed:
        """Build a consistent DORAEMON-styled reply without changing command logic."""
        embed = discord.Embed(
            title=f"{marker}  {title}",
            description=message,
            color=color,
            timestamp=discord.utils.utcnow(),
        )
        bot_user = self.bot.user
        branding = getattr(self.bot, "guild_branding", {}).get(str(self.guild.id), {}) if self.guild else {}
        avatar_url = branding.get("avatar") or (bot_user.display_avatar.url if bot_user else None)
        if bot_user:
            embed.set_author(name=f"{bot_user.display_name} • PUBG MOBILE / BGMI", icon_url=avatar_url)
            if avatar_url:
                embed.set_thumbnail(url=avatar_url)
        bio = branding.get("bio")
        if bio:
            embed.description = f"> {bio}\\n\\n{message}"
        banner_url = branding.get("banner")
        if banner_url:
            embed.set_image(url=banner_url)
        footer = "DORAEMON • XT ESPORTS"
        if self.guild is not None:
            try:
                footer = self.bot.cache.guild_footer(self.guild.id) or footer
            except (AttributeError, KeyError):
                pass
        if str(footer).strip().lower() == "none":
            footer = None
        embed.set_footer(text=footer)
        return embed

    async def reply(self, content: Any = None, **kwargs: Any) -> Optional[discord.Message]:
        """Use branded embeds for ordinary text replies from prefix commands."""
        if (isinstance(content, str) and content and "embed" not in kwargs
                and "file" not in kwargs and len(content) <= 4096):
            embed = self._branded_embed("DORAEMON", content, self.guild_color if self.guild else self.bot.color, "✨")
            content = None
            kwargs["embed"] = embed
            if self.interaction is not None:
                return await self.send(content, **kwargs)
            return await super().reply(content, **kwargs)
        if self.interaction is not None:
            return await self.send(content, **kwargs)
        return await super().reply(content, **kwargs)

    async def error(self, message: str, delete_after: bool = None, **kwargs: Any) -> Optional[discord.Message]:
        with suppress(discord.HTTPException):
            msg: Optional[discord.Message] = await self.reply(
                embed=self._branded_embed("Action Required", message, discord.Color.from_rgb(220, 53, 69), "<a:error:1569904671450075146>"),
                delete_after=delete_after,
                **kwargs,
            )
            try:
                await self.bot.wait_for("message_delete", check=lambda m: m.id == self.message.id, timeout=30)
            except asyncio.TimeoutError:
                pass
            else:
                if msg is not None:
                    await msg.delete(delay=0)
            finally:
                return msg

        return None

    async def safe_delete(self, msg: discord.Message, sleep_for: Union[int, float] = 0) -> None:
        if sleep_for:
            await asyncio.sleep(sleep_for)

        await msg.delete(delay=0)

    async def success(
        self, message: str, delete_after: Union[int, float] = None, **kwargs: Any
    ) -> Optional[discord.Message]:
        with suppress(discord.HTTPException):
            return await self.reply(
                embed=self._branded_embed("<a:approved:1569900594011836506> Successfully Completed", f"{utils.check}  {message}", discord.Color.from_rgb(35, 190, 115), "✨"),
                delete_after=delete_after,
                **kwargs,
            )
        return None

    async def simple(
        self, message: str, delete_after: Union[int, float] = None, **kwargs: Any
    ) -> Optional[discord.Message]:
        with suppress(discord.HTTPException):
            image = kwargs.pop("image", None)
            footer = kwargs.pop("footer", None)

            embed = self._branded_embed("DORAEMON Update", message, self.bot.color, "💠")
            if image:
                embed.set_image(url=image)
            if footer:
                embed.set_footer(text=f"{footer} • DORAEMON")

            return await self.reply(
                embed=embed,
                delete_after=delete_after,
                **kwargs,
            )
        return None

    async def is_premium_guild(self) -> bool:
        from models import Guild

        with suppress(AttributeError):
            return (await Guild.get(guild_id=self.guild.id)).is_premium

        return False

    async def send_file(
        self,
        content: str,
        *,
        name: str = "Message.txt",
        escape_mentions: bool = True,
        **kwargs: Any,
    ) -> Optional[discord.Message]:
        """sends the file containg content"""
        if escape_mentions:
            content = discord.utils.escape_mentions(content)

        fp = io.BytesIO(content.encode())
        kwargs.pop("file", None)

        return await self.send(file=discord.File(fp, filename=name), **kwargs)

    async def maybe_delete(self, message: Optional[discord.Message] = None):
        if message is not None:
            await message.delete(delay=0)

    async def send(self, content: Any = None, **kwargs: Any) -> Optional[discord.Message]:
        if not (_perms := self.channel.permissions_for(self.me)).send_messages:
            try:
                await self.author.send(
                    "I can't send any messages in that channel. \nPlease give me sufficient permissions to do so.",
                    view=self.get_dm_view(f"Sent from #{self.channel.name} in {self.guild.name}"),
                )
            except discord.Forbidden:
                pass
            return None

        require_embed_perms = kwargs.pop("embed_perms", False)
        if require_embed_perms and not _perms.embed_links:
            kwargs = {}
            content = (
                "Oops! I need **Embed Links** permission to work properly. \n"
                "Please tell a server admin to grant me that permission."
            )
        if isinstance(content, discord.Embed):
            kwargs["embed"] = content
            content = None
        if isinstance(content, discord.File):
            kwargs["file"] = content
            content = None

        # Render ordinary prefix-command text replies as branded embeds by default.
        # Explicit embeds, files, and oversized messages retain their original format.
        if (isinstance(content, str) and content and "embed" not in kwargs
                and "file" not in kwargs and len(content) <= 4096):
            message_text = content
            content = None
            kwargs["embed"] = self._branded_embed("DORAEMON", message_text, self.guild_color if self.guild else self.bot.color, "✨")

        return await super().send(content, **kwargs)

    async def wait_and_purge(
        self,
        channel: Union[discord.TextChannel, discord.Thread],
        *,
        limit: int = 100,
        wait_for: Union[int, float] = 10,
        check: Callable = lambda m: True,
    ):
        await asyncio.sleep(wait_for)

        with suppress(discord.HTTPException):
            await channel.purge(limit=limit, check=check)

    async def premium_mango(self, msg: str = "This feature requires DORAEMON Premium <a:emoji_72:1567962754344558724> .") -> Optional[discord.Message]:
        from cogs.premium.views import LegacyView

        _view = LegacyView(msg)
        return await self.send(embed=_view.legacy_embed, view=_view, embed_perms=True)

    @staticmethod
    def get_dm_view(msg: str) -> discord.ui.View:
        from .views import DoraemonDMView

        return DoraemonDMView(label=msg)
