import unittest

import config
from core import level_system as ls


class LevelSystemTests(unittest.TestCase):
    def test_win_lose_and_floor(self):
        self.assertEqual(ls.next_level(1, "win"), 2)
        self.assertEqual(ls.next_level(5, "lose"), 4)
        self.assertEqual(ls.next_level(1, "lose"), 1)
        self.assertEqual(ls.next_level(1, "surrender"), 1)
        self.assertEqual(ls.next_level(10**6, "win"), 10**6 + 1)   # không giới hạn trên
        with self.assertRaises(ValueError):
            ls.next_level(3, "draw")

    def test_scaling_monotonic_and_distinct_thresholds(self):
        prev = ls.get_scaling(1)
        self.assertEqual((prev.player_threshold, prev.boss_threshold), (10, 10))
        for lv in range(2, 300):
            s = ls.get_scaling(lv)
            self.assertGreaterEqual(s.player_threshold, prev.player_threshold)
            self.assertGreater(s.boss_threshold, prev.boss_threshold)
            self.assertLess(s.vial_min, s.vial_max)
            self.assertGreaterEqual(s.changes_per_turn, 0)
            prev = s
        for lv in (2, 9, 56, 200):
            s = ls.get_scaling(lv)
            self.assertNotEqual(s.player_threshold, s.boss_threshold)

    def test_matches_reference_screenshots(self):
        self.assertEqual(config.player_threshold(9), 49)
        self.assertEqual(config.player_threshold(56), 280)
        self.assertEqual(config.boss_threshold(56), 550)
        self.assertEqual(config.boss_threshold(9), 89)

    def test_style_bands(self):
        names = {1: "Beginner", 10: "Beginner", 11: "Tactical", 25: "Tactical", 26: "Advanced",
                 50: "Advanced", 51: "Expert", 100: "Expert", 101: "Nightmare", 5000: "Nightmare"}
        for lv, n in names.items():
            self.assertEqual(ls.style_for_level(lv)["name"], n, lv)


if __name__ == "__main__":
    unittest.main()
