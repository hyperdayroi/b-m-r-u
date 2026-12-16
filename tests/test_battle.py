import json
import random
import unittest

import config
from core import card_engine, demonic_rules, dialogue
from core.battle import Battle
from core.types import BOSS, PLAYER, InvalidAction, Phase, Result


def fresh(level=1, seed=0):
    return Battle.new(1, level, random.Random(seed))


def give(b, owner, card_id):
    inst = card_engine.CardInstance(b.next_uid, card_id)
    b.next_uid += 1
    b.hands[owner].append(inst)
    return inst


class BattleFlowTests(unittest.TestCase):
    def test_initial_state(self):
        b = fresh()
        self.assertEqual((b.phase, b.round, b.player_chaos, b.boss_chaos), (Phase.ARRANGE, 1, 0, 0))
        self.assertEqual(len(b.vials), 3)
        self.assertEqual(len(b.hands[PLAYER]), config.HAND_START)
        self.assertEqual(b.changes_left, 2)

    def test_phase_order_enforced(self):
        b = fresh()
        with self.assertRaises(InvalidAction):
            b.start_action()
        with self.assertRaises(InvalidAction):
            b.drink(0)
        b.lock_in()
        with self.assertRaises(InvalidAction):
            b.lock_in()
        with self.assertRaises(InvalidAction):
            b.change_vials()
        b.start_action()
        self.assertEqual(b.phase, Phase.DRINK)
        with self.assertRaises(InvalidAction):
            b.drink(7)
        b.drink(0)

    def test_change_limit(self):
        b = fresh()
        b.change_vials(); b.change_vials()
        with self.assertRaises(InvalidAction):
            b.change_vials()

    def test_lock_in_preserves_multiset(self):
        b = fresh()
        before = sorted(b.vials)
        b.lock_in()
        self.assertEqual(sorted(b.vials), before)

    def test_player_loses_first_and_battle_ends_immediately(self):
        b = fresh()
        b.lock_in(); b.start_action()
        b.player_chaos = b.scaling.player_threshold - 1
        b.vials = [9, 9, 9]
        b.drink(0)
        self.assertEqual((b.phase, b.result), (Phase.FINISHED, Result.LOSE))
        self.assertEqual(b.boss_chaos, 0)  # Femme không kịp uống
        for fn in (b.lock_in, b.start_action, b.change_vials, lambda: b.drink(0), b.surrender):
            with self.assertRaises(InvalidAction):
                fn()

    def test_boss_collapse_means_player_win(self):
        b = fresh()
        b.lock_in(); b.start_action()
        b.boss_chaos = b.scaling.boss_threshold - 1
        b.vials = [1, 1, 1]
        b.drink(0)
        self.assertEqual(b.result, Result.WIN)
        self.assertGreaterEqual(b.boss_chaos, b.scaling.boss_threshold)

    def test_thresholds_are_separate(self):
        b = fresh(level=20)
        self.assertNotEqual(b.scaling.player_threshold, b.scaling.boss_threshold)
        b.player_chaos = b.scaling.player_threshold - 1   # chưa gục
        b.boss_chaos = b.scaling.player_threshold + 5     # vượt ngưỡng người chơi nhưng chưa tới ngưỡng boss
        self.assertFalse(b._check_end())

    def test_surrender(self):
        b = fresh()
        b.surrender()
        self.assertEqual(b.result, Result.SURRENDER)

    def test_serialization_roundtrip(self):
        b = fresh(level=7, seed=3)
        b.lock_in()
        give(b, PLAYER, "check")
        b.use_card(b.hands[PLAYER][-1].uid, 1)
        data = json.loads(json.dumps(b.to_dict()))
        c = Battle.from_dict(data, random.Random(9))
        self.assertEqual(c.to_dict(), b.to_dict())
        data["schema"] = 99
        with self.assertRaises(ValueError):
            Battle.from_dict(data)

    def test_round_cap_terminates(self):
        b = fresh()
        b.round = config.MAX_ROUNDS
        b.lock_in()
        b.skip[PLAYER] = True
        b.start_action()
        self.assertTrue(b.finished)


