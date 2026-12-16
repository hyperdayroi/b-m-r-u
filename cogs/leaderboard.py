"""Bảng xếp hạng."""
from __future__ import annotations

import logging

import discord
from discord.ext import commands

import config
from database.manager import DatabaseError
from ui import embeds

log = logging.getLogger("goddess.leaderboard")


class LeaderboardCog(commands.Cog, name="LeaderboardCog"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_leaderboard(self, ctx: commands.Context) -> None:
        try:
            rows = await self.bot.db.leaderboard(config.LEADERBOARD_SIZE)
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return
        names = {}
        for r in rows:
            member = ctx.guild.get_member(r.user_id) if ctx.guild else None
            user = member or self.bot.get_user(r.user_id)
            if user is not None:
                names[r.user_id] = discord.utils.escape_markdown(user.display_name)
        await ctx.reply(embed=embeds.leaderboard_embed(rows, names), mention_author=False)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LeaderboardCog(bot))
