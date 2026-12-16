"""SQLite (stdlib sqlite3 chạy trong thread + asyncio.Lock) — an toàn khi nhiều người chơi cùng lúc.

Bảng:
  players         : user_id, level, total_wins, total_losses, best_level, created_at, last_played
  battle_history  : lịch sử từng trận
  active_battles  : trạng thái trận đang chơi (để resume khi bot restart)
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.level_system import LevelOutcome, next_level, WIN, LOSE, SURRENDER

log = logging.getLogger("goddess.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    user_id      INTEGER PRIMARY KEY,
    level        INTEGER NOT NULL DEFAULT 1,
    total_wins   INTEGER NOT NULL DEFAULT 0,
    total_losses INTEGER NOT NULL DEFAULT 0,
    best_level   INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT NOT NULL,
    last_played  TEXT
);
CREATE TABLE IF NOT EXISTS battle_history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL,
    level            INTEGER NOT NULL,
    new_level        INTEGER NOT NULL,
    result           TEXT NOT NULL,
    turns            INTEGER NOT NULL,
    player_chaos     INTEGER NOT NULL,
    player_threshold INTEGER NOT NULL,
    boss_chaos       INTEGER NOT NULL,
    boss_threshold   INTEGER NOT NULL,
    played_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_user ON battle_history (user_id, id DESC);
CREATE TABLE IF NOT EXISTS active_battles (
    user_id    INTEGER PRIMARY KEY,
    guild_id   INTEGER,
    channel_id INTEGER,
    message_id INTEGER,
    state      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class DatabaseError(Exception):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class PlayerRecord:
    user_id: int
    level: int
    total_wins: int
    total_losses: int
    best_level: int
    created_at: str
    last_played: Optional[str]

    @property
    def total_games(self) -> int:
        return self.total_wins + self.total_losses

    @property
    def win_rate(self) -> float:
        return (self.total_wins / self.total_games * 100) if self.total_games else 0.0


@dataclass
class ActiveRow:
    user_id: int
    guild_id: Optional[int]
    channel_id: Optional[int]
    message_id: Optional[int]
    state: str
    updated_at: str


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ #
    async def connect(self) -> None:
        def _open() -> sqlite3.Connection:
            if self.path != ":memory:":
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=15)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=15000")
            conn.executescript(SCHEMA)
            return conn

        try:
            self._conn = await asyncio.to_thread(_open)
        except sqlite3.Error as e:
            raise DatabaseError(f"Không mở được database: {e}") from e

    async def close(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            await asyncio.to_thread(conn.close)

    async def _run(self, fn, *args):
        if self._conn is None:
            raise DatabaseError("Database chưa được kết nối.")
        async with self._lock:
            try:
                return await asyncio.to_thread(fn, *args)
            except sqlite3.Error as e:
                log.exception("Lỗi SQLite")
                raise DatabaseError(str(e)) from e

    # ------------------------------------------------------------------ #
    # players
    # ------------------------------------------------------------------ #
    @staticmethod
    def _row_to_player(r: sqlite3.Row) -> PlayerRecord:
        return PlayerRecord(r["user_id"], r["level"], r["total_wins"], r["total_losses"],
                            r["best_level"], r["created_at"], r["last_played"])

    def _ensure_player(self, user_id: int) -> sqlite3.Row:
        c = self._conn
        c.execute("INSERT OR IGNORE INTO players (user_id, created_at) VALUES (?, ?)", (user_id, _now()))
        return c.execute("SELECT * FROM players WHERE user_id = ?", (user_id,)).fetchone()

    async def get_or_create_player(self, user_id: int) -> PlayerRecord:
        return self._row_to_player(await self._run(self._ensure_player, user_id))

    async def get_player(self, user_id: int) -> Optional[PlayerRecord]:
        def q():
            return self._conn.execute("SELECT * FROM players WHERE user_id = ?", (user_id,)).fetchone()
        row = await self._run(q)
        return self._row_to_player(row) if row else None

    async def get_rank(self, user_id: int) -> Optional[int]:
        def q():
            me = self._conn.execute("SELECT best_level, level FROM players WHERE user_id = ?", (user_id,)).fetchone()
            if not me:
                return None
            return 1 + self._conn.execute(
                "SELECT COUNT(*) FROM players WHERE best_level > ? OR (best_level = ? AND level > ?)",
                (me["best_level"], me["best_level"], me["level"])).fetchone()[0]
        return await self._run(q)

    async def leaderboard(self, limit: int = 10) -> List[PlayerRecord]:
        def q():
            return self._conn.execute(
                "SELECT * FROM players WHERE total_wins + total_losses > 0 "
                "ORDER BY best_level DESC, level DESC, total_wins DESC LIMIT ?", (limit,)).fetchall()
        return [self._row_to_player(r) for r in await self._run(q)]

    # ------------------------------------------------------------------ #
    # kết quả trận (giao dịch nguyên tử)
    # ------------------------------------------------------------------ #
    def _record_result(self, user_id: int, result: str, summary: Dict[str, Any]) -> LevelOutcome:
        c = self._conn
        c.execute("BEGIN IMMEDIATE")
        try:
            row = self._ensure_player(user_id)
            old = row["level"]
            new = next_level(old, result)
            wins = row["total_wins"] + (1 if result == WIN else 0)
            losses = row["total_losses"] + (0 if result == WIN else 1)
            best = max(row["best_level"], new)
            now = _now()
            c.execute("UPDATE players SET level=?, total_wins=?, total_losses=?, best_level=?, last_played=? "
                      "WHERE user_id=?", (new, wins, losses, best, now, user_id))
            c.execute(
                "INSERT INTO battle_history (user_id, level, new_level, result, turns, player_chaos, player_threshold, "
                "boss_chaos, boss_threshold, played_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (user_id, summary["level"], new, result, summary["turns"], summary["player_chaos"],
                 summary["player_threshold"], summary["boss_chaos"], summary["boss_threshold"], now))
            c.execute("DELETE FROM active_battles WHERE user_id = ?", (user_id,))
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
        return LevelOutcome(result, old, new, best, wins, losses)

    async def record_result(self, user_id: int, result: str, summary: Dict[str, Any]) -> LevelOutcome:
        return await self._run(self._record_result, user_id, result, summary)

    async def history(self, user_id: int, limit: int = 10) -> List[sqlite3.Row]:
        def q():
            return self._conn.execute("SELECT * FROM battle_history WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                                      (user_id, limit)).fetchall()
        return await self._run(q)

    async def stats(self, user_id: int) -> Dict[str, Any]:
        def q():
            c = self._conn
            agg = c.execute("SELECT COUNT(*) n, COALESCE(AVG(turns),0) avg_turns, COALESCE(MAX(turns),0) max_turns, "
                            "COALESCE(MAX(level),0) max_level FROM battle_history WHERE user_id = ?", (user_id,)).fetchone()
            streak, kind = 0, None
            for r in c.execute("SELECT result FROM battle_history WHERE user_id = ? ORDER BY id DESC LIMIT 200", (user_id,)):
                k = "win" if r["result"] == WIN else "loss"
                if kind is None:
                    kind = k
                if k != kind:
                    break
                streak += 1
            return dict(games=agg["n"], avg_turns=agg["avg_turns"], max_turns=agg["max_turns"],
                        max_level_played=agg["max_level"], streak=streak, streak_kind=kind)
        return await self._run(q)

    # ------------------------------------------------------------------ #
    # active_battles
    # ------------------------------------------------------------------ #
    async def save_active(self, user_id: int, guild_id: Optional[int], channel_id: Optional[int],
                          message_id: Optional[int], state_json: str) -> None:
        def q():
            self._conn.execute(
                "INSERT INTO active_battles (user_id, guild_id, channel_id, message_id, state, updated_at) "
                "VALUES (?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET guild_id=excluded.guild_id, "
                "channel_id=excluded.channel_id, message_id=excluded.message_id, state=excluded.state, "
                "updated_at=excluded.updated_at", (user_id, guild_id, channel_id, message_id, state_json, _now()))
        await self._run(q)

    async def load_active(self, user_id: int) -> Optional[ActiveRow]:
        def q():
            return self._conn.execute("SELECT * FROM active_battles WHERE user_id = ?", (user_id,)).fetchone()
        r = await self._run(q)
        return ActiveRow(r["user_id"], r["guild_id"], r["channel_id"], r["message_id"], r["state"], r["updated_at"]) if r else None

    async def delete_active(self, user_id: int) -> None:
        await self._run(lambda: self._conn.execute("DELETE FROM active_battles WHERE user_id = ?", (user_id,)))

    async def purge_stale_active(self, hours: int) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
        def q():
            return self._conn.execute("DELETE FROM active_battles WHERE updated_at < ?", (cutoff,)).rowcount
        return await self._run(q)
