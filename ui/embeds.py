"""Dựng Embed cho trận đấu, kết quả, profile, bảng xếp hạng... (chỉ hiển thị, không chứa luật game)."""
from __future__ import annotations

import math
from datetime import datetime
from typing import List, Optional, Tuple

import discord

import config
from core import card_engine
from core.ai_engine import get_style
from core.image_manager import ImageAsset, ImageManager
from core.level_system import LevelOutcome
from core.types import BOSS, PLAYER, Phase, Result

images = ImageManager()


def bar(value: int, maximum: int, fill: str, length: int = 10) -> str:
    ratio = 0.0 if maximum <= 0 else max(0.0, min(1.0, value / maximum))
    n = math.ceil(ratio * length) if value > 0 else 0
    return fill * n + "⬜" * (length - n)


def _clip(text: str, limit: int = 1000) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _attach_image(embed: discord.Embed, state: str) -> List[discord.File]:
    asset: Optional[ImageAsset] = images.get(state)
    if asset is None:
        if config.SHOW_IMAGE_PLACEHOLDER_HINT:
            embed.set_footer(text=f"🖼️ [Femme Soule — {state}] chưa có ảnh: thêm file vào assets/characters/")
        return []
    if asset.url:
        embed.set_image(url=asset.url)
        return []
    embed.set_image(url=f"attachment://{asset.filename}")
    return [discord.File(asset.path, filename=asset.filename)]


def battle_embed(battle, player_name: str) -> Tuple[discord.Embed, List[discord.File]]:
    b = battle
    s = b.scaling
    embed = discord.Embed(title=f"🍶 DRUNKEN GODDESS REFLUX — Lv.{b.level}", color=0xE74C3C)
    header = (f"**{player_name}** vs **Femme Soule** | Lv.{b.level} | Lượt {b.round} | "
              f"Đổi bộ ly còn: {b.changes_left}\n*\"{b.speech}\"*")
    if b.phase == Phase.ARRANGE:
        phase = "📌 **Giai đoạn Chốt Ly:** Bấm **Chốt Ly (Lock In)** để úp & xáo trộn, hoặc **Đổi Ly (Change)** nếu bộ ly bất lợi."
    elif b.phase == Phase.CHOOSE:
        phase = "🔒 **Đã chốt bộ ly!** Dùng bài (nếu muốn) rồi bấm **Bắt Đầu Hành Động**."
    else:
        phase = "🥂 **Chọn ly để uống!** Mỗi ly có Chaos ẩn."
    embed.description = f"{header}\n\n{phase}"

    # Chỉ số + progress bar (ngưỡng riêng cho từng bên)
    embed.add_field(
        name=f"🧑 {player_name} — Chaos {b.player_chaos}/{s.player_threshold}",
        value=bar(b.player_chaos, s.player_threshold, "🟥"), inline=False)
    boss_cards = len([i for i in b.hands[BOSS] if not i.consumed])
    embed.add_field(
        name=f"👩 Femme Soule — Chaos {b.boss_chaos}/{s.boss_threshold} (Đã uống: {b.boss_drinks} ly | Bài: {boss_cards})",
        value=bar(b.boss_chaos, s.boss_threshold, "🟪"), inline=False)

    # Ly: chỉ lộ giá trị ở giai đoạn Chốt Ly hoặc ly đã Check
    lines = []
    for i in range(len(b.vials)):
        if b.phase == Phase.ARRANGE:
            lines.append(f"**Ly {i + 1}** — 🧪 {b.visible_values()[i]} Chaos")
        elif i in b.known[PLAYER]:
            lines.append(f"**Ly {i + 1}** — 🔍 {b.known[PLAYER][i]} Chaos *(đã soi)*")
        else:
            lines.append(f"**Ly {i + 1}** — ❓ Đã úp (ẩn Chaos)")
    embed.add_field(name=f"🧪 {len(b.vials)} Vial", value="\n".join(lines), inline=False)

    # Bài trên tay
    hand = [i for i in b.hands[PLAYER] if not i.consumed]
    if hand:
        rows = []
        for n, inst in enumerate(hand, 1):
            card = card_engine.CARDS[inst.card_id]
            ok, reason = card_engine.can_use(b, PLAYER, inst)
            state = "✅ Dùng được" if ok else f"🔒 {reason}"
            rows.append(f"{n}. {card.emoji} **{card.name}** [{state}] — {card.description}")
        value = "\n".join(rows)
    else:
        value = "*Hết bài.*"
    embed.add_field(name=f"🃏 Bài Trên Tay ({len(hand)})", value=_clip(value), inline=False)

    # Luật quỷ
    rule = b.rule_obj
    if rule and b.rule:
        embed.add_field(name=f"😈 Luật Quỷ: {rule.name}",
                        value=f"{rule.description}\n*Còn {b.rule['remaining']} lượt.*", inline=False)
    else:
        left = config.RULE_TRIGGER_EVERY - (b.boss_drinks % config.RULE_TRIGGER_EVERY)
        embed.add_field(name="😈 Chưa có luật quỷ",
                        value=f"Có thể kích hoạt 1 luật ngẫu nhiên khi Femme uống đủ {config.RULE_TRIGGER_EVERY} ly (còn {left} ly).",
                        inline=False)

    if b.feed:
        embed.add_field(name="📜 Diễn biến", value=_clip("\n".join(b.feed)), inline=False)
    if b.last_round:
        embed.add_field(name=f"📋 Kết quả lượt {max(1, b.round - 1)}", value=_clip("\n".join(b.last_round)), inline=False)

    files = _attach_image(embed, ImageManager.state_for(b))
    if embed.footer.text is None:
        embed.set_footer(text=f"Femme Soule • Phong cách AI: {get_style(b.level).name}")
    return embed, files


