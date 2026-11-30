"""Nobody ends up in a wall (movement.py), and patrols go around them."""

import os
import random
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from movement import free_from_walls, resolve_movement_collisions
from npc import NPC
from saiyan import Saiyan
from utils.config import Config

from average_stats import steady_module_fixtures

setUpModule, tearDownModule = steady_module_fixtures()


class WallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def setUp(self):
        self.fighter = Saiyan(100, 100, False, "goku")
        self.fighter.update()
        self.fighter.save_location()

    def move(self, dx, dy, walls, bodies=()):
        self.fighter.position[0] += dx
        self.fighter.position[1] += dy
        self.fighter.update()
        resolve_movement_collisions(self.fighter, walls, bodies)

    def in_wall(self, walls):
        return self.fighter.feet.collidelist(walls) != -1

    def test_a_crowd_does_not_squeeze_a_fighter_into_a_wall(self):
        feet = self.fighter.feet
        walls = [pygame.Rect(feet.right, feet.top - 50, 40, 100)]
        # Someone stands right in him: only the wall's side is less crowded
        crowd = [self.fighter.body.move(-4, 0), self.fighter.body.move(-6, 0)]
        for _ in range(20):
            self.move(1, 0, walls, crowd)
            self.assertFalse(self.in_wall(walls))

    def test_fractions_of_a_pixel_do_not_slip_into_a_wall(self):
        feet = self.fighter.feet.copy()
        for wall in (pygame.Rect(feet.right + 3, feet.top - 50, 40, 100),
                     pygame.Rect(feet.left - 43, feet.top - 50, 40, 100),
                     pygame.Rect(feet.left - 50, feet.bottom + 3, 100, 40),
                     pygame.Rect(feet.left - 50, feet.top - 43, 100, 40)):
            for step in (0.1, 0.37, 0.9, 1.3):
                self.fighter.position = [100.0, 100.0]
                self.fighter.update()
                self.fighter.save_location()
                for _ in range(80):
                    self.move(step if wall.left > feet.right else -step if wall.right < feet.left else 0,
                              step if wall.top > feet.bottom else -step if wall.bottom < feet.top else 0, [wall])
                    self.assertFalse(self.in_wall([wall]), (wall, step))

    def test_a_long_move_does_not_jump_over_a_thin_wall(self):
        feet = self.fighter.feet
        walls = [pygame.Rect(feet.right + 10, feet.top - 50, 8, 100)]
        self.move(60, 0, walls)
        self.assertLess(self.fighter.feet.right, walls[0].left + 1)

    def test_walking_out_of_a_wall_is_allowed(self):
        walls = [self.fighter.feet.inflate(6, 6)]
        for _ in range(30):
            self.move(1, 0, walls)
        self.assertFalse(self.in_wall(walls))

    def test_a_fighter_found_in_a_wall_is_put_next_to_it(self):
        walls = [self.fighter.feet.inflate(20, 20)]
        before = tuple(self.fighter.position)
        self.assertTrue(free_from_walls(self.fighter, walls))
        self.assertFalse(self.in_wall(walls))
        self.assertLess(pygame.Vector2(before).distance_to(self.fighter.position), 24)
        self.assertFalse(free_from_walls(self.fighter, walls))  # nothing to do
        # Walls all around: it stays where it is
        everywhere = [pygame.Rect(-500, -500, 2000, 2000)]
        before = list(self.fighter.position)
        self.assertFalse(free_from_walls(self.fighter, everywhere))
        self.assertEqual(self.fighter.position, before)

    def patrol(self, walls, frames=1500):
        npc = NPC(0, 0, False, "gohan", 2, [])
        npc.points = [pygame.Rect(100, 100, 16, 16), pygame.Rect(300, 100, 16, 16)]
        npc.teleport_spawn()
        reached = set()
        for _ in range(frames):
            npc.save_location()
            npc.move_npc()
            resolve_movement_collisions(npc, walls)
            npc.patrol_around(walls)
            self.assertEqual(npc.feet.collidelist(walls), -1)
            for index, point in enumerate(npc.points):
                if pygame.Vector2(npc.position).distance_to(npc.position_at(point)) < 6:
                    reached.add(index)
        return reached

    def test_a_patrol_goes_around_a_wall(self):
        self.assertEqual(self.patrol([pygame.Rect(200, 60, 20, 100)]), {0, 1})

    def test_a_patrol_closed_off_does_not_go_through(self):
        self.assertEqual(self.patrol([pygame.Rect(200, -2000, 20, 4000)], 300), {0})

    def test_nobody_is_in_a_wall_during_a_fight(self):
        import arenas
        from game import Game
        from menu import Menu
        # The ones where it happened the most
        for arena in ("tropical_islands", "hfil", "southwest_forest", "kamis_lookout"):
            if arena not in arenas.available():
                continue
            with self.subTest(arena=arena):
                rng = random.Random(1)
                game = Game((1200, 540), "test", fullscreen=False)
                game.menu = Menu(game.resolution)
                game.menu.selected_arena = arena
                game.menu.selected_enemies = ["vegeta", "broly", "krillin"]
                game.menu.selected_allies = ["piccolo", "gohan"]
                game.start_story()
                game_map = game.map_manager.get_map()
                player = game.character
                fighters = [player, *game_map.npcs]
                for fighter in fighters:
                    fighter.max_hp = fighter.hp = 10 ** 6
                with patch("combat.free_from_walls") as rescue:  # not thanks to the safety net
                    for frame in range(400):
                        if frame % 25 == 0:
                            source = (player.feet.centerx + rng.choice((-20, 20)), player.feet.centery)
                            rng.choice(fighters).take_damage(1, source, 4)
                        game.loop_once([])
                        for fighter in fighters:
                            self.assertEqual(fighter.feet.collidelist(game_map.collisions), -1,
                                             (fighter.character_name, frame))
                self.assertTrue(rescue.called)

    def test_a_fight_frees_whoever_is_in_a_wall(self):
        from game import Game
        from menu import Menu
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution)
        game.start_story()
        game_map = game.map_manager.get_map()
        for fighter in (game.character, game_map.npcs[0]):
            game_map.collisions.append(fighter.feet.inflate(10, 10))
            game.loop_once([])
            self.assertEqual(fighter.feet.collidelist(game_map.collisions), -1)


if __name__ == "__main__":
    unittest.main()
