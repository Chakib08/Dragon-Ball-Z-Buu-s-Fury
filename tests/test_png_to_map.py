"""tools/png_to_map.py: a PNG picture into a map the game plays on."""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytmx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import png_to_map  # noqa: E402
from utils.config import Config  # noqa: E402
from average_stats import use_average_stats  # noqa: E402

GRASS, WATER, BRIDGE, ROCK = (96, 168, 64), (64, 120, 232), (160, 112, 64), (90, 90, 90)
LEAVES = (20, 140, 30)


def river_picture(path):
    """Grass, a river from top to bottom (x 144-192) and a bridge over it
    (y 96-128)."""
    picture = pygame.Surface((320, 240))
    picture.fill(GRASS)
    picture.fill(WATER, (144, 0, 48, 240))
    picture.fill(BRIDGE, (136, 96, 64, 32))
    pygame.image.save(picture, path)


def blocked_at(tmx, x, y):
    return any(obj.type == "collision" and obj.x <= x < obj.x + obj.width and obj.y <= y < obj.y + obj.height
               for obj in tmx.objects)


class PngToMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.picture = os.path.join(self.folder, "arena.png")
        river_picture(self.picture)

    def convert(self, **options):
        summary = png_to_map.convert(self.picture, "arena", out_dir=self.folder, force=True, **options)
        return summary, pytmx.load_pygame(summary["map"])

    def test_water_is_blocked_but_not_the_bridge_and_the_points_are_free(self):
        summary, tmx = self.convert(water=True, preview=os.path.join(self.folder, "check.png"))
        self.assertEqual((tmx.width, tmx.height, tmx.tilewidth), (20, 15, 16))
        self.assertLessEqual(summary["tiles"], 12)  # identical tiles kept once
        self.assertTrue(blocked_at(tmx, 168, 40))       # the river
        self.assertFalse(blocked_at(tmx, 168, 112))     # the bridge over it
        self.assertFalse(blocked_at(tmx, 60, 60))       # grass
        self.assertTrue(blocked_at(tmx, -5, 100))       # the border
        spawn = tmx.get_object_by_name("spawn_world")
        self.assertFalse(blocked_at(tmx, spawn.x, spawn.y))
        for index in range(4):
            point = tmx.get_object_by_name(f"vegeta_path_{index}")
            feet = (point.x + 16, point.y + 32)
            self.assertFalse(blocked_at(tmx, *feet), index)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "check.png")))

    def test_a_painted_mask_blocks_what_it_shows(self):
        mask = pygame.Surface((320, 240), pygame.SRCALPHA)
        mask.fill((0, 0, 0, 0))
        mask.fill((255, 0, 0, 255), (32, 32, 48, 48))  # a rock painted red
        mask_path = os.path.join(self.folder, "mask.png")
        pygame.image.save(mask, mask_path)
        _, tmx = self.convert(mask_path=mask_path)
        self.assertTrue(blocked_at(tmx, 50, 50))
        self.assertFalse(blocked_at(tmx, 168, 40))  # no --water: the river is not blocked

    def test_walkable_colours_block_everything_else(self):
        _, tmx = self.convert(walkable_colours=[GRASS, BRIDGE])
        self.assertTrue(blocked_at(tmx, 168, 40))
        self.assertFalse(blocked_at(tmx, 168, 112))
        self.assertFalse(blocked_at(tmx, 60, 60))

    def test_specks_of_a_colour_are_dropped_but_not_what_is_given(self):
        picture = pygame.image.load(self.picture)
        picture.fill(ROCK, (40, 40, 8, 8))      # a pebble (a tree's top on its trunk)
        picture.fill(ROCK, (220, 150, 48, 48))  # a big rock
        pygame.image.save(picture, self.picture)
        _, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE], min_island=7)
        self.assertFalse(blocked_at(tmx, 44, 44))
        self.assertTrue(blocked_at(tmx, 240, 170))
        # A small area given by hand stays blocked (the foot of a pole)
        _, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE], min_island=7, block_areas=[(80, 80, 88, 88)])
        self.assertTrue(blocked_at(tmx, 84, 84))
        # Without min_island, every speck stays
        _, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE])
        self.assertTrue(blocked_at(tmx, 44, 44))

    def test_a_tree_is_drawn_over_who_is_behind_it_and_blocks_at_its_foot(self):
        picture = pygame.image.load(self.picture)
        picture.fill(LEAVES, (40, 40, 32, 64))    # a tree: 32 x 64, its foot at y 104
        picture.fill(ROCK, (88, 40, 32, 64))      # a rock (or a wall) as big: no leaves
        picture.fill(ROCK, (200, 120, 112, 64))   # a house
        pygame.image.save(picture, self.picture)
        summary, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE], min_island=3)
        pieces = [pygame.Rect(o.x, o.y, o.width, o.height) for o in tmx.objects if o.type == "overhead"]
        self.assertEqual(summary["overhead"], len(pieces))
        self.assertIn(pygame.Rect(40, 40, 32, 64), pieces)
        self.assertTrue(blocked_at(tmx, 56, 100))      # its foot
        self.assertFalse(blocked_at(tmx, 56, 60))      # behind its top
        self.assertTrue(blocked_at(tmx, 104, 60))      # the rock, whole: one never walks through it
        self.assertTrue(blocked_at(tmx, 250, 130))     # the house, whole
        # Their pixels, and nothing else, are on the overlay
        overlay = pygame.image.load(os.path.join(self.folder, "arena_over.png"))
        self.assertEqual(overlay.get_at((56, 60))[:3], LEAVES)
        self.assertEqual(overlay.get_at((104, 60))[:3], ROCK)
        self.assertEqual(overlay.get_at((10, 10)).a, 0)

    def test_trees_grown_into_one_another_each_block_at_their_own_foot(self):
        """A row of trees touching each other is wider than one tree: still
        trees (not a wall), one walks behind their tops, between their feet."""
        picture = pygame.image.load(self.picture)
        for x in (16, 64, 112):
            picture.fill(LEAVES, (x, 40, 56, 40))         # tops, touching
            picture.fill(LEAVES, (x + 16, 80, 24, 16))    # rounder: lower in the middle
            picture.fill(BRIDGE, (x + 22, 96, 12, 8))     # a trunk in a ground colour
        pygame.image.save(picture, self.picture)
        _, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE], min_island=3)
        for x in (16, 64, 112):
            self.assertTrue(blocked_at(tmx, x + 28, 90), x)    # each one's foot
            self.assertFalse(blocked_at(tmx, x + 28, 50), x)   # behind each top
        self.assertFalse(blocked_at(tmx, 66, 74))              # between two feet

    def test_a_prop_in_the_grounds_colours_blocks_at_its_foot(self):
        """Namek's trees: a pole and its top, in the ground's colours."""
        picture = pygame.image.load(self.picture)
        picture.fill(BRIDGE, (60, 40, 16, 16))   # its top
        picture.fill(BRIDGE, (66, 56, 4, 60))    # its pole, down to y 116
        pygame.image.save(picture, self.picture)
        summary, tmx = self.convert(walkable_colours=[GRASS, WATER, BRIDGE], props=[(52, 34, 84, 122)])
        self.assertEqual(summary["overhead"], 1)
        self.assertTrue(blocked_at(tmx, 68, 112))     # its foot
        self.assertFalse(blocked_at(tmx, 68, 60))     # behind it
        overlay = pygame.image.load(os.path.join(self.folder, "arena_over.png"))
        self.assertEqual(overlay.get_at((68, 80))[:3], BRIDGE)
        self.assertEqual(overlay.get_at((56, 80)).a, 0)  # the grass around it

    def test_bad_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            png_to_map.convert(self.picture, "../escape", out_dir=self.folder)
        png_to_map.convert(self.picture, "arena", out_dir=self.folder)
        with self.assertRaises(FileExistsError):
            png_to_map.convert(self.picture, "arena", out_dir=self.folder)
        with self.assertRaises(ValueError):  # all blocked: nowhere to stand
            png_to_map.convert(self.picture, "solid", out_dir=self.folder, block_colours=[GRASS, WATER, BRIDGE])

    def test_the_game_fights_on_it(self):
        from map import MapManager
        from saiyan import Saiyan
        use_average_stats(self)
        self.convert(water=True)
        original = __import__("pathmanager").PathManager.map_path.__func__

        def map_path(cls, name):
            return os.path.join(self.folder, "arena.tmx") if name == "arena" else original(cls, name)

        with patch.dict(Config.config_data, {"arena": "arena"}), \
                patch("pathmanager.PathManager.map_path", classmethod(map_path)):
            player = Saiyan(0, 0, False, "goku")
            manager = MapManager(pygame.display.get_surface(), player, enemies=("gohan", "vegeta"))
            game_map = manager.get_map()
            spawn = game_map.tmx_data.get_object_by_name("spawn_world")
            self.assertAlmostEqual(player.rect.midbottom[0], spawn.x, delta=1)
            self.assertEqual(game_map.portals, [])  # no house to enter here
            self.assertEqual(len(game_map.npcs), 2)
            for _ in range(60):
                manager.update()


if __name__ == "__main__":
    unittest.main()
