"""Sound effects (sfx.py) and the Super Saiyan aura (effects.Aura)."""

import os
import random
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import sfx
from combat import CombatSystem
from effects import Aura
from saiyan import Saiyan
from utils.config import Config
from average_stats import steady_module_fixtures

setUpModule, tearDownModule = steady_module_fixtures()

HAS_SOUNDS = os.path.isdir(os.path.join(os.path.dirname(__file__), "..", "Sounds", "sfx"))


@unittest.skipUnless(HAS_SOUNDS, "Sounds/sfx not installed (setup.sh)")
class SoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        try:
            pygame.mixer.init()
        except pygame.error:
            raise unittest.SkipTest("no audio device")
        sfx.reset()

    def setUp(self):
        sfx.reset()

    def test_a_group_plays_one_of_its_files(self):
        self.assertIn(sfx.play("melee"), ("melee-1", "melee-2"))
        self.assertEqual(sfx.play("ko"), "ko")

    def test_the_same_sound_is_not_repeated_at_once(self):
        self.assertIsNotNone(sfx.play("block"))
        self.assertIsNone(sfx.play("block"))  # a moment later: skipped

    def test_unknown_sounds_do_nothing(self):
        self.assertIsNone(sfx.play("no-such-sound"))

    def test_voices(self):
        self.assertEqual(sfx.voice_of("vegeta"), "voice-vegeta")
        self.assertIn(sfx.voice_of("vegito"), ("voice-adultgoku", "voice-vegeta"))
        self.assertIsNone(sfx.voice_of("cell_perfect"))
        self.assertTrue(sfx.play("voice-adultgoku", 0.5).startswith("voice-adultgoku-"))

    def test_sounds_leave_the_fights_random_numbers_alone(self):
        random.seed(7)
        expected = [random.random() for _ in range(3)]
        random.seed(7)
        sfx.play("melee")
        sfx.shout("vegito")
        self.assertEqual([random.random() for _ in range(3)], expected)


@unittest.skipUnless(HAS_SOUNDS, "Sounds/sfx not installed (setup.sh)")
class AuraSoundTests(unittest.TestCase):
    """The aura's sound goes on as long as the player is transformed, in the
    real main loop."""

    def setUp(self):
        from game import Game
        from menu import Menu
        Config.init()
        self.game = Game((1200, 540), "test", fullscreen=False)
        if not pygame.mixer.get_init():
            self.skipTest("no audio device")
        sfx.reset()
        self.addCleanup(sfx.reset)
        self.game.menu = Menu(self.game.resolution)
        self.game.menu.selected_character = "goku"
        self.game.menu.selected_allies = []
        self.game.start_story()
        self.player = self.game.character
        self.player.max_ki = self.player.ki = 10 ** 6

    def frames(self, count=3):
        for _ in range(count):
            self.game.loop_once([])

    def go_super(self):
        self.player.hp = self.player.max_hp = 10 ** 6
        self.player.set_form("ssj")
        self.frames()

    def test_it_lasts_from_the_transformation_to_the_return_to_normal(self):
        self.frames()
        self.assertEqual(sfx.looping(), set())
        self.go_super()
        channel = sfx._loops["aura"]
        self.frames(200)
        self.assertIs(sfx._loops["aura"], channel)  # the same one, not restarted
        self.assertTrue(channel.get_busy())
        self.player.revert()
        self.frames()
        self.assertEqual(sfx.looping(), set())

    def test_it_starts_with_the_transformation(self):
        self.assertTrue(self.player.transform())
        self.frames(1)
        self.assertEqual(sfx.looping(), {"aura"})

    def test_it_stops_when_the_ki_runs_out(self):
        self.go_super()
        self.player.ki = 0
        self.frames()
        self.assertEqual(sfx.looping(), set())

    def test_it_stops_when_knocked_out(self):
        self.go_super()
        self.player.hp = 0
        self.frames()
        self.assertEqual(sfx.looping(), set())

    def test_it_stops_while_paused_and_comes_back(self):
        self.go_super()
        self.game.quit_prompt.is_open = True
        self.frames()
        self.assertEqual(sfx.looping(), set())
        self.game.quit_prompt.is_open = False
        self.frames()
        self.assertEqual(sfx.looping(), {"aura"})

    def test_it_stops_in_the_menu(self):
        self.go_super()
        self.game.back_to_menu()
        self.frames()
        self.assertEqual(sfx.looping(), set())

    def test_an_npcs_transformation_does_not_loop(self):
        npc = self.game.map_manager.get_map().npcs[0]
        npc.power_up()
        self.frames()
        self.assertEqual(sfx.looping(), set())


class AuraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))
        if not Aura.frames():
            raise unittest.SkipTest("Vegeta's effects sheet not installed (setup.sh)")

    def fight(self, name):
        player = Saiyan(200, 200, False, name)
        player.update()
        return player, CombatSystem(player, (1200, 540))

    def run_frames(self, player, combat, frames):
        for _ in range(frames):
            player.update_action()
            combat.update([], [])

    def test_every_super_saiyan_transformation_has_the_aura(self):
        for name in ("goku", "vegeta", "vegito", "gohan", "trunks", "goten", "kid_trunks"):
            with self.subTest(character=name):
                player, combat = self.fight(name)
                player.ki = player.max_ki
                self.assertTrue(player.transform())
                self.run_frames(player, combat, 1)
                auras = [e for e in combat.effects if isinstance(e, Aura)]
                if name == "goku":
                    # Painted in his transformation sprites: not twice, not
                    # after either
                    self.assertEqual(auras, [])
                    for _ in range(400):
                        self.run_frames(player, combat, 1)
                        self.assertFalse([e for e in combat.effects if isinstance(e, Aura)])
                    self.assertTrue(player.is_super)
                    continue
                self.assertEqual(len(auras), 1)
                aura = auras[0]
                # Around the fighter, behind it (the lower sprite is drawn in front)
                drawn = aura.rect.move(aura.image_offset())
                self.assertTrue(drawn.colliderect(player.rect))
                self.assertGreater(drawn.height, player.image.get_height())
                self.assertLess(aura.rect.bottom, player.rect.bottom)
                # It fades once the transformation is over
                self.run_frames(player, combat, 400)
                self.assertNotIn(aura, combat.effects)

    def test_only_saiyans_and_cell_have_the_aura(self):
        import roster
        others = {"piccolo", "krillin", "tien", "yamcha", "android13", "android16", "android17", "android18",
                  "android19", "android20", "cell_jr", "frieza", "cooler", "buu", "super_buu", "super_buu_gotenks",
                  "super_buu_gohan", "kid_buu", "babidi", "puipui", "yakon", "yamu", "dabura", "olibu", "pikkon"}
        for name in roster.characters():
            with self.subTest(character=name):
                player, combat = self.fight(name)
                self.run_frames(player, combat, 1)
                player.power_up()
                with patch("combat.sfx.keep_looping") as loop:
                    self.run_frames(player, combat, 1)
                auras = [e for e in combat.effects if isinstance(e, Aura)]
                self.assertEqual(bool(auras), name not in others)
                self.assertEqual(loop.called, name not in others)

    def test_piccolo_takes_off_his_cape_without_aura_nor_ki_drain(self):
        player, combat = self.fight("piccolo")
        player.ki = player.max_ki
        self.run_frames(player, combat, 1)
        self.assertTrue(player.transform())
        with patch("combat.sfx.keep_looping") as loop, patch("combat.sfx.play") as play:
            for _ in range(400):
                self.run_frames(player, combat, 1)
                self.assertFalse([e for e in combat.effects if isinstance(e, Aura)])
        loop.assert_not_called()
        self.assertNotIn("aura", [call.args[0] for call in play.call_args_list])
        self.assertEqual(player.form, "ssj")
        self.assertTrue(player.powered_up)  # he keeps the strength
        player.ki = 30
        combat._update_ki([], 2)
        self.assertGreater(player.ki, 30)  # it even comes back
        player.ki = 0
        combat._update_ki([], 0)
        self.assertEqual(player.form, "ssj")  # and he never reverts by itself

    def test_super_saiyans_still_burn_ki(self):
        player, combat = self.fight("vegeta")
        player.set_form("ssj")
        player.ki = 30
        combat._update_ki([], 2)
        self.assertLess(player.ki, 30)

    def test_goku_has_one_aura_for_every_level(self):
        for start, level in (("base", 1), ("ssj", 1), ("ssj3", 0)):
            with self.subTest(start=start, level=level):
                player, combat = self.fight("goku")
                player.set_form(start)
                player.selected_level = level
                player.ki = player.max_ki
                self.run_frames(player, combat, 1)
                self.assertTrue(player.transform())
                for _ in range(400):
                    self.run_frames(player, combat, 1)
                    self.assertFalse([e for e in combat.effects if isinstance(e, Aura)])

    def test_the_transformation_sounds_once(self):
        player, combat = self.fight("gohan")
        player.ki = player.max_ki
        with patch("combat.sfx.play") as play:
            player.transform()
            self.run_frames(player, combat, 400)
        self.assertEqual([call.args[0] for call in play.call_args_list].count("powerup"), 1)

    def test_an_aura_follows_a_big_fighter_at_its_size(self):
        small, combat = self.fight("goku")
        big, big_combat = self.fight("cell_perfect")
        self.assertGreater(Aura(big).image.get_height(), Aura(small).image.get_height())

    def test_powering_up_shows_it_too(self):
        # Gogeta is always a Super Saiyan: powering up (no transformation
        # frames) still flares the aura
        player, combat = self.fight("gogeta")
        self.run_frames(player, combat, 1)
        player.power_up()
        self.run_frames(player, combat, 1)
        self.assertTrue(any(isinstance(e, Aura) for e in combat.effects))


if __name__ == "__main__":
    unittest.main()
