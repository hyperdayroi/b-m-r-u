"""AI nội bộ của Femme Soule (không dùng AI API ngoài).

Cách hoạt động:
  1. Cảm nhận: Femme không nhìn thấy giá trị thật của ly (trừ ly đã `Check`). Cô ước lượng
     = giá trị thật + nhiễu Gauss; nhiễu giảm dần theo phong cách (Beginner -> Nightmare).
  2. Đánh giá: mỗi ly có điểm = giá trị ước lượng + phạt cực lớn nếu có nguy cơ vượt ngưỡng gục.
  3. Quyết định: softmax trên điểm (nhiệt độ theo phong cách) + epsilon ngẫu nhiên có kiểm soát
     (ngẫu nhiên vẫn tránh ly chắc chắn gây gục nếu còn lựa chọn khác).
  4. Thẻ: đánh giá tình thế (winning / even / losing) để quyết định khi nào Check,
     Breakthrough hay Heaven or Hell.
Thông số theo Level nằm ở config.AI_STYLES.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from core.level_system import style_for_level

LETHAL_PENALTY = 1e6


@dataclass(frozen=True)
class AIStyle:
    name: str
    min_level: int
    noise: float
    epsilon: float
    temperature: float
    card_chance: float


def get_style(level: int) -> AIStyle:
    return AIStyle(**style_for_level(level))


@dataclass
class AIContext:
    level: int
    vmin: int
    vmax: int
    boss_chaos: int
    boss_threshold: int
    player_chaos: int
    player_threshold: int
    available: List[int]                 # chỉ số ly Femme được phép uống
    values: Dict[int, int]               # giá trị thật (đã tính luật quỷ) — AI chỉ "cảm nhận" qua nhiễu
    known: Set[int] = field(default_factory=set)   # ly Femme đã soi chính xác
    hand: List[str] = field(default_factory=list)  # id thẻ đang dùng được


@dataclass
class CardPlan:
    card_id: str
    target: Optional[int] = None


class FemmeAI:
    def __init__(self, level: int, rng: Optional[random.Random] = None) -> None:
        self.level = level
        self.style = get_style(level)
        self.rng = rng or random.Random()

    # ------------------------------------------------------------------ #
    def estimate(self, ctx: AIContext) -> Dict[int, float]:
        span = max(1, ctx.vmax - ctx.vmin)
        sd = self.style.noise * span / 2
        est: Dict[int, float] = {}
        for idx, true in ctx.values.items():
            if idx in ctx.known or sd <= 0:
                est[idx] = float(true)
            else:
                est[idx] = min(max(self.rng.gauss(true, sd), ctx.vmin), ctx.vmax)
        return est

    def situation(self, ctx: AIContext) -> str:
        rb = ctx.boss_chaos / max(1, ctx.boss_threshold)
        rp = ctx.player_chaos / max(1, ctx.player_threshold)
        if rb - rp > 0.15:
            return "losing"
        if rp - rb > 0.15:
            return "winning"
        return "even"

    # ------------------------------------------------------------------ #
    def choose_vial(self, ctx: AIContext) -> int:
        if not ctx.available:
            raise ValueError("Không còn ly nào để chọn.")
        if len(ctx.available) == 1:
            return ctx.available[0]
        est = self.estimate(ctx)
        score = {}
        for i in ctx.available:
            s = est[i]
            if ctx.boss_chaos + est[i] >= ctx.boss_threshold:
                s += LETHAL_PENALTY
            score[i] = s
        safe = [i for i in ctx.available if score[i] < LETHAL_PENALTY]

        if self.rng.random() < self.style.epsilon:       # ngẫu nhiên có kiểm soát
            return self.rng.choice(safe or ctx.available)

        best = min(score.values())
        span = max(1, ctx.vmax - ctx.vmin)
        scale = max(self.style.temperature, 1e-3) * span / 10
        weights = [math.exp(-(min(score[i] - best, 50 * scale)) / scale) for i in ctx.available]
        return self.rng.choices(ctx.available, weights=weights, k=1)[0]

    # ------------------------------------------------------------------ #
    def plan_cards(self, ctx: AIContext) -> List[CardPlan]:
        plans: List[CardPlan] = []
        if not ctx.hand:
            return plans
        sit = self.situation(ctx)
        chance = self.style.card_chance + (0.2 if sit == "losing" else -0.1 if sit == "winning" else 0.0)
        chance = min(1.0, max(0.0, chance))

        # 1) Check: chỉ đáng dùng nếu tầm nhìn còn nhiễu
        if "check" in ctx.hand and self.style.noise > 0.05 and self.rng.random() < chance:
            unknown = [i for i in ctx.values if i not in ctx.known]
            if unknown:
                plans.append(CardPlan("check", self.rng.choice(unknown)))

        # 2) Breakthrough hoặc Heaven or Hell dựa trên mức nguy hiểm của các ly
        est = self.estimate(ctx)
        cand = [est[i] for i in ctx.available] or list(est.values())
        best = min(cand)
        margin = ctx.boss_threshold - ctx.boss_chaos
        if "breakthrough" in ctx.hand and (best >= 0.5 * margin or (sit == "losing" and best >= 0.3 * margin)):
            if self.rng.random() < chance:
                plans.append(CardPlan("breakthrough"))
        elif "heaven_or_hell" in ctx.hand and margin > ctx.vmax and best > (ctx.vmin + ctx.vmax) / 2:
            if self.rng.random() < chance * 0.6:
                plans.append(CardPlan("heaven_or_hell"))
        return plans
