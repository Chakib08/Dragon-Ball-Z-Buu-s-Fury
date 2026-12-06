"""Each character's own stats (Config/stats.json), in every role."""

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from combat import CombatSystem
from npc import HEROES, NPC, SaiyanNPC
from saiyan import Saiyan
import roster
from stats import AVERAGE, AVERAGE_HP, AVERAGE_RATING, character_stats
from utils.config import Config

from average_stats import steady_module_fixtures

# Repeatable NPCs: no lucky dodges or blocks (see average_stats.py)
setUpModule, tearDownModule = steady_module_fixtures()


ROSTER = ("goku", "vegeta", "gohan", "trunks", "broly")


class StatsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def setUp(self):
        self.now = 10_000
        patcher = patch("pygame.time.get_ticks", side_effect=lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_every_character_has_its_six_stats_and_gohan_is_the_reference(self):
        names = list(roster.characters())
        self.assertIn("vegito", names)
        for name in names:
            with self.subTest(character=name):
                stats = character_stats(name)
                self.assertNotEqual(stats, AVERAGE) if name not in ("gohan", "gohan_great_saiyaman") else None
                self.assertTrue(2000 <= stats.hp <= 6500)
                for value in (stats.attack, stats.defense, stats.special, stats.ki, stats.speed):
                    self.assertTrue(50 <= value <= 200)
        self.assertEqual(character_stats("gohan"), AVERAGE)
        self.assertEqual((AVERAGE.hp, AVERAGE.attack, AVERAGE.ki), (AVERAGE_HP, AVERAGE_RATING, AVERAGE_RATING))
        self.assertEqual(character_stats("nobody"), AVERAGE)

    def test_goku_is_stronger_than_trunks_who_is_faster(self):
        goku, trunks = character_stats("goku"), character_stats("trunks")
        self.assertGreater(goku.special, trunks.special)
        self.assertGreater(goku.hp, trunks.hp)
        self.assertGreater(goku.ki, trunks.ki)
        self.assertGreater(trunks.speed, goku.speed)

    def test_the_fusions_and_broly_are_above_everyone(self):
        mighty = ("vegito", "gogeta", "broly")
        others = [name for name in roster.characters() if name not in mighty]
        for name in mighty:
            stats = character_stats(name)
            for stat in ("hp", "attack", "special", "ki", "defense"):
                with self.subTest(character=name, stat=stat):
                    best = max(getattr(character_stats(other), stat) for other in others)
                    self.assertGreater(getattr(stats, stat), best)

    def test_trunks_in_armor_is_stronger_than_future_trunks(self):
        armor, future = character_stats("trunks"), character_stats("trunks_future")
        for stat in ("attack", "hp", "defense"):
            self.assertGreater(getattr(armor, stat), getattr(future, stat), stat)
        self.assertGreaterEqual(armor.speed, future.speed)

    def test_the_players_character_has_its_own_hp_and_speed(self):
        goku, trunks = Saiyan(0, 0, False, "goku"), Saiyan(0, 0, False, "trunks")
        self.assertEqual(goku.max_hp, round(Saiyan.MAX_HP * 3400 / 3000))
        self.assertEqual(goku.hp, goku.max_hp)
        self.assertGreater(goku.max_hp, trunks.max_hp)
        for fighter in (goku, trunks):
            start = fighter.position[0]
            fighter.move("Walk Right", 4)
            fighter.walked = fighter.position[0] - start
        self.assertGreater(trunks.walked, goku.walked)

    def punch(self, attacker_name, defender_name="gohan"):
        """Damage one punch of the player's character does to an enemy."""
        player = Saiyan(100, 100, False, attacker_name)
        player.update()
        player.facing = "Right"
        enemy = NPC(0, 0, False, defender_name, 0, [], difficulty="normal")
        enemy.position = [player.feet.centerx + 15 - enemy.rect.width / 2,
                          player.rect.bottom - enemy.rect.height]
        enemy.update()
        combat = CombatSystem(player, (1200, 540))
        combat.update([enemy], [], player_attacking=True)
        return enemy.max_hp - enemy.hp

    def test_a_stronger_character_hits_harder(self):
        self.assertGreater(self.punch("goku"), self.punch("trunks"))
        self.assertAlmostEqual(self.punch("goku") / self.punch("gohan"), 1.18)

    def test_a_tougher_character_takes_less(self):
        self.assertLess(self.punch("gohan", "broly"), self.punch("gohan", "gohan"))
        self.assertAlmostEqual(self.punch("gohan", "gohan") / self.punch("gohan", "broly"), 1.5)

    def test_techniques_scale_with_special_attack_and_punches_with_attack(self):
        damage = {}
        for name in ("goku", "trunks"):
            player = Saiyan(0, 0, False, name)
            combat = CombatSystem(player, (1200, 540))
            blast = next(t for t in player.techniques if t.kind == "projectile")
            damage[name] = combat._release_by(player, blast, "Right").damage / blast.damage
        self.assertAlmostEqual(damage["goku"], 1.2)
        self.assertAlmostEqual(damage["trunks"], 1.05)
        # Vegeta punches harder than Goku, whose ki is stronger
        self.assertGreater(self.punch("vegeta"), self.punch("goku"))

    def test_ki_is_each_ones_own(self):
        self.assertEqual(Saiyan(0, 0, False, "gohan").max_ki, Saiyan.MAX_KI)
        android = Saiyan(0, 0, False, "android17")
        self.assertEqual(android.max_ki, round(Saiyan.MAX_KI * 1.5))
        self.assertEqual(android.ki, android.max_ki)

    def test_an_enemys_difficulty_comes_on_top_of_its_stats(self):
        broly = SaiyanNPC(0, 0, False, "broly", 0, [], difficulty="hard")
        self.assertEqual(broly.difficulty.name, "hard")
        self.assertEqual(broly.max_hp, round(NPC.MAX_HP * 2.0 * 1.8))
        self.assertAlmostEqual(broly.damage_taken, NPC.DAMAGE_TAKEN * 0.6 / 1.5)
        self.assertAlmostEqual(broly.walk_speed, NPC.WALK_SPEED * 0.95 * 1.25)

    def test_allies_keep_their_characters_strength(self):
        goku = SaiyanNPC(0, 0, False, "goku", 0, [], team=HEROES)
        trunks = SaiyanNPC(0, 0, False, "trunks", 0, [], team=HEROES)
        self.assertGreater(goku.max_hp, trunks.max_hp)
        self.assertGreater(goku.special_power, trunks.special_power)
        self.assertGreater(trunks.walk_speed, goku.walk_speed)

    def test_goku_usually_beats_krillin_in_a_duel(self):
        """Same AI and difficulty on both sides: the stats decide."""
        import random
        wins = 0
        for seed in range(4):
            random.seed(seed)
            player = Saiyan(-500, -500, False, "gohan")
            player.update()
            combat = CombatSystem(player, (1200, 540))
            goku = SaiyanNPC(0, 0, False, "goku", 0, [], team=HEROES)
            krillin = SaiyanNPC(0, 0, False, "krillin", 0, [], difficulty="normal")
            goku.position, krillin.position = ([100, 100], [130, 100]) if seed % 2 else ([130, 100], [100, 100])
            for fighter in (goku, krillin):
                fighter.update()
                fighter.save_location()
            for _ in range(60 * 400):
                if goku.hp <= 0 or krillin.hp <= 0:
                    break
                self.now += 17
                combat.update([goku, krillin], [])
            wins += krillin.hp <= 0 < goku.hp
        self.assertGreaterEqual(wins, 3)


if __name__ == "__main__":
    unittest.main()
