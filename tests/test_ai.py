import random
import unittest

from core.ai_engine import AIContext, FemmeAI, get_style


def ctx(**kw):
    base = dict(level=1, vmin=1, vmax=9, boss_chaos=0, boss_threshold=10, player_chaos=0, player_threshold=10,
                available=[0, 1, 2], values={0: 8, 1: 3, 2: 5}, known=set(), hand=[])
    base.update(kw)
    return AIContext(**base)


class AITests(unittest.TestCase):
    def test_style_progression(self):
        noises = [get_style(l).noise for l in (1, 11, 26, 51, 101)]
        self.assertEqual(noises, sorted(noises, reverse=True))
        self.assertEqual(get_style(101).noise, 0)

    def test_nightmare_picks_lowest_almost_always(self):
        ai = FemmeAI(150, random.Random(1))
        picks = [ai.choose_vial(ctx(level=150)) for _ in range(400)]
        self.assertGreater(picks.count(1) / 400, 0.9)

    def test_beginner_is_worse_than_nightmare(self):
        def avg(level):
            ai = FemmeAI(level, random.Random(2))
            return sum(ctx_val[ai.choose_vial(ctx(level=level))] for _ in range(1500)) / 1500
        ctx_val = {0: 8, 1: 3, 2: 5}
        self.assertGreater(avg(1), avg(150))

    def test_avoids_lethal_when_known(self):
        ai = FemmeAI(150, random.Random(3))
        c = ctx(level=150, boss_chaos=8, boss_threshold=10, values={0: 1, 1: 9, 2: 5}, known={0, 1, 2}, available=[0, 1])
        for _ in range(200):
            self.assertEqual(ai.choose_vial(c), 0)

    def test_random_never_picks_known_lethal_if_safe_exists(self):
        ai = FemmeAI(1, random.Random(4))
        ai.style = type(ai.style)(**{**ai.style.__dict__, "epsilon": 1.0, "noise": 0.0})
        c = ctx(boss_chaos=8, values={0: 1, 1: 9, 2: 5}, available=[0, 1])
        for _ in range(100):
            self.assertEqual(ai.choose_vial(c), 0)

    def test_single_and_empty(self):
        ai = FemmeAI(1, random.Random(5))
        self.assertEqual(ai.choose_vial(ctx(available=[2])), 2)
        with self.assertRaises(ValueError):
            ai.choose_vial(ctx(available=[]))

    def test_card_planning(self):
        ai = FemmeAI(150, random.Random(6))
        # nightmare nhìn thấu -> không cần Check
        self.assertFalse(any(p.card_id == "check" for p in ai.plan_cards(ctx(level=150, hand=["check"]))))
        ai = FemmeAI(60, random.Random(6))
        plans = [ai.plan_cards(ctx(level=60, hand=["check"])) for _ in range(30)]
        self.assertTrue(any(p for p in plans))
        # sắp gục + toàn ly nặng -> dùng Breakthrough
        danger = ctx(level=150, boss_chaos=8, values={0: 9, 1: 9, 2: 9}, hand=["breakthrough"])
        self.assertEqual([p.card_id for p in ai.plan_cards(danger)], ["breakthrough"])
        self.assertEqual(ai.plan_cards(ctx(hand=[])), [])

    def test_situation(self):
        ai = FemmeAI(1)
        self.assertEqual(ai.situation(ctx(boss_chaos=8, player_chaos=1)), "losing")
        self.assertEqual(ai.situation(ctx(boss_chaos=1, player_chaos=8)), "winning")
        self.assertEqual(ai.situation(ctx()), "even")


if __name__ == "__main__":
    unittest.main()
