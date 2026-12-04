from __future__ import annotations

import discord
from discord.ext import commands


class EmojiGallery(commands.Cog):
    """Post the server's uploaded custom emojis as actual Discord emoji mentions."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(
        name="emoji_gallery",
        description="Show uploaded server emojis one by one as real Discord emojis.",
    )
    @commands.guild_only()
    @commands.has_guild_permissions(manage_guild=True)
    async def emoji_gallery(self, ctx: commands.Context):
        guild = ctx.guild
        if guild is None:
            return await ctx.reply("This command can only be used in a server.", mention_author=False)

        emojis = sorted(guild.emojis, key=lambda emoji: emoji.name.casefold())
        if not emojis:
            return await ctx.reply(
                "No custom emojis are uploaded in this server yet. Upload the GIF/PNG files as server emojis first.",
                mention_author=False,
            )

        await ctx.reply(
            f"Showing **{len(emojis)}** uploaded server emoji(s) below. These are real Discord emojis, not image attachments.",
            mention_author=False,
        )

        sent = 0
        failed = 0
        for emoji in emojis:
            # str(emoji) returns <:name:id> or <a:name:id> for animated emojis.
            # Discord renders the mention inline as the actual server emoji.
            try:
                await ctx.send(
                    f"`:{emoji.name}:`  {emoji}",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                sent += 1
            except (discord.Forbidden, discord.HTTPException):
                failed += 1

        summary = f"Done: **{sent}/{len(emojis)}** emoji(s) displayed."
        if failed:
            summary += f" Could not send **{failed}** emoji(s)."
        await ctx.send(summary, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot):
    await bot.add_cog(EmojiGallery(bot))
