"""GODDESS — Femme Soule: điểm khởi chạy bot."""
from __future__ import annotations

import asyncio
import logging
import sys

import discord
from discord.ext import commands

import config
from core.manager import GameManager
from database.manager import Database

log = logging.getLogger("goddess")
EXTENSIONS = ["cogs.goddess", "cogs.profile", "cogs.leaderboard"]


def get_prefix(bot: commands.Bot, message: discord.Message) -> str:
    """Prefix không phân biệt hoa/thường: 'M!', 'm!' đều được; trả đúng chuỗi người dùng gõ."""
    prefix = config.PREFIX
    content = message.content or ""
    if content[: len(prefix)].lower() == prefix.lower():
        return content[: len(prefix)]
    return prefix


class GoddessBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True            # bắt buộc cho prefix command
        intents.members = config.ENABLE_MEMBERS_INTENT
        super().__init__(command_prefix=get_prefix, intents=intents, case_insensitive=True,
                         help_command=None, allowed_mentions=discord.AllowedMentions.none())
        self.db = Database(config.DB_PATH)
        self.games = GameManager(self.db)

    async def setup_hook(self) -> None:
        await self.db.connect()
        purged = await self.games.cleanup_stale()
        if purged:
            log.info("Đã dọn %d trận treo quá %dh.", purged, config.STALE_BATTLE_HOURS)
        for ext in EXTENSIONS:
            await self.load_extension(ext)
        log.info("Đã nạp %d extension.", len(EXTENSIONS))

    async def on_ready(self) -> None:
        log.info("Đăng nhập: %s (id=%s) | prefix: %s", self.user, getattr(self.user, "id", "?"), config.PREFIX)
        await self.change_presence(activity=discord.Game(name=f"{config.PREFIX}goddess help"))

    async def close(self) -> None:
        await self.db.close()
        await super().close()

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        error = getattr(error, "original", error)
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.NoPrivateMessage):
            msg = "Lệnh này chỉ dùng trong server."
        elif isinstance(error, (commands.BadArgument, commands.MissingRequiredArgument)):
            msg = f"Sai cú pháp. Gõ `{config.PREFIX}goddess help` để xem hướng dẫn."
        elif isinstance(error, commands.CommandOnCooldown):
            msg = f"Từ từ thôi, thử lại sau {error.retry_after:.1f}s."
        elif isinstance(error, commands.CheckFailure):
            msg = "Bạn không có quyền dùng lệnh này."
        else:
            log.exception("Lỗi lệnh %s", getattr(ctx.command, "qualified_name", "?"), exc_info=error)
            msg = "❌ Có lỗi xảy ra, đã ghi log."
        try:
            await ctx.reply(msg, mention_author=False)
        except discord.HTTPException:
            pass


def main() -> None:
    logging.basicConfig(level=getattr(logging, config.LOG_LEVEL, logging.INFO),
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    if not config.TOKEN:
        log.error("Thiếu DISCORD_TOKEN. Tạo file .env (xem .env.example) hoặc đặt biến môi trường.")
        sys.exit(1)
    bot = GoddessBot()
    try:
        bot.run(config.TOKEN, log_handler=None)
    except discord.LoginFailure:
        log.error("Token không hợp lệ.")
        sys.exit(1)
    except discord.PrivilegedIntentsRequired:
        log.error("Chưa bật Message Content Intent (và Server Members Intent nếu ENABLE_MEMBERS_INTENT=1) trong Developer Portal.")
        sys.exit(1)


if __name__ == "__main__":
    main()