class CardTests(unittest.TestCase):
    def test_check_reveals_true_value_privately(self):
        b = fresh(); b.lock_in()
        inst = give(b, PLAYER, "check")
        res = b.use_card(inst.uid, 2)
        self.assertIn(str(b.vials[2]), res.private)
        self.assertEqual(b.known[PLAYER][2], b.vials[2])
        self.assertTrue(inst.consumed)
        with self.assertRaises(InvalidAction):      # đã hết hiệu lực
            b.use_card(inst.uid, 1)

    def test_check_needs_hidden_phase_and_valid_target(self):
        b = fresh()
        inst = give(b, PLAYER, "check")
        with self.assertRaises(InvalidAction):
            b.use_card(inst.uid, 0)
        b.lock_in()
        with self.assertRaises(InvalidAction):
            b.use_card(inst.uid, 5)

    def test_resetting_shot_changes_set(self):
        b = fresh(level=50, seed=5)
        old = list(b.vials)
        inst = give(b, PLAYER, "resetting_shot")
        b.use_card(inst.uid)
        self.assertNotEqual(b.vials, old)

    def test_min_chaos_condition(self):
        b = fresh()
        inst = give(b, PLAYER, "breakthrough")
        with self.assertRaises(InvalidAction):
            b.use_card(inst.uid)
        b.player_chaos = 2
        b.use_card(inst.uid)
        self.assertTrue(b.skip[PLAYER])

    def test_breakthrough_skips_player_drink(self):
        b = fresh(); b.player_chaos = 3
        b.use_card(give(b, PLAYER, "breakthrough").uid)
        b.lock_in()
        self.assertTrue(b.start_action())      # tự giải quyết, không cần chọn ly
        self.assertEqual(b.player_chaos, 3)
        self.assertEqual(b.round, 2)

    def test_bell_forces_two_drinks(self):
        b = fresh(level=5); b.lock_in()
        b.use_card(give(b, PLAYER, "bell_of_confusion").uid)
        b.start_action()
        b.vials = [2, 2, 2]
        before = b.boss_drinks
        b.drink(0)
        if not b.finished:
            self.assertEqual(b.boss_drinks - before, 2)

    def test_heaven_or_hell_sets_value(self):
        b = fresh(level=3); b.player_chaos = 2
        b.use_card(give(b, PLAYER, "heaven_or_hell").uid)
        self.assertIn(b.override[PLAYER], (b.scaling.vial_min, b.scaling.vial_max))

    def test_cards_blocked_by_rule(self):
        b = fresh(); b.rule = {"id": "silent_bell", "remaining": 2}
        with self.assertRaises(InvalidAction):
            b.use_card(give(b, PLAYER, "resetting_shot").uid)

    def test_hand_cap_and_draw(self):
        b = fresh()
        for _ in range(20):
            card_engine.draw(b, PLAYER)
        self.assertLessEqual(len([i for i in b.hands[PLAYER] if not i.consumed]), config.HAND_MAX)

    def test_cannot_use_other_players_or_unknown_card(self):
        b = fresh()
        with self.assertRaises(InvalidAction):
            b.use_card(99999)


