"""Demonic Rule: luật quỷ ngẫu nhiên đổi quy tắc trận đấu trong vài lượt.

Mỗi luật có: id, tên, mô tả, điều kiện kích hoạt, hiệu ứng, thời hạn (số lượt).
Thêm luật mới = thêm 1 DemonicRule vào RULES.

An toàn: luật chỉ sửa giá trị ly / khóa thao tác / tặng bài. Thời hạn luôn hữu hạn và
được giảm mỗi cuối lượt => không thể tạo vòng lặp hay trạng thái kẹt.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, TYPE_CHECKING

from core.types import PLAYER

if TYPE_CHECKING:  # pragma: no cover
    from core.battle import Battle


def _always(_b: "Battle") -> bool:
    return True


@dataclass(frozen=True)
class DemonicRule:
    id: str
    name: str
    description: str
    duration: int                                   # số lượt hiệu lực (0 = hiệu ứng tức thời)
    weight: int = 1
    condition: Callable[["Battle"], bool] = _always
    modify_value: Optional[Callable[["Battle", str, int], int]] = None
    blocks_cards: bool = False                      # khóa bài của người chơi
    blocks_change: bool = False                     # khóa nút Đổi Ly
    forces_boss_double: bool = False                # Femme phải uống 2 ly
    on_activate: Optional[Callable[["Battle"], Optional[str]]] = None


def _blood_moon(b: "Battle", owner: str, v: int) -> int:
    return v + max(1, b.scaling.vial_max // 5)


def _inversion(b: "Battle", owner: str, v: int) -> int:
    return b.scaling.vial_min + b.scaling.vial_max - v


def _tax(b: "Battle", owner: str, v: int) -> int:
    return v + (max(1, b.scaling.vial_max // 4) if owner == PLAYER else 0)


def _mercy(b: "Battle", owner: str, v: int) -> int:
    return max(1, v // 2)


def _gift(b: "Battle") -> Optional[str]:
    from core import card_engine
    inst = card_engine.draw(b, PLAYER, force=True)
    if inst is None:
        return None
    return f"🎁 Quỷ ban cho bạn thẻ **{card_engine.CARDS[inst.card_id].name}**!"


RULES: List[DemonicRule] = [
    DemonicRule("blood_moon", "Trăng Máu", "Mọi ly đều nặng hơn (+Chaos) cho cả hai bên.", 2, 2,
                modify_value=_blood_moon),
    DemonicRule("silent_bell", "Chuông Câm", "Bạn không thể dùng bài.", 2, 2, blocks_cards=True),
    DemonicRule("frozen_cups", "Ly Đóng Băng", "Không thể Đổi Ly.", 2, 2, blocks_change=True),
    DemonicRule("inversion", "Đảo Nghịch", "Giá trị các ly bị đảo ngược: ly nhẹ thành nặng, ly nặng thành nhẹ.", 1, 2,
                modify_value=_inversion),
    DemonicRule("goddess_thirst", "Khát Khao", "Femme phải uống 2 ly mỗi lượt.", 1, 2,
                condition=lambda b: b.boss_chaos < 0.6 * b.scaling.boss_threshold, forces_boss_double=True),
    DemonicRule("crimson_tax", "Thuế Máu", "Bạn chịu thêm Chaos mỗi lần uống.", 2, 1,
                condition=lambda b: b.player_chaos < 0.7 * b.scaling.player_threshold, modify_value=_tax),
    DemonicRule("mercy", "Ân Huệ Say", "Mọi ly chỉ còn một nửa Chaos (cả hai bên).", 2, 1, modify_value=_mercy),
    DemonicRule("devil_gift", "Quà Của Quỷ", "Quỷ tặng bạn một thẻ bài ngẫu nhiên.", 0, 1, on_activate=_gift),
]

_BY_ID: Dict[str, DemonicRule] = {r.id: r for r in RULES}


def get(rule_id: str) -> Optional[DemonicRule]:
    return _BY_ID.get(rule_id)


def pick_rule(battle: "Battle", rng: random.Random, exclude_id: Optional[str] = None) -> Optional[DemonicRule]:
    pool = [r for r in RULES if r.id != exclude_id and r.condition(battle)]
    if not pool:
        return None
    return rng.choices(pool, weights=[r.weight for r in pool], k=1)[0]
