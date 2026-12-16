"""Card Engine: định nghĩa thẻ, kiểm tra điều kiện, áp dụng hiệu ứng.

Thêm thẻ mới: viết 1 hàm hiệu ứng + @register(CardDef(...)) — không cần sửa Battle Engine.
Hàm hiệu ứng nhận (battle, owner, target) và trả về CardResult.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, List, Optional, Tuple, TYPE_CHECKING

import config
from core import demonic_rules
from core.types import BOSS, PLAYER, Phase

if TYPE_CHECKING:  # pragma: no cover
    from core.battle import Battle

BOTH_PHASES = frozenset({Phase.ARRANGE.value, Phase.CHOOSE.value})


@dataclass(frozen=True)
class CardDef:
    id: str
    name: str
    emoji: str
    description: str
    phases: FrozenSet[str] = BOTH_PHASES
    needs_target: bool = False
    boss_usable: bool = False

    @property
    def min_chaos(self) -> int:
        return config.CARD_MIN_CHAOS.get(self.id, 0)

    @property
    def weight(self) -> int:
        return config.CARD_WEIGHTS.get(self.id, 1)


@dataclass
class CardInstance:
    uid: int
    card_id: str
    consumed: bool = False


@dataclass
class CardResult:
    ok: bool
    message: str
    private: Optional[str] = None   # chỉ gửi riêng cho người dùng thẻ (vd: kết quả Check)


CARDS: Dict[str, CardDef] = {}
_EFFECTS: Dict[str, Callable[["Battle", str, Optional[int]], CardResult]] = {}
_EXTRA_CHECKS: Dict[str, Callable[["Battle", str, Optional[int]], Optional[str]]] = {}


def register(card: CardDef, extra_check=None):
    def deco(fn):
        CARDS[card.id] = card
        _EFFECTS[card.id] = fn
        if extra_check:
            _EXTRA_CHECKS[card.id] = extra_check
        return fn
    return deco


def actor(owner: str) -> str:
    return "Bạn" if owner == PLAYER else "Femme Soule"


# --------------------------------------------------------------------------- #
# Kiểm tra / sử dụng
# --------------------------------------------------------------------------- #
def find(hand: List[CardInstance], card_id: str) -> Optional[CardInstance]:
    for inst in hand:
        if inst.card_id == card_id and not inst.consumed:
            return inst
    return None


def can_use(battle: "Battle", owner: str, inst: CardInstance, target: Optional[int] = None) -> Tuple[bool, str]:
    card = CARDS.get(inst.card_id)
    if card is None:
        return False, "Thẻ không tồn tại."
    if inst.consumed:
        return False, "Thẻ đã hết hiệu lực."
    if battle.phase.value not in card.phases:
        return False, "Không dùng được ở giai đoạn này."
    if owner == BOSS and not card.boss_usable:
        return False, "Femme không dùng được thẻ này."
    rule = battle.rule_obj
    if owner == PLAYER and rule is not None and rule.blocks_cards:
        return False, f"Luật Quỷ «{rule.name}» đang khóa bài."
    if battle.chaos(owner) < card.min_chaos:
        return False, f"Cần ≥ {card.min_chaos} Chaos."
    extra = _EXTRA_CHECKS.get(card.id)
    if extra:
        reason = extra(battle, owner, target)
        if reason:
            return False, reason
    return True, "Dùng được"


def usable_ids(battle: "Battle", owner: str) -> List[str]:
    out: List[str] = []
    for inst in battle.hands[owner]:
        ok, _ = can_use(battle, owner, inst)
        if ok and inst.card_id not in out:
            out.append(inst.card_id)
    return out


def use_card(battle: "Battle", owner: str, uid: int, target: Optional[int] = None) -> CardResult:
    inst = next((i for i in battle.hands[owner] if i.uid == uid), None)
    if inst is None:
        return CardResult(False, "Bạn không có thẻ này.")
    ok, reason = can_use(battle, owner, inst, target)
    if not ok:
        return CardResult(False, reason)
    result = _EFFECTS[inst.card_id](battle, owner, target)
    if result.ok:
        inst.consumed = True
    return result


def draw(battle: "Battle", owner: str, force: bool = False) -> Optional[CardInstance]:
    """Rút 1 thẻ ngẫu nhiên theo trọng số. Tay đầy thì không rút (trừ force)."""
    hand = [i for i in battle.hands[owner] if not i.consumed]
    cap = config.HAND_MAX if owner == PLAYER else config.BOSS_HAND_MAX
    if len(hand) >= cap and not force:
        return None
    pool = [c for c in CARDS.values() if owner == PLAYER or c.boss_usable]
    have = {i.card_id for i in hand}
    fresh = [c for c in pool if c.id not in have]
    pool = fresh or pool
    card = battle.rng.choices(pool, weights=[c.weight for c in pool], k=1)[0]
    inst = CardInstance(uid=battle.next_uid, card_id=card.id)
    battle.next_uid += 1
    battle.hands[owner] = hand + [inst]   # dọn luôn thẻ đã dùng
    return inst


# --------------------------------------------------------------------------- #
# Các thẻ
# --------------------------------------------------------------------------- #
def _check_target(b: "Battle", owner: str, target: Optional[int]) -> Optional[str]:
    unknown = [i for i in range(len(b.vials)) if i not in b.known[owner]]
    if not unknown:
        return "Bạn đã soi hết các ly."
    if target is not None and target not in unknown:
        return "Ly này đã được soi hoặc không tồn tại."
    return None


@register(CardDef("resetting_shot", "Resetting Shot", "🔄", "Đổi toàn bộ bộ ly hiện tại."))
def _resetting(b: "Battle", owner: str, target):
    b.vials = b.gen_vials()
    b.known = {PLAYER: {}, BOSS: {}}
    return CardResult(True, f"🔄 {actor(owner)} dùng **Resetting Shot** — cả bộ ly bị đổi mới!")


@register(CardDef("check", "Check", "🔍", "Soi giá trị thật của 1 ly (chỉ dùng khi ly đã úp).",
                  phases=frozenset({Phase.CHOOSE.value}), needs_target=True, boss_usable=True),
          extra_check=_check_target)
def _check(b: "Battle", owner: str, target):
    val = b.effective_value(owner, b.vials[target])
    b.known[owner][target] = val
    return CardResult(True, f"🔍 {actor(owner)} dùng **Check** để soi một ly.",
                      private=f"🔍 Ly {target + 1} chứa **{val}** Chaos." if owner == PLAYER else None)


@register(CardDef("heaven_or_hell", "Heaven or Hell", "⚖️",
                  "Tung xu: ly bạn uống lượt này bị ép thành Chaos thấp nhất (Heaven) hoặc cao nhất (Hell).",
                  boss_usable=True),
          extra_check=lambda b, o, t: "Đã dùng Heaven or Hell trong lượt này." if b.override[o] is not None else None)
def _heaven_or_hell(b: "Battle", owner: str, target):
    heaven = b.rng.random() < 0.5
    value = b.scaling.vial_min if heaven else b.scaling.vial_max
    b.override[owner] = value
    if heaven:
        return CardResult(True, f"☁️ {actor(owner)} tung xu — **Heaven!** Ly lượt này chỉ còn {value} Chaos.")
    return CardResult(True, f"🔥 {actor(owner)} tung xu — **Hell!** Ly lượt này bị ép thành {value} Chaos.")


@register(CardDef("breakthrough", "Breakthrough", "💥", "Bỏ qua lượt uống của chính bạn (không nhận Chaos).",
                  boss_usable=True),
          extra_check=lambda b, o, t: "Đã dùng Breakthrough trong lượt này." if b.skip[o] else None)
def _breakthrough(b: "Battle", owner: str, target):
    b.skip[owner] = True
    return CardResult(True, f"💥 {actor(owner)} dùng **Breakthrough** — bỏ qua lượt uống!")


@register(CardDef("bell_of_confusion", "Bell of Confusion", "🔔", "Ép Femme uống thêm: Femme uống TẤT CẢ ly còn lại lượt này."),
          extra_check=lambda b, o, t: "Chuông đã vang rồi." if b.bell else None)
def _bell(b: "Battle", owner: str, target):
    b.bell = True
    return CardResult(True, "🔔 Bạn rung **Bell of Confusion** — Femme sẽ phải uống thêm ly!")