class RuleTests(unittest.TestCase):
    def test_rule_triggers_after_three_boss_drinks_and_expires(self):
        old = config.RULE_TRIGGER_CHANCE
        config.RULE_TRIGGER_CHANCE = 1.0
        try:
            b = fresh(level=50, seed=11)
            b.boss_drinks = 3
            lines = []
            b.rule_checks = 0
            b._end_round(1, 1, False)
            self.assertEqual(b.rule_checks, 1)
            if b.rule:
                n = b.rule["remaining"]
                b.boss_drinks = 3   # không có mốc mới
                b._end_round(0, 0, False)
                self.assertEqual(b.rule["remaining"] if b.rule else 0, max(0, n - 1))
        finally:
            config.RULE_TRIGGER_CHANCE = old

    def test_all_rules_produce_sane_values(self):
        b = fresh(level=30)
        for r in demonic_rules.RULES:
            b.rule = {"id": r.id, "remaining": max(1, r.duration)}
            for owner in (PLAYER, BOSS):
                for raw in (b.scaling.vial_min, b.scaling.vial_max):
                    v = b.effective_value(owner, raw)
                    self.assertIsInstance(v, int)
                    self.assertGreaterEqual(v, 0)

    def test_inversion(self):
        b = fresh(); b.rule = {"id": "inversion", "remaining": 1}
        self.assertEqual(b.effective_value(PLAYER, 1), 9)
        self.assertEqual(b.effective_value(PLAYER, 9), 1)

    def test_frozen_cups_blocks_change(self):
        b = fresh(); b.rule = {"id": "frozen_cups", "remaining": 2}
        with self.assertRaises(InvalidAction):
            b.change_vials()


class FuzzTests(unittest.TestCase):
    """Chơi ngẫu nhiên hàng trăm trận: luôn kết thúc, không exception, không trạng thái lỗi."""

    def play(self, level, seed):
        rng = random.Random(seed)
        b = Battle.new(1, level, random.Random(seed + 1))
        steps = 0
        while not b.finished:
            steps += 1
            self.assertLess(steps, 5000)
            if rng.random() < 0.3:
                try:
                    b.change_vials()
                except InvalidAction:
                    pass
            if b.phase == Phase.ARRANGE:
                self._maybe_card(b, rng)
                b.lock_in()
            if b.phase == Phase.CHOOSE:
                self._maybe_card(b, rng)
                if b.start_action():
                    continue
            if b.phase == Phase.DRINK:
                b.drink(rng.randrange(3))
            # bất biến
            self.assertGreaterEqual(b.player_chaos, 0)
            self.assertGreaterEqual(b.boss_chaos, 0)
            if not b.finished:
                self.assertLess(b.player_chaos, b.scaling.player_threshold)
                self.assertLess(b.boss_chaos, b.scaling.boss_threshold)
            Battle.from_dict(json.loads(json.dumps(b.to_dict())))
        self.assertIsNotNone(b.result)
        return b

    def _maybe_card(self, b, rng):
        for inst in list(b.hands[PLAYER]):
            if inst.consumed or rng.random() > 0.4:
                continue
            tgt = rng.randrange(3) if card_engine.CARDS[inst.card_id].needs_target else None
            try:
                b.use_card(inst.uid, tgt)
            except InvalidAction:
                pass

    def test_fuzz(self):
        wins = 0
        for i in range(300):
            lv = [1, 2, 5, 10, 30, 60, 120][i % 7]
            wins += self.play(lv, i).result == Result.WIN
        self.assertGreater(wins, 0)

    def test_random_player_win_rate_reasonable_at_level_1(self):
        w = sum(self.play(1, 1000 + i).result == Result.WIN for i in range(300))
        self.assertTrue(0.15 < w / 300 < 0.85, w / 300)

    def test_difficulty_increases(self):
        def rate(lv):
            return sum(self.play(lv, 5000 + i).result == Result.WIN for i in range(200)) / 200
        self.assertGreater(rate(1), rate(150))


class DialogueTests(unittest.TestCase):
    def test_no_immediate_repeat(self):
        rng = random.Random(1); recent = []
        last = None
        for _ in range(200):
            line = dialogue.pick("turn", rng, recent)
            self.assertNotEqual(line, last)
            last = line

    def test_all_categories_nonempty(self):
        for cat in ("start", "turn", "player_card", "boss_card", "boss_disadvantage", "win", "lose",
                    "high_level", "rule", "surrender"):
            self.assertGreaterEqual(len(dialogue.LINES[cat]), 2)


if __name__ == "__main__":
    unittest.main()
