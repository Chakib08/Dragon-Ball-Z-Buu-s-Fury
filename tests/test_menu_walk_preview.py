import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from menu import Menu
from utils.config import Config

RESOLUTION = (1200, 540)
# Drawn in boxes of every size: Goku's 25x31, Vegeta's 32x32, Cell's and
# Broly's 64x64 (with their body inside)
CHARACTERS = ("goku", "vegeta", "frieza", "goku_black", "cell_perfect", "broly", "buu")


class MenuWalkPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        cls.screen = pygame.display.set_mode(RESOLUTION)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def walk_heights(self):
        """{character: height of its walking body on the selection screen}"""
        menu = Menu(RESOLUTION)
        shown = {}
        walk_frames = Menu._walk_frames

        def record(menu_self, name, max_width, max_height):
            frames = walk_frames(menu_self, name, max_width, max_height)
            shown[name] = max(frame.get_bounding_rect().height for frame in frames)
            return frames

        with patch.object(Menu, "_walk_frames", autospec=True, side_effect=record):
            for name in CHARACTERS:
                if name not in menu.character_names:
                    continue
                menu._set_focus(menu.character_names.index(name), None)
                menu._draw_character_select(self.screen, RESOLUTION)
        return shown

    def test_every_character_walks_at_the_same_height(self):
        heights = self.walk_heights()
        if len(heights) < 2:
            self.skipTest("characters not installed")
        tallest, shortest = max(heights.values()), min(heights.values())
        # (a pixel or two of rounding, a sheet's pixels being a few screen ones)
        self.assertLessEqual(tallest - shortest, 0.08 * tallest, heights)
        # Big enough to see: Goku not shrunk to fit a short slot
        self.assertGreaterEqual(heights.get("goku", tallest), 55, heights)


if __name__ == "__main__":
    unittest.main()
