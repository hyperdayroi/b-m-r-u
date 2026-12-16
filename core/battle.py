"""Battle Engine: toàn bộ luật của một trận Player vs Femme Soule.

Luồng một lượt:
  ARRANGE --(Lock In)--> CHOOSE --(Start Action)--> DRINK --(chọn ly)--> kết quả -> ARRANGE lượt sau
Sau mỗi lần uống đều kiểm tra điều kiện kết thúc; trận kết thúc thì mọi thao tác sau đó bị từ chối.
Chaos của mỗi bên >= ngưỡng riêng của bên đó => bên đó gục.
Người chơi uống trước và được kiểm tra trước.
"""
from __future__ import annotations

import random
import time
from typing import Any, Dict, List, Optional

import config
from core import card_engine, demonic_rules, dialogue
from core.ai_engine import AIContext, FemmeAI
from core.card_engine import CardInstance, CardResult
from core.level_system import Scaling, get_scaling
from core.types import BOSS, PLAYER, InvalidAction, Phase, Result

SCHEMA_VERSION = 1


class Battle:
    def __init__(self, user_id: int, level: int, rng: Optional[random.Random] = None) -> None:
        self.rng = rng or random.Random()
        self.user_id = int(user_id)
        self.level = max(1, int(level))
        self.scaling: Scaling = get_scaling(self.level)
        self.round = 1
        self.phase: Phase = Phase.ARRANGE
        self.result: Optional[Result] = None
        self.player_chaos = 0
        self.boss_chaos = 0
        self.player_drinks = 0
        self.boss_drinks = 0
        self.rule_checks = 0
        self.vials: List[int] = []
        self.known: Dict[str, Dict[int, int]] = {PLAYER: {}, BOSS: {}}
        self.changes_left = self.scaling.changes_per_turn
        self.hands: Dict[str, List[CardInstance]] = {PLAYER: [], BOSS: []}
        self.next_uid = 1
        self.rule: Optional[Dict[str, Any]] = None       # {"id": str, "remaining": int}
        self.skip = {PLAYER: False, BOSS: False}
        self.bell = False
        self.override: Dict[str, Optional[int]] = {PLAYER: None, BOSS: None}
        self.feed: List[str] = []
        self.last_round: List[str] = []
        self.speech = ""
        self.mood = "normal"
        self.recent: List[str] = []
        self.version = 0
        self.started_at = time.time()

    # ------------------------------------------------------------------ #
    # Khởi tạo / truy vấn
    # ------------------------------------------------------------------ #
    @classmethod
    def new(cls, user_id: int, level: int, rng: Optional[random.Random] = None) -> "Battle":
        b = cls(user_id, level, rng)
        b.vials = b.gen_vials()
        for _ in range(config.HAND_START):
            card_engine.draw(b, PLAYER)
        for _ in range(config.BOSS_HAND_START):
            card_engine.draw(b, BOSS)
        high = b.level >= config.HIGH_LEVEL_SPEECH and b.rng.random() < 0.5
        b.say("high_level" if high else "start")
        return b

    def gen_vials(self) -> List[int]:
        s = self.scaling
        return [self.rng.randint(s.vial_min, s.vial_max) for _ in range(config.VIAL_COUNT)]

    @property
    def rule_obj(self) -> Optional[demonic_rules.DemonicRule]:
        return demonic_rules.get(self.rule["id"]) if self.rule else None

    @property
    def finished(self) -> bool:
        return self.phase == Phase.FINISHED

    def chaos(self, owner: str) -> int:
        return self.player_chaos if owner == PLAYER else self.boss_chaos

    def threshold(self, owner: str) -> int:
        return self.scaling.player_threshold if owner == PLAYER else self.scaling.boss_threshold

    def effective_value(self, owner: str, raw: int) -> int:
        v = int(raw)
        rule = self.rule_obj
        if rule is not None and rule.modify_value is not None:
            v = rule.modify_value(self, owner, v)
        return max(0, int(v))

    def visible_values(self) -> List[int]:
        """Giá trị hiển thị cho người chơi ở giai đoạn ARRANGE (đã tính luật quỷ)."""
        return [self.effective_value(PLAYER, v) for v in self.vials]

    def say(self, category: str) -> None:
        self.speech = dialogue.pick(category, self.rng, self.recent)

    def _touch(self) -> None:
        self.version += 1

    def _require(self, *phases: Phase) -> None:
        if self.finished:
            raise InvalidAction("Trận đấu đã kết thúc.")
        if self.phase not in phases:
            raise InvalidAction("Thao tác này không hợp lệ ở giai đoạn hiện tại.")

    # ------------------------------------------------------------------ #
    # Hành động của người chơi
    # ------------------------------------------------------------------ #
    def change_vials(self) -> None:
        self._require(Phase.ARRANGE)
        rule = self.rule_obj
        if rule is not None and rule.blocks_change:
            raise InvalidAction(f"Luật Quỷ «{rule.name}» đang khóa việc Đổi Ly.")
        if self.changes_left <= 0:
            raise InvalidAction("Bạn đã hết lượt Đổi Ly trong lượt này.")
        self.changes_left -= 1
        self.vials = self.gen_vials()
        self.feed.append("🔄 Bạn đổi bộ ly mới.")
        self._touch()

    def lock_in(self) -> None:
        self._require(Phase.ARRANGE)
        self.rng.shuffle(self.vials)
        self.known = {PLAYER: {}, BOSS: {}}
        self.phase = Phase.CHOOSE
        self.feed.append("🔒 Các ly đã được úp và xáo trộn!")
        self.say("turn")
        self._touch()

    def use_card(self, uid: int, target: Optional[int] = None) -> CardResult:
        self._require(Phase.ARRANGE, Phase.CHOOSE)
        res = card_engine.use_card(self, PLAYER, uid, target)
        if not res.ok:
            raise InvalidAction(res.message)
        self.feed.append(res.message)
        inst = next(i for i in self.hands[PLAYER] if i.uid == uid)
        self.mood = {"heaven_or_hell": "surprised", "bell_of_confusion": "confused"}.get(inst.card_id, "angry")
        self.say("player_card")
        self._touch()
        return res

    def start_action(self) -> bool:
        """Femme dùng bài (nếu muốn). Trả True nếu vòng đã được giải quyết luôn (người chơi bỏ lượt uống)."""
        self._require(Phase.CHOOSE)
        self._boss_cards()
        if self.skip[PLAYER]:
            self._resolve(None)
            return True
        self.phase = Phase.DRINK
        self._touch()
        return False

    def drink(self, choice: int) -> None:
        self._require(Phase.DRINK)
        if not isinstance(choice, int) or not 0 <= choice < len(self.vials):
            raise InvalidAction("Ly không hợp lệ.")
        self._resolve(choice)

    def surrender(self) -> None:
        if self.finished:
            raise InvalidAction("Trận đấu đã kết thúc.")
        self._finish(Result.SURRENDER)

    # ------------------------------------------------------------------ #
    # Femme Soule
    # ------------------------------------------------------------------ #
    def _ai_context(self, available: List[int]) -> AIContext:
        ov = self.override[BOSS]
        values = {i: self.effective_value(BOSS, ov if ov is not None else v) for i, v in enumerate(self.vials)}
        s = self.scaling
        return AIContext(
            level=self.level, vmin=s.vial_min, vmax=s.vial_max,
            boss_chaos=self.boss_chaos, boss_threshold=s.boss_threshold,
            player_chaos=self.player_chaos, player_threshold=s.player_threshold,
            available=list(available), values=values,
            known=set(self.known[BOSS].keys()), hand=card_engine.usable_ids(self, BOSS),
        )

    def _boss_cards(self) -> None:
        ai = FemmeAI(self.level, self.rng)
        used_any = False
        for plan in ai.plan_cards(self._ai_context([0, 1, 2][: len(self.vials)])):
            inst = card_engine.find(self.hands[BOSS], plan.card_id)
            if inst is None:
                continue
            res = card_engine.use_card(self, BOSS, inst.uid, plan.target)
            if res.ok:
                self.feed.append(res.message)
                used_any = True
        if used_any:
            self.say("boss_card")
            self.mood = "smug"

    # ------------------------------------------------------------------ #
    # Giải quyết lượt
    # ------------------------------------------------------------------ #
    def _resolve(self, choice: Optional[int]) -> None:
        available = list(range(len(self.vials)))
        player_gain = boss_gain = 0

        # --- người chơi uống trước ---
        if self.skip[PLAYER] or choice is None:
            self.feed.append("🧑 Bạn bỏ qua lượt uống.")
        else:
            raw = self.override[PLAYER] if self.override[PLAYER] is not None else self.vials[choice]
            player_gain = self.effective_value(PLAYER, raw)
            available.remove(choice)
            self.player_chaos += player_gain
            self.player_drinks += 1
            self.feed.append(f"🧑 Bạn uống **Ly {choice + 1}** → **+{player_gain}** Chaos")
            if self._check_end():
                return

        # --- Femme uống ---
        rule = self.rule_obj
        forced = self.bell or (rule is not None and rule.forces_boss_double)
        n = 0 if self.skip[BOSS] else min(len(available), 2 if forced else 1)
        if self.skip[BOSS]:
            self.feed.append("👩 Femme bỏ qua lượt uống.")
        ai = FemmeAI(self.level, self.rng)
        for _ in range(n):
            idx = ai.choose_vial(self._ai_context(available))
            available.remove(idx)
            raw = self.override[BOSS] if self.override[BOSS] is not None else self.vials[idx]
            gain = self.effective_value(BOSS, raw)
            boss_gain += gain
            self.boss_chaos += gain
            self.boss_drinks += 1
            self.feed.append(f"👩 Femme Soule uống **Ly {idx + 1}** → **+{gain}** Chaos")
            if self._check_end():
                return

        self._end_round(player_gain, boss_gain, forced and n > 1)

    def _check_end(self) -> bool:
        if self.player_chaos >= self.scaling.player_threshold:
            self._finish(Result.LOSE)
            return True
        if self.boss_chaos >= self.scaling.boss_threshold:
            self._finish(Result.WIN)
            return True
        return False

    def _finish(self, result: Result) -> None:
        self.result = result
        self.phase = Phase.FINISHED
        self.skip = {PLAYER: False, BOSS: False}
        if result == Result.WIN:
            self.mood = "defeat"
            self.say("win")
        elif result == Result.LOSE:
            self.mood = "victory"
            self.say("lose")
        else:
            self.mood = "victory"
            self.say("surrender")
        self.last_round = list(self.feed)
        self.feed = []
        self._touch()

    def _end_round(self, player_gain: int, boss_gain: int, boss_forced: bool) -> None:
        s = self.scaling
        lines = list(self.feed)
        # 1) hạn luật quỷ đang chạy
        if self.rule is not None:
            self.rule["remaining"] -= 1
            if self.rule["remaining"] <= 0:
                lines.append(f"😈 Luật Quỷ **{self.rule_obj.name}** đã tan biến.")
                self.rule = None
        # 2) luật quỷ mới sau mỗi N lần Femme uống
        triggered = False
        while self.rule_checks < self.boss_drinks // config.RULE_TRIGGER_EVERY:
            self.rule_checks += 1
            if not triggered and self.rng.random() < config.RULE_TRIGGER_CHANCE:
                triggered = self._trigger_rule(lines)
        # 3) rút bài
        for _ in range(config.DRAW_PER_ROUND):
            inst = card_engine.draw(self, PLAYER)
            if inst:
                lines.append(f"🃏 Bạn rút thêm bài: {card_engine.CARDS[inst.card_id].emoji} **{card_engine.CARDS[inst.card_id].name}**")
        if self.rng.random() < config.BOSS_DRAW_CHANCE:
            card_engine.draw(self, BOSS)
        # 4) chốt an toàn chống trận kéo dài
        if self.round >= config.MAX_ROUNDS:
            self.feed = lines
            rp = self.player_chaos / s.player_threshold
            rb = self.boss_chaos / s.boss_threshold
            lines.append("⏳ Đã đạt giới hạn số lượt — bên có Chaos/ngưỡng cao hơn sẽ gục.")
            self._finish(Result.WIN if rb > rp else Result.LOSE)
            return
        # 5) tâm trạng & thoại
        ratio_b = boss_gain / s.boss_threshold
        ratio_p = player_gain / s.player_threshold
        if boss_forced:
            self.mood = "confused"
        elif triggered:
            self.mood = "smug"
        elif ratio_b >= 0.3:
            self.mood = "angry"
        elif ratio_p >= 0.3:
            self.mood = "smug"
        else:
            self.mood = "happy" if boss_gain <= player_gain else "normal"
        if triggered:
            self.say("rule")
        elif self.boss_chaos / s.boss_threshold - self.player_chaos / s.player_threshold > 0.15:
            self.say("boss_disadvantage")
        else:
            self.say("turn")
        # 6) sang lượt mới
        self.last_round = lines
        self.feed = []
        self.round += 1
        self.phase = Phase.ARRANGE
        self.vials = self.gen_vials()
        self.known = {PLAYER: {}, BOSS: {}}
        self.skip = {PLAYER: False, BOSS: False}
        self.bell = False
        self.override = {PLAYER: None, BOSS: None}
        self.changes_left = s.changes_per_turn
        self._touch()

    def _trigger_rule(self, lines: List[str]) -> bool:
        rule = demonic_rules.pick_rule(self, self.rng, self.rule["id"] if self.rule else None)
        if rule is None:
            return False
        lines.append(f"😈 **LUẬT QUỶ: {rule.name}** — {rule.description}")
        if rule.on_activate is not None:
            msg = rule.on_activate(self)
            if msg:
                lines.append(msg)
        if rule.duration > 0:
            self.rule = {"id": rule.id, "remaining": rule.duration}
        return True

    # ------------------------------------------------------------------ #
    # Lưu / khôi phục (để resume sau khi bot restart)
    # ------------------------------------------------------------------ #
    def summary(self) -> Dict[str, Any]:
        return dict(
            level=self.level, turns=self.round,
            player_chaos=self.player_chaos, player_threshold=self.scaling.player_threshold,
            boss_chaos=self.boss_chaos, boss_threshold=self.scaling.boss_threshold,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION, "user_id": self.user_id, "level": self.level,
            "scaling": self.scaling.to_dict(), "round": self.round, "phase": self.phase.value,
            "result": self.result.value if self.result else None,
            "player_chaos": self.player_chaos, "boss_chaos": self.boss_chaos,
            "player_drinks": self.player_drinks, "boss_drinks": self.boss_drinks,
            "rule_checks": self.rule_checks, "vials": self.vials,
            "known": {o: {str(k): v for k, v in d.items()} for o, d in self.known.items()},
            "changes_left": self.changes_left,
            "hands": {o: [{"uid": i.uid, "card_id": i.card_id, "consumed": i.consumed} for i in h]
                      for o, h in self.hands.items()},
            "next_uid": self.next_uid, "rule": self.rule, "skip": self.skip, "bell": self.bell,
            "override": self.override, "feed": self.feed, "last_round": self.last_round,
            "speech": self.speech, "mood": self.mood, "recent": self.recent,
            "version": self.version, "started_at": self.started_at,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any], rng: Optional[random.Random] = None) -> "Battle":
        if d.get("schema") != SCHEMA_VERSION:
            raise ValueError("Phiên bản dữ liệu trận đấu không tương thích.")
        b = cls(d["user_id"], d["level"], rng)
        b.scaling = Scaling.from_dict(d["scaling"])
        b.round = int(d["round"])
        b.phase = Phase(d["phase"])
        b.result = Result(d["result"]) if d.get("result") else None
        for k in ("player_chaos", "boss_chaos", "player_drinks", "boss_drinks", "rule_checks",
                  "changes_left", "next_uid", "version"):
            setattr(b, k, int(d[k]))
        b.vials = [int(v) for v in d["vials"]]
        b.known = {o: {int(k): int(v) for k, v in dd.items()} for o, dd in d["known"].items()}
        b.hands = {o: [CardInstance(int(i["uid"]), i["card_id"], bool(i["consumed"])) for i in h]
                   for o, h in d["hands"].items()}
        b.rule = d.get("rule")
        b.skip = {k: bool(v) for k, v in d["skip"].items()}
        b.bell = bool(d["bell"])
        b.override = {k: (None if v is None else int(v)) for k, v in d["override"].items()}
        b.feed, b.last_round = list(d["feed"]), list(d["last_round"])
        b.speech, b.mood, b.recent = d["speech"], d["mood"], list(d["recent"])
        b.started_at = float(d["started_at"])
        if len(b.vials) != config.VIAL_COUNT or any(c.card_id not in card_engine.CARDS for h in b.hands.values() for c in h):
            raise ValueError("Dữ liệu trận đấu bị hỏng.")
        if b.rule and demonic_rules.get(b.rule["id"]) is None:
            b.rule = None
        return b
