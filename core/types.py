"""Kiểu dùng chung cho các module lõi (tránh import vòng)."""
from __future__ import annotations

from enum import Enum

PLAYER = "player"
BOSS = "boss"


class Phase(str, Enum):
    ARRANGE = "arrange"    # xem bộ ly, Chốt Ly / Đổi Ly / dùng bài
    CHOOSE = "choose"      # ly đã úp & xáo trộn, dùng bài, Bắt đầu hành động
    DRINK = "drink"        # chờ người chơi chọn ly
    FINISHED = "finished"


class Result(str, Enum):
    WIN = "win"
    LOSE = "lose"
    SURRENDER = "surrender"


class InvalidAction(Exception):
    """Thao tác không hợp lệ; message có thể hiển thị trực tiếp cho người chơi."""