def result_embed(battle, outcome: Optional[LevelOutcome], player_name: str) -> Tuple[discord.Embed, List[discord.File]]:
    b = battle
    s = b.scaling
    if b.result == Result.WIN:
        nl = outcome.new_level if outcome else b.level + 1
        title, color = f"🏆 CHIẾN THẮNG! LÊN LEVEL {nl}!", 0x2ECC71
        why = f"Femme Soule chạm ngưỡng gục (**{b.boss_chaos}/{s.boss_threshold}** Chaos) trong khi bạn vẫn trụ vững (**{b.player_chaos}/{s.player_threshold}**)!"
    elif b.result == Result.LOSE:
        nl = outcome.new_level if outcome else max(1, b.level - 1)
        title, color = f"💀 THẤT BẠI! RỚT XUỐNG LEVEL {nl}", 0xE74C3C
        why = f"Chaos của bạn chạm **{b.player_chaos}/{s.player_threshold}**!"
    else:
        nl = outcome.new_level if outcome else max(1, b.level - 1)
        title, color = f"🏳️ ĐẦU HÀNG — LEVEL {nl}", 0x95A5A6
        why = "Bạn đã bỏ cuộc giữa chừng."
    embed = discord.Embed(title=title, color=color)
    parts = [f"**{player_name}** — {why}", f"\n*\"{b.speech}\"*"]
    if outcome:
        arrow = "📈" if outcome.new_level > outcome.old_level else "📉" if outcome.new_level < outcome.old_level else "➖"
        parts.append(f"\n{arrow} Level: **Lv.{outcome.old_level} → Lv.{outcome.new_level}** | 🏆 Tổng thắng: **{outcome.total_wins}** | "
                     f"⭐ Cao nhất: **Lv.{outcome.best_level}**")
    else:
        parts.append("\n⚠️ Không lưu được kết quả vào database (đã ghi log).")
    parts.append("\nGõ `M!goddess start` để chơi tiếp.")
    embed.description = "\n".join(parts)
    if b.last_round:
        embed.add_field(name="📋 Diễn biến cuối", value=_clip("\n".join(b.last_round)), inline=False)
    files = _attach_image(embed, ImageManager.state_for(b))
    return embed, files


