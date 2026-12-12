import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from character import Character
from map import MapManager
from utils.config import Config
from average_stats import use_average_stats


class PlayerMovementTests(unittest.TestCase):
    def setUp(self):
        use_average_stats(self)

    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_diagonal_walk_is_normalized_and_preserves_previous_position(self):
        character = Character(10, 20, "goku")
        character.move("Walk Down", 4, (1, 1))

        self.assertAlmostEqual(character.position[0] - 10, 2 ** -0.5)
        self.assertAlmostEqual(character.position[1] - 20, 2 ** -0.5)
        self.assertEqual(character.old_position, [10, 20])

    def test_animation_and_facing_update_immediately_when_direction_changes(self):
        character = Character(10, 20, "goku")
        character.move("Walk Right", 4)

        self.assertEqual(character.animation_name, "Walk Right")
        self.assertEqual(character.facing, "Right")

        character.move("Walk Up", 4)
        self.assertEqual(character.animation_name, "Walk Up")
        self.assertEqual(character.facing, "Up")

    def test_all_roster_characters_support_movement_and_safe_attacks(self):
        for name in ("goku", "vegeta", "gohan"):
            with self.subTest(character=name):
                character = Character(10, 20, name)
                self.assertEqual(character.character_name, name)
                character.move("Walk Down", 4)
                character.move("Run Right", 4)
                for direction in ("Up", "Down", "Left", "Right"):
                    character.facing = direction
                    self.assertTrue(character.strike())
                    self.assertEqual(character.action["name"], "attack")

    def test_collision_resolution_keeps_unblocked_axis_movement(self):
        class FakeCharacter:
            def __init__(self):
                self.position = [12, 12]
                self.old_position = [10, 10]
                self.rect = pygame.Rect(10, 10, 20, 20)
                self.feet = pygame.Rect(0, 0, 10, 4)

            def update(self):
                self.rect.topleft = self.position
                self.feet.midbottom = self.rect.midbottom

            def save_location(self):
                self.old_position = self.position.copy()

        class FakeGroup:
            @staticmethod
            def sprites():
                return []

        manager = MapManager.__new__(MapManager)
        manager.current_map = "map"
        manager.transitioning = False
        manager.character = FakeCharacter()
        manager.maps = {
            "map": SimpleNamespace(
                portals=[],
                collisions=[pygame.Rect(26, 25, 4, 10)],
                group=FakeGroup(),
                npcs=[],
            )
        }
        manager.opponents = []

        manager.check_collisions()

        self.assertEqual(manager.character.position, [10, 12])
        self.assertEqual(manager.character.old_position, [10, 12])

    def test_a_straight_walk_slides_around_a_corner_it_barely_hits(self):
        """Walking up into a tree's trunk by a few pixels slides past it;
        walking into a wall head on stops."""
        from movement import resolve_movement_collisions

        class Walker:
            def __init__(self):
                self.rect = pygame.Rect(100, 100, 32, 32)
                self.position = [100, 100]
                self.old_position = [100, 100]
                self.feet = pygame.Rect(0, 0, 6, 4)
                self.body_width, self.body_depth = 12, 6
                self.update()

            def update(self):
                self.rect.topleft = (round(self.position[0]), round(self.position[1]))
                self.feet.midbottom = self.rect.midbottom

            def save_location(self):
                self.old_position = list(self.position)

        def walk_up(walker, wall, steps=20):
            for _ in range(steps):
                walker.position = [walker.position[0], walker.position[1] - 2]
                walker.update()
                resolve_movement_collisions(walker, [wall])

        walker = Walker()
        trunk = pygame.Rect(walker.feet.right - 3, walker.feet.top - 30, 20, 16)
        walk_up(walker, trunk)
        self.assertLess(walker.feet.bottom, trunk.top)       # past it
        self.assertFalse(walker.feet.colliderect(trunk))
        walker = Walker()
        wall = pygame.Rect(walker.feet.left - 20, walker.feet.top - 20, walker.feet.width + 40, 8)
        walk_up(walker, wall)
        self.assertEqual(walker.feet.top, wall.bottom)        # stopped under it
        self.assertEqual(walker.feet.centerx, 116)


if __name__ == "__main__":
    unittest.main()
