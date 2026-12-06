import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pygame

from damage_numbers import DamageNumbers


class Enemy:
    def __init__(self):
        self.hp = self.max_hp = 100
        self.rect = pygame.Rect(10, 10, 32, 40)


class DamageNumbersTest(unittest.TestCase):
    def setUp(self):
        pygame.init()
        self.numbers = DamageNumbers()
        self.enemy = Enemy()

    def test_a_hit_shows_its_damage_then_goes_away(self):
        self.numbers.add(self.enemy, 15)
        self.assertEqual([number[0] for number in self.numbers.numbers], [15])
        for _ in range(DamageNumbers.LIFE_TICKS):
            self.numbers.tick()
        self.assertEqual(self.numbers.numbers, [])

    def test_a_blocked_hit_shows_nothing(self):
        self.numbers.add(self.enemy, 0)
        self.assertEqual(self.numbers.numbers, [])


class OnlyThePlayersHitsTest(unittest.TestCase):
    """The red digits are the player's: an ally's hits never show any."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1200, 540))
        from utils.config import Config
        Config.init()

    def test_only_the_players_hits_show_their_damage(self):
        from combat import CombatSystem
        from npc import HEROES, SaiyanNPC
        from saiyan import Saiyan
        player = Saiyan(100, 100, False, "goku")
        ally = SaiyanNPC(140, 100, False, "vegeta", 0, [], team=HEROES)
        enemy = SaiyanNPC(120, 100, False, "frieza", 0, [])
        combat = CombatSystem(player, (1200, 540))
        combat._hit_target(enemy, 30, ally.feet.center, attacker=ally)
        combat._hit_target(enemy, 30, ally.feet.center)  # (an effect without its user)
        self.assertEqual(combat.damage_numbers.numbers, [])
        before = enemy.hp
        combat._hit_target(enemy, 30, player.feet.center, attacker=player)
        # What it took, on the scale of the HP its stats show (3000 for an
        # average fighter), not the game's own units
        self.assertEqual([number[0] for number in combat.damage_numbers.numbers],
                         [round((before - enemy.hp) * enemy.hp_scale)])
        self.assertAlmostEqual(enemy.hp_scale, 3000 / enemy.MAX_HP, places=1)
        self.assertEqual(player.shown_hp(player.max_hp), 3400)  # Goku, as his card says


if __name__ == "__main__":
    unittest.main()
