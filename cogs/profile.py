"""Hồ sơ & thống kê & lịch sử người chơi."""
from __future__ import annotations

import logging
from typing import Optional

import discord
from discord.ext import commands

import config
from database.manager import DatabaseError
from ui import embeds

log = logging.getLogger("goddess.profile")


class ProfileCog(commands.Cog, name="ProfileCog"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _target(self, ctx: commands.Context, member: Optional[discord.abc.User]):
        return member or ctx.author

    async def send_profile(self, ctx: commands.Context, member: Optional[discord.abc.User] = None) -> None:
        user = await self._target(ctx, member)
        try:
            rec = await self.bot.db.get_player(user.id)
            if rec is None:
                await ctx.reply(f"**{user.display_name}** chưa chơi lần nào. Gõ `{config.PREFIX}goddess start`!", mention_author=False)
                return
            rank = await self.bot.db.get_rank(user.id)
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return
        await ctx.reply(embed=embeds.profile_embed(user.display_name, rec, rank), mention_author=False)

    async def send_stats(self, ctx: commands.Context, member: Optional[discord.abc.User] = None) -> None:
        user = await self._target(ctx, member)
        try:
            rec = await self.bot.db.get_player(user.id)
            if rec is None:
                await ctx.reply(f"**{user.display_name}** chưa có dữ liệu.", mention_author=False)
                return
            st = await self.bot.db.stats(user.id)
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return
        await ctx.reply(embed=embeds.stats_embed(user.display_name, rec, st), mention_author=False)

    async def send_history(self, ctx: commands.Context, member: Optional[discord.abc.User] = None) -> None:
        user = await self._target(ctx, member)
        try:
            rows = await self.bot.db.history(user.id, config.HISTORY_SIZE)
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return
        await ctx.reply(embed=embeds.history_embed(user.display_name, rows), mention_author=False)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ProfileCog(bot))
