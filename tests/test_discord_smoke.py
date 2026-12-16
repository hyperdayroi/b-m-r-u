"""Smoke test tầng Discord với discord.py THẬT (tự skip nếu chưa cài). Không cần token/mạng."""
import os
import random
import tempfile
import unittest

try:
    import discord
    from discord.ext import commands
    HAVE = hasattr(discord, "__version__")
except ImportError:  # pragma: no cover
    HAVE = False


class _Resp:
    async def defer(self):
        pass


class _Inter:
    def __init__(self, uid):
        self.user = type("U", (), {"id": uid})()
        self.response = _Resp()
        self.edits, self.sent = [], []
        outer = self

        class F:
            async def send(self, text, ephemeral=False):
                outer.sent.append(text)
        self.followup = F()

    async def edit_original_response(self, **kw):
        self.edits.append(kw)


def embed_size(e):
    n = len(e.title or "") + len(e.description or "") + len(e.footer.text or "")
    for f in e.fields:
        assert len(f.value) <= 1024 and len(f.name) <= 256, (f.name, len(f.value))
        n += len(f.name) + len(f.value)
    return n


@unittest.skipUnless(HAVE, "discord.py chưa cài")
class DiscordSmoke(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import config
        self.tmp = tempfile.TemporaryDirectory()
        config.DB_PATH = os.path.join(self.tmp.name, "t.db")

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_bot_loads_all_cogs_and_commands(self):
        import main
        bot = main.GoddessBot()
        await bot.setup_hook()
        try:
            for name in ("goddess", "goddess start", "goddess profile", "goddess stats", "goddess leaderboard",
                         "goddess help", "goddess surrender", "goddess history", "GODDESS START", "gd s"):
                self.assertIsNotNone(bot.get_command(name), name)
            msg = type("M", (), {"content": "m!GODDESS start"})()
            self.assertEqual(main.get_prefix(bot, msg), "m!")
            msg2 = type("M", (), {"content": "hello"})()
            self.assertEqual(main.get_prefix(bot, msg2), "M!")
            self.assertTrue(bot.intents.message_content)
        finally:
            await bot.db.close()

    async def test_view_flow_with_real_discord_objects(self):
        from core.manager import GameManager
        from database.manager import Database
        from ui import embeds
        from ui.battle_view import BattleView

        db = Database(os.path.join(self.tmp.name, "v.db"))
        await db.connect()
        gm = GameManager(db)
        s, _ = await gm.start(77, 1, 1, "Tester")
        s.battle.rng = random.Random(4)
        v = BattleView(gm, s)
        rng = random.Random(1)
        for _ in range(500):
            if s.closed:
                break
            e, files = embeds.battle_embed(s.battle, "Tester")
            self.assertLessEqual(embed_size(e), 6000)
            self.assertLessEqual(len(v.children), 25)
            btn = rng.choice([c for c in v.children if not c.disabled and c.label != "Hủy"])
            self.assertIsNotNone(btn.callback)
            await btn.callback(_Inter(77))
        self.assertTrue(s.closed)
        e, _ = embeds.result_embed(s.battle, None, "Tester")
        self.assertLessEqual(embed_size(e), 6000)
        i = _Inter(77)
        await v.children[0].callback(i)
        self.assertTrue(i.sent)
        await db.close()

    async def test_other_player_cannot_click(self):
        from core.manager import GameManager
        from database.manager import Database
        from ui.battle_view import BattleView

        db = Database(os.path.join(self.tmp.name, "o.db"))
        await db.connect()
        gm = GameManager(db)
        s, _ = await gm.start(1, 1, 1, "A")
        v = BattleView(gm, s)
        sent = []

        class R:
            async def send_message(self, text, ephemeral=False):
                sent.append(text)
        i = _Inter(2)
        i.response = R()
        self.assertFalse(await v.interaction_check(i))
        self.assertTrue(sent)
        j = _Inter(1)
        self.assertTrue(await v.interaction_check(j))
        await db.close()

    async def test_embeds_for_all_screens(self):
        from database.manager import PlayerRecord
        from ui import embeds
        rec = PlayerRecord(1, 5, 4, 3, 7, "2026-01-01T00:00:00+00:00", None)
        embeds.profile_embed("x", rec, 1)
        embeds.stats_embed("x", rec, dict(games=1, avg_turns=2.0, max_turns=3, max_level_played=4, streak=1, streak_kind="win"))
        embeds.leaderboard_embed([rec], {})
        embeds.leaderboard_embed([], {})
        embeds.history_embed("x", [])
        embeds.help_embed("M!")


if __name__ == "__main__":
    unittest.main()
