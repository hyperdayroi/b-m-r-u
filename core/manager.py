"""GameManager: quản lý phiên chơi trong bộ nhớ + đồng bộ với database.

* Mỗi người chơi chỉ có 1 trận (sessions[user_id]) — khởi tạo được bảo vệ bằng lock.
* Trận được lưu vào DB sau mỗi thay đổi => bot restart xong có thể `M!goddess start` để resume.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

import config
from core.battle import Battle
from core.level_system import LevelOutcome
from core.types import Phase
from database.manager import Database, DatabaseError

log = logging.getLogger("goddess.manager")


@dataclass
class Session:
    battle: Battle
    player_name: str
    guild_id: Optional[int]
    channel_id: Optional[int]
    message: Any = None                      # discord.Message
    view: Any = None                         # ui.battle_view.BattleView
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    closed: bool = False


class AlreadyInBattle(Exception):
    def __init__(self, session: Session) -> None:
        super().__init__("Người chơi đang có trận.")
        self.session = session


class GameManager:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.sessions: Dict[int, Session] = {}
        self._start_lock = asyncio.Lock()

    def get(self, user_id: int) -> Optional[Session]:
        s = self.sessions.get(user_id)
        return s if s and not s.closed else None

    # ------------------------------------------------------------------ #
    async def start(self, user_id: int, guild_id: Optional[int], channel_id: Optional[int],
                    player_name: str) -> Tuple[Session, bool]:
        """Trả (session, resumed). Raise AlreadyInBattle nếu đã có trận đang mở."""
        async with self._start_lock:
            existing = self.get(user_id)
            if existing is not None:
                raise AlreadyInBattle(existing)

            battle: Optional[Battle] = None
            resumed = False
            row = await self.db.load_active(user_id)
            if row is not None:
                try:
                    battle = Battle.from_dict(json.loads(row.state))
                except Exception:
                    log.warning("Trận lưu của %s bị hỏng — bỏ qua.", user_id)
                    await self.db.delete_active(user_id)
                    battle = None
                if battle is not None and battle.phase == Phase.FINISHED and battle.result is not None:
                    # trận đã xong nhưng chưa ghi nhận kết quả (crash giữa chừng) -> ghi nhận rồi bắt đầu mới
                    await self.db.record_result(user_id, battle.result.value, battle.summary())
                    battle = None
                resumed = battle is not None

            if battle is None:
                player = await self.db.get_or_create_player(user_id)
                battle = Battle.new(user_id, player.level)

            session = Session(battle, player_name, guild_id, channel_id)
            self.sessions[user_id] = session
            await self.save(session)
            return session, resumed

    async def save(self, session: Session) -> None:
        """Lưu trạng thái trận; lỗi DB chỉ ghi log (không làm hỏng ván đang chơi)."""
        msg = session.message
        try:
            await self.db.save_active(
                session.battle.user_id, session.guild_id, session.channel_id,
                getattr(msg, "id", None), json.dumps(session.battle.to_dict()))
        except DatabaseError:
            log.exception("Không lưu được trận đang chơi của %s", session.battle.user_id)

    async def finish(self, session: Session) -> Optional[LevelOutcome]:
        """Ghi nhận kết quả (Level, thắng/thua, lịch sử) rồi đóng phiên. Chỉ gọi khi trận đã FINISHED."""
        b = session.battle
        if b.result is None:
            raise ValueError("Trận chưa kết thúc.")
        outcome: Optional[LevelOutcome] = None
        try:
            outcome = await self.db.record_result(b.user_id, b.result.value, b.summary())
        except DatabaseError:
            log.exception("Không ghi được kết quả trận của %s", b.user_id)
        finally:
            session.closed = True
            if self.sessions.get(b.user_id) is session:
                del self.sessions[b.user_id]
        return outcome

    def release(self, session: Session) -> None:
        """Gỡ phiên khỏi bộ nhớ nhưng GIỮ trận trong DB (resume được)."""
        session.closed = True
        if self.sessions.get(session.battle.user_id) is session:
            del self.sessions[session.battle.user_id]

    async def abandon(self, user_id: int) -> None:
        """Hủy trận không phạt level (vd: người chơi rời server)."""
        s = self.sessions.pop(user_id, None)
        if s:
            s.closed = True
        try:
            await self.db.delete_active(user_id)
        except DatabaseError:
            log.exception("Không xóa được trận của %s", user_id)

    async def surrender_saved(self, user_id: int) -> Optional[Tuple[Battle, Optional[LevelOutcome]]]:
        """Đầu hàng trận chỉ còn trong DB (sau restart)."""
        row = await self.db.load_active(user_id)
        if row is None:
            return None
        try:
            battle = Battle.from_dict(json.loads(row.state))
        except Exception:
            await self.db.delete_active(user_id)
            return None
        if not battle.finished:
            battle.surrender()
        outcome = await self.db.record_result(user_id, battle.result.value, battle.summary())
        return battle, outcome

    async def cleanup_stale(self) -> int:
        try:
            return await self.db.purge_stale_active(config.STALE_BATTLE_HOURS)
        except DatabaseError:
            return 0
