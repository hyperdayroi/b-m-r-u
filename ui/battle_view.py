"""BattleView: toàn bộ nút/tương tác của trận đấu (mọi nút đều có callback thật).

An toàn tương tác:
  * interaction_check: chỉ chủ trận mới bấm được.
  * defer() ngay lập tức rồi mới xử lý -> không dính timeout 3 giây.
  * session.lock tuần tự hóa các lần bấm; bấm trùng/quá nhanh bị Battle từ chối (InvalidAction).
  * Lỗi không mong muốn được log và báo ephemeral, không làm crash bot.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

import discord

import config
from core import card_engine
from core.card_engine import CardResult
from core.manager import GameManager, Session
from core.types import PLAYER, InvalidAction, Phase, Result
from ui import embeds

log = logging.getLogger("goddess.view")


class BattleView(discord.ui.View):
    def __init__(self, games: GameManager, session: Session) -> None:
        super().__init__(timeout=config.VIEW_TIMEOUT)
        self.games = games
        self.session = session
        self.mode = "normal"          # "normal" | "check" (đang chọn ly để Check)
        session.view = self
        self._build()

    @property
    def battle(self):
        return self.session.battle

    # ------------------------------------------------------------------ #
    # Dựng nút theo trạng thái
    # ------------------------------------------------------------------ #
    def _add(self, label: str, style: discord.ButtonStyle, row: int, fn: Callable[[], Optional[CardResult]],
             emoji: Optional[str] = None, disabled: bool = False) -> None:
        btn = discord.ui.Button(label=label, style=style, emoji=emoji, row=row, disabled=disabled)

        async def callback(interaction: discord.Interaction, _fn=fn) -> None:
            await self._dispatch(interaction, _fn)

        btn.callback = callback
        self.add_item(btn)

    def _build(self) -> None:
        self.clear_items()
        b = self.battle
        if b.phase == Phase.FINISHED:
            label = {Result.WIN: "Đã thắng", Result.LOSE: "Đã thua"}.get(b.result, "Đã đầu hàng")
            self._add(label, discord.ButtonStyle.secondary, 0, lambda: None, disabled=True)
            return

        if self.mode == "check":
            for i in range(len(b.vials)):
                if i not in b.known[PLAYER]:
                    self._add(f"Ly {i + 1}", discord.ButtonStyle.primary, 0, lambda i=i: self._do_check(i), "🔍")
            self._add("Hủy", discord.ButtonStyle.danger, 0, lambda: None)
            return

        if b.phase == Phase.ARRANGE:
            self._add("Chốt Ly (Lock In)", discord.ButtonStyle.success, 0, b.lock_in, "🔒")
            rule = b.rule_obj
            blocked = b.changes_left <= 0 or (rule is not None and rule.blocks_change)
            self._add(f"Đổi Ly ({b.changes_left})", discord.ButtonStyle.primary, 0, b.change_vials, "🔄", disabled=blocked)
        elif b.phase == Phase.CHOOSE:
            self._add("Bắt Đầu Hành Động", discord.ButtonStyle.success, 0, b.start_action, "🍶")
        elif b.phase == Phase.DRINK:
            for i in range(len(b.vials)):
                self._add(f"Uống Ly {i + 1}", discord.ButtonStyle.danger, 0, lambda i=i: b.drink(i), "🥂")

        if b.phase in (Phase.ARRANGE, Phase.CHOOSE):
            for inst in [i for i in b.hands[PLAYER] if not i.consumed][: config.HAND_MAX]:
                card = card_engine.CARDS[inst.card_id]
                ok, _ = card_engine.can_use(b, PLAYER, inst)
                if card.needs_target:
                    fn = self._open_check
                else:
                    fn = lambda uid=inst.uid: b.use_card(uid)
                self._add(card.name, discord.ButtonStyle.secondary, 1, fn, card.emoji, disabled=not ok)

    # --- handler đặc biệt cho Check (chọn ly mục tiêu) ---
    def _open_check(self) -> None:
        self.mode = "check"

    def _do_check(self, target: int) -> CardResult:
        inst = next((i for i in self.battle.hands[PLAYER] if i.card_id == "check" and not i.consumed), None)
        if inst is None:
            raise InvalidAction("Bạn không còn thẻ Check.")
        return self.battle.use_card(inst.uid, target)

    # ------------------------------------------------------------------ #
    # Điều phối tương tác
    # ------------------------------------------------------------------ #
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.session.battle.user_id:
            try:
                await interaction.response.send_message("🚫 Đây không phải trận của bạn!", ephemeral=True)
            except discord.HTTPException:
                pass
            return False
        return True

    async def _ephemeral(self, interaction: discord.Interaction, text: str) -> None:
        try:
            await interaction.followup.send(text, ephemeral=True)
        except discord.HTTPException:
            log.warning("Không gửi được thông báo ephemeral.")

    async def _dispatch(self, interaction: discord.Interaction, fn: Callable[[], Optional[CardResult]]) -> None:
        try:
            await interaction.response.defer()     # ack ngay: tránh "Ứng dụng đã không phản hồi kịp thời"
        except discord.NotFound:
            return                                  # interaction đã hết hạn
        except discord.HTTPException:
            log.warning("defer thất bại", exc_info=True)
            return

        async with self.session.lock:
            if self.session.closed:
                await self._ephemeral(interaction, "⌛ Trận này đã kết thúc hoặc hết hạn. Gõ `M!goddess start`.")
                return
            self.mode = "normal"
            private: Optional[str] = None
            try:
                res = fn()
                if isinstance(res, CardResult):
                    private = res.private
            except InvalidAction as e:
                self._build()
                await self._ephemeral(interaction, f"⚠️ {e}")
                return
            except Exception:
                log.exception("Lỗi khi xử lý hành động")
                await self._ephemeral(interaction, "❌ Có lỗi nội bộ, hãy thử lại.")
                return

            outcome = None
            if self.battle.finished:
                outcome = await self.games.finish(self.session)
            else:
                await self.games.save(self.session)
            await self._render(interaction, outcome)
            if private:
                await self._ephemeral(interaction, private)
            if self.battle.finished:
                self.stop()

    async def _render(self, interaction: Optional[discord.Interaction], outcome) -> None:
        self._build()
        b = self.battle
        if b.finished:
            embed, files = embeds.result_embed(b, outcome, self.session.player_name)
        else:
            embed, files = embeds.battle_embed(b, self.session.player_name)
        try:
            if interaction is not None:
                await interaction.edit_original_response(embed=embed, view=self, attachments=files)
            else:
                await self.session.message.edit(embed=embed, view=self, attachments=files)
        except discord.NotFound:
            log.warning("Tin nhắn trận đấu đã bị xóa; trận vẫn được lưu để resume.")
            if not b.finished:
                self.games.release(self.session)
        except discord.HTTPException:
            log.exception("Không cập nhật được tin nhắn trận đấu")

    async def finish_externally(self, outcome) -> None:
        """Dùng cho `M!goddess surrender`: cập nhật tin nhắn trận ở kênh."""
        if self.session.message is None:
            return
        await self._render(None, outcome)
        self.stop()

    async def on_timeout(self) -> None:
        if self.session.closed:
            return
        self.games.release(self.session)           # giữ trận trong DB để resume
        for item in self.children:
            item.disabled = True
        msg = self.session.message
        if msg is not None:
            try:
                await msg.edit(content="⌛ Hết thời gian chờ. Gõ `M!goddess start` để tiếp tục trận.", view=self)
            except discord.HTTPException:
                pass

    async def on_error(self, interaction: discord.Interaction, error: Exception, item) -> None:
        log.exception("Lỗi view", exc_info=error)
        try:
            if interaction.response.is_done():
                await interaction.followup.send("❌ Có lỗi nội bộ.", ephemeral=True)
            else:
                await interaction.response.send_message("❌ Có lỗi nội bộ.", ephemeral=True)
        except discord.HTTPException:
            pass
