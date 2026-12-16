"""Hệ thống Level: thắng +1, thua -1 (tối thiểu 1), không giới hạn trên."""
from __future__ import annotations

from dataclasses import dataclass

import config

MIN_LEVEL = 1
WIN, LOSE, SURRENDER = "win", "lose", "surrender"


@dataclass(frozen=True)
class Scaling:
    level: int
    player_threshold: int
    boss_threshold: int
    vial_min: int
    vial_max: int
    changes_per_turn: int

    def to_dict(self) -> dict:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict) -> "Scaling":
        return cls(**{k: int(d[k]) for k in cls.__dataclass_fields__})


@dataclass(frozen=True)
class LevelOutcome:
    result: str
    old_level: int
    new_level: int
    best_level: int
    total_wins: int
    total_losses: int


def get_scaling(level: int) -> Scaling:
    level = max(MIN_LEVEL, int(level))
    return Scaling(
        level=level,
        player_threshold=config.player_threshold(level),
        boss_threshold=config.boss_threshold(level),
        vial_min=config.vial_min(level),
        vial_max=config.vial_max(level),
        changes_per_turn=config.changes_per_turn(level),
    )


def next_level(level: int, result: str) -> int:
    """Thắng +1; thua/đầu hàng -1; không xuống dưới Lv.1."""
    if result == WIN:
        return level + 1
    if result in (LOSE, SURRENDER):
        return max(MIN_LEVEL, level - 1)
    raise ValueError(f"Kết quả không hợp lệ: {result!r}")


def style_for_level(level: int) -> dict:
    """Trả về cấu hình phong cách AI phù hợp với level (min_level lớn nhất <= level)."""
    chosen = config.AI_STYLES[0]
    for style in sorted(config.AI_STYLES, key=lambda s: s["min_level"]):
        if level >= style["min_level"]:
            chosen = style
    return chosen
