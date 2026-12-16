"""Nhóm lệnh `M!goddess ...` (prefix không phân biệt hoa/thường)."""
from __future__ import annotations

import logging
from typing import Optional

import discord
from discord.ext import commands

import config
from core.manager import AlreadyInBattle
from database.manager import DatabaseError
from ui import embeds
from ui.battle_view import BattleView

log = logging.getLogger("goddess.cog")


class GoddessCog(commands.Cog, name="GoddessCog"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @property
    def games(self):
        return self.bot.games

    # ------------------------------------------------------------------ #
    @commands.group(name="goddess", aliases=["gd", "femme"], invoke_without_command=True, case_insensitive=True)
    @commands.guild_only()
    async def goddess(self, ctx: commands.Context) -> None:
        await ctx.reply(embed=embeds.help_embed(config.PREFIX), mention_author=False)

    @goddess.command(name="help", aliases=["huongdan"])
    async def goddess_help(self, ctx: commands.Context) -> None:
        await ctx.reply(embed=embeds.help_embed(config.PREFIX), mention_author=False)

    @goddess.command(name="start", aliases=["play", "s", "batdau"])
    async def goddess_start(self, ctx: commands.Context) -> None:
        try:
            session, resumed = await self.games.start(
                ctx.author.id, ctx.guild.id if ctx.guild else None, ctx.channel.id, ctx.author.display_name)
        except AlreadyInBattle as e:
            msg = e.session.message
            link = f" tại {msg.jump_url}" if msg is not None else ""
            await ctx.reply(f"⚠️ Bạn đang có một trận chưa xong{link}. Hoàn thành nó hoặc dùng "
                            f"`{config.PREFIX}goddess surrender` để bỏ cuộc.", mention_author=False)
            return
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return

        view = BattleView(self.games, session)
        embed, files = embeds.battle_embed(session.battle, session.player_name)
        try:
            session.message = await ctx.send(
                content=f"{ctx.author.mention} " + ("♻️ Đã khôi phục trận đang dở của bạn!" if resumed else ""),
                embed=embed, view=view, files=files,
                allowed_mentions=discord.AllowedMentions(users=[ctx.author]))
        except discord.HTTPException:
            log.exception("Không gửi được tin nhắn trận đấu")
            self.games.release(session)      # trận vẫn nằm trong DB, resume được
            await ctx.reply("❌ Không gửi được bảng trận đấu (thiếu quyền Embed Links / Attach Files?).", mention_author=False)
            return
        await self.games.save(session)       # lưu message_id

    @goddess.command(name="surrender", aliases=["giveup", "quit", "dauhang"])
    async def goddess_surrender(self, ctx: commands.Context) -> None:
        user_id = ctx.author.id
        session = self.games.get(user_id)
        try:
            if session is not None:
                async with session.lock:
                    if session.closed:
                        await ctx.reply("Bạn không có trận nào đang chơi.", mention_author=False)
                        return
                    session.battle.surrender()
                    outcome = await self.games.finish(session)
                    if session.view is not None:
                        await session.view.finish_externally(outcome)
                    battle = session.battle
            else:
                res = await self.games.surrender_saved(user_id)
                if res is None:
                    await ctx.reply("Bạn không có trận nào đang chơi.", mention_author=False)
                    return
                battle, outcome = res
        except DatabaseError:
            await ctx.reply("❌ Lỗi database, thử lại sau.", mention_author=False)
            return
        embed, files = embeds.result_embed(battle, outcome, ctx.author.display_name)
        await ctx.reply(embed=embed, files=files, mention_author=False)

    # --- các lệnh dưới đây ủy quyền cho cog tương ứng ---
    def _cog(self, name: str):
        return self.bot.get_cog(name)

    @goddess.command(name="profile", aliases=["p", "me", "hoso"])
    async def goddess_profile(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        await self._cog("ProfileCog").send_profile(ctx, member)

    @goddess.command(name="stats", aliases=["stat", "thongke"])
    async def goddess_stats(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        await self._cog("ProfileCog").send_stats(ctx, member)

    @goddess.command(name="history", aliases=["hist", "lichsu"])
    async def goddess_history(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        await self._cog("ProfileCog").send_history(ctx, member)

    @goddess.command(name="leaderboard", aliases=["lb", "top", "bxh"])
    async def goddess_leaderboard(self, ctx: commands.Context) -> None:
        await self._cog("LeaderboardCog").send_leaderboard(ctx)

    # ------------------------------------------------------------------ #
    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        """Người chơi rời server -> hủy trận (không phạt level). Cần ENABLE_MEMBERS_INTENT=1."""
        session = self.games.get(member.id)
        if session is not None and session.guild_id == member.guild.id:
            if session.view is not None:
                session.view.stop()
            await self.games.abandon(member.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GoddessCog(bot))
