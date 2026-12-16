import asyncio
import json
import os
import random
import tempfile
import unittest

from core.battle import Battle
from core.manager import AlreadyInBattle, GameManager
from database.manager import Database

SUM = dict(level=1, turns=3, player_chaos=4, player_threshold=10, boss_chaos=11, boss_threshold=10)


class DBTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "t.db")
        self.db = Database(self.path)
        await self.db.connect()

    async def asyncTearDown(self):
        await self.db.close()
        self.dir.cleanup()

    async def test_level_flow_and_persistence(self):
        p = await self.db.get_or_create_player(42)
        self.assertEqual((p.level, p.best_level), (1, 1))
        o = await self.db.record_result(42, "win", SUM)
        self.assertEqual((o.old_level, o.new_level, o.best_level), (1, 2, 2))
        await self.db.record_result(42, "win", SUM)
        o = await self.db.record_result(42, "lose", SUM)
        self.assertEqual((o.new_level, o.best_level, o.total_wins, o.total_losses), (2, 3, 2, 1))
        await self.db.record_result(42, "surrender", SUM)
        o = await self.db.record_result(42, "lose", SUM)
        self.assertEqual(o.new_level, 1)
        o = await self.db.record_result(42, "lose", SUM)
        self.assertEqual(o.new_level, 1)           # sàn Lv.1
        # restart
        await self.db.close()
        self.db = Database(self.path)
        await self.db.connect()
        p = await self.db.get_player(42)
        self.assertEqual((p.level, p.best_level, p.total_wins, p.total_losses), (1, 3, 2, 4))
        self.assertEqual(len(await self.db.history(42, 50)), 6)
        st = await self.db.stats(42)
        self.assertEqual(st["games"], 6)
        self.assertEqual(st["streak_kind"], "loss")

    async def test_leaderboard_and_rank(self):
        for uid, wins in ((1, 3), (2, 1), (3, 0)):
            await self.db.get_or_create_player(uid)
            for _ in range(wins):
                await self.db.record_result(uid, "win", SUM)
        await self.db.record_result(3, "lose", SUM)
        lb = await self.db.leaderboard(10)
        self.assertEqual([r.user_id for r in lb], [1, 2, 3])
        self.assertEqual(await self.db.get_rank(2), 2)

    async def test_concurrent_results_are_atomic(self):
        await self.db.get_or_create_player(7)
        await asyncio.gather(*[self.db.record_result(7, "win", SUM) for _ in range(25)])
        p = await self.db.get_player(7)
        self.assertEqual((p.level, p.total_wins), (26, 25))

    async def test_manager_single_battle_and_resume(self):
        gm = GameManager(self.db)
        s, resumed = await gm.start(5, 1, 1, "Tester")
        self.assertFalse(resumed)
        with self.assertRaises(AlreadyInBattle):
            await gm.start(5, 1, 1, "Tester")
        s.battle.lock_in()
        await gm.save(s)
        gm.release(s)                       # mô phỏng view timeout
        gm2 = GameManager(self.db)          # mô phỏng bot restart
        s2, resumed = await gm2.start(5, 1, 1, "Tester")
        self.assertTrue(resumed)
        self.assertEqual(s2.battle.phase.value, "choose")
        self.assertEqual(s2.battle.vials, s.battle.vials)
        # kết thúc -> ghi DB + xóa trận lưu
        s2.battle.surrender()
        o = await gm2.finish(s2)
        self.assertEqual(o.result, "surrender")
        self.assertIsNone(await self.db.load_active(5))
        s3, resumed = await gm2.start(5, 1, 1, "Tester")
        self.assertFalse(resumed)

    async def test_concurrent_starts_create_one_battle(self):
        gm = GameManager(self.db)
        res = await asyncio.gather(*[gm.start(9, 1, 1, "x") for _ in range(10)], return_exceptions=True)
        ok = [r for r in res if not isinstance(r, Exception)]
        self.assertEqual(len(ok), 1)
        self.assertTrue(all(isinstance(r, AlreadyInBattle) for r in res if isinstance(r, Exception)))

    async def test_corrupt_saved_battle_is_discarded(self):
        await self.db.save_active(11, 1, 1, 1, "{not json")
        gm = GameManager(self.db)
        s, resumed = await gm.start(11, 1, 1, "x")
        self.assertFalse(resumed)

    async def test_finished_unrecorded_battle_is_recorded_on_next_start(self):
        b = Battle.new(12, 1, random.Random(1)); b.surrender()
        await self.db.save_active(12, 1, 1, 1, json.dumps(b.to_dict()))
        gm = GameManager(self.db)
        s, resumed = await gm.start(12, 1, 1, "x")
        self.assertFalse(resumed)
        self.assertEqual((await self.db.get_player(12)).total_losses, 1)

    async def test_surrender_saved_after_restart(self):
        gm = GameManager(self.db)
        s, _ = await gm.start(13, 1, 1, "x"); gm.release(s)
        gm2 = GameManager(self.db)
        battle, outcome = await gm2.surrender_saved(13)
        self.assertEqual(outcome.result, "surrender")
        self.assertIsNone(await gm2.surrender_saved(13))


if __name__ == "__main__":
    unittest.main()
