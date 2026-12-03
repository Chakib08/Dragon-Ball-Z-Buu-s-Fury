import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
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
        self.numbers.watch([self.enemy])

    def test_a_hit_shows_its_damage_then_goes_away(self):
        self.enemy.hp -= 15
        self.numbers.watch([self.enemy])
        self.assertEqual([number[0] for number in self.numbers.numbers], [15])
        for _ in range(DamageNumbers.LIFE_TICKS):
            self.numbers.watch([self.enemy])
        self.assertEqual(self.numbers.numbers, [])

    def test_another_form_is_not_a_hit(self):
        self.enemy.hp, self.enemy.max_hp = 80, 80
        self.numbers.watch([self.enemy])
        self.assertEqual(self.numbers.numbers, [])


if __name__ == "__main__":
    unittest.main()