def _ts(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    try:
        return f"<t:{int(datetime.fromisoformat(iso).timestamp())}:R>"
    except ValueError:
        return iso


def profile_embed(name: str, rec, rank: Optional[int]) -> discord.Embed:
    e = discord.Embed(title=f"🍶 Hồ sơ — {name}", color=0x9B59B6)
    e.add_field(name="📈 Level", value=f"**Lv.{rec.level}**", inline=True)
    e.add_field(name="⭐ Level cao nhất", value=f"**Lv.{rec.best_level}**", inline=True)
    e.add_field(name="🏅 Hạng", value=f"#{rank}" if rank else "—", inline=True)
    e.add_field(name="🏆 Thắng", value=str(rec.total_wins), inline=True)
    e.add_field(name="💀 Thua", value=str(rec.total_losses), inline=True)
    e.add_field(name="🎯 Tỉ lệ thắng", value=f"{rec.win_rate:.1f}%", inline=True)
    e.add_field(name="🗓️ Tạo lúc", value=_ts(rec.created_at), inline=True)
    e.add_field(name="🕒 Chơi lần cuối", value=_ts(rec.last_played), inline=True)
    e.set_footer(text=f"Phong cách AI hiện tại: {get_style(rec.level).name}")
    return e


def stats_embed(name: str, rec, st: dict) -> discord.Embed:
    e = discord.Embed(title=f"📊 Thống kê — {name}", color=0x3498DB)
    e.add_field(name="Số trận", value=str(st["games"]), inline=True)
    e.add_field(name="Lượt TB / trận", value=f"{st['avg_turns']:.1f}", inline=True)
    e.add_field(name="Trận dài nhất", value=f"{st['max_turns']} lượt", inline=True)
    e.add_field(name="Level cao nhất từng đấu", value=f"Lv.{st['max_level_played']}", inline=True)
    kind = {"win": "thắng", "loss": "thua"}.get(st["streak_kind"], "—")
    e.add_field(name="Chuỗi hiện tại", value=f"{st['streak']} {kind}" if st["streak"] else "—", inline=True)
    e.add_field(name="Tỉ lệ thắng", value=f"{rec.win_rate:.1f}%", inline=True)
    return e


def leaderboard_embed(rows, names: dict) -> discord.Embed:
    e = discord.Embed(title="🏆 Bảng xếp hạng GODDESS", color=0xF1C40F)
    if not rows:
        e.description = "Chưa có ai chơi. Gõ `M!goddess start` để mở màn!"
        return e
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, r in enumerate(rows):
        mark = medals[i] if i < 3 else f"`#{i + 1}`"
        lines.append(f"{mark} **{names.get(r.user_id, f'<@{r.user_id}>')}** — Cao nhất **Lv.{r.best_level}** "
                     f"(hiện Lv.{r.level}) • {r.total_wins}W/{r.total_losses}L")
    e.description = "\n".join(lines)
    return e


def history_embed(name: str, rows) -> discord.Embed:
    e = discord.Embed(title=f"📜 Lịch sử — {name}", color=0x1ABC9C)
    if not rows:
        e.description = "Chưa có trận nào."
        return e
    icon = {"win": "🏆 Thắng", "lose": "💀 Thua", "surrender": "🏳️ Đầu hàng"}
    lines = []
    for r in rows:
        lines.append(f"{icon.get(r['result'], r['result'])} • Lv.{r['level']}→Lv.{r['new_level']} • {r['turns']} lượt • "
                     f"Chaos {r['player_chaos']}/{r['player_threshold']} vs {r['boss_chaos']}/{r['boss_threshold']} • {_ts(r['played_at'])}")
    e.description = "\n".join(lines)
    return e


def help_embed(prefix: str) -> discord.Embed:
    p = prefix
    e = discord.Embed(title="🍶 GODDESS — Femme Soule", color=0xE74C3C,
                      description="Đấu 1v1 theo lượt với Nữ Thần Say Rượu **Femme Soule**. Thắng +1 Level, thua −1 Level (tối thiểu Lv.1).")
    e.add_field(name="Lệnh (không phân biệt hoa/thường)", value=(
        f"`{p}goddess start` — bắt đầu / tiếp tục trận\n"
        f"`{p}goddess profile [@user]` — hồ sơ\n"
        f"`{p}goddess stats` — thống kê\n"
        f"`{p}goddess leaderboard` — bảng xếp hạng\n"
        f"`{p}goddess history` — lịch sử trận\n"
        f"`{p}goddess surrender` — đầu hàng (tính là thua)\n"
        f"`{p}goddess help` — bảng này"), inline=False)
    e.add_field(name="Cách chơi", value=(
        "1️⃣ Mỗi lượt có **3 Vial** mang giá trị **Chaos** ẩn. Xem bộ ly rồi **Chốt Ly** (ly được úp & xáo trộn) hoặc **Đổi Ly**.\n"
        "2️⃣ Dùng **bài** (Resetting Shot, Check, Heaven or Hell, Breakthrough, Bell of Confusion).\n"
        "3️⃣ **Bắt Đầu Hành Động** rồi chọn ly để uống. Femme uống ly còn lại.\n"
        "4️⃣ Chaos chạm **ngưỡng của mình** là gục. Ngưỡng hai bên khác nhau và tăng theo Level.\n"
        "😈 Mỗi 3 ly Femme uống có thể kích hoạt **Luật Quỷ**."), inline=False)
    return e
