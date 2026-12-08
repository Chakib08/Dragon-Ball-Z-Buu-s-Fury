"""Every frame of every character's animations and technique poses shows
something: a frame cut from a blank cell of its sheet makes the character
vanish, or turn into a green square, for that moment (Kid Trunks fusing
or firing his Burning Attack facing front or back)."""

import json
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import roster
from animation import load_sheet
from utils.config import Config

FORMS = ("base", "ssj", "ssj2", "ssj3", "blue")
# Meant to be nearly empty: the last specks of Kid Buu dissolving
NEARLY_EMPTY = {"kid_buu/base Faint 10"}


def empty(image, colorkey=None):
    """Nothing drawn: all its colour key, or only a blank cell's colours
    (its fill and its grid line, other shades of the sheet's background).
    Even the smallest sprite has more."""
    if colorkey is not None:
        image.set_colorkey(colorkey)
        if image.get_bounding_rect().width == 0:
            return True
    colours = {image.get_at((x, y))[:3] for x in range(image.get_width()) for y in range(image.get_height())}
    return len(colours) <= 2


class SpriteFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1, 1))

    def test_no_animation_frame_is_blank(self):
        self.maxDiff = None
        blank = []
        for name in roster.characters():
            for form in FORMS:
                path = os.path.join("Config", "characters", name, f"{form}.json")
                if not os.path.exists(path):
                    continue
                with open(path, encoding="utf-8") as file:
                    data = json.load(file)
                sheets = {}
                for frame in data.get("Animations", []):
                    sheet_path = frame.get("Sheet") or data["Image path"]
                    if sheet_path not in sheets:
                        try:
                            sheets[sheet_path] = load_sheet(sheet_path)
                        except (pygame.error, FileNotFoundError, OSError):
                            sheets[sheet_path] = None
                    sheet = sheets[sheet_path]
                    if sheet is None:
                        continue  # not installed here
                    area = pygame.Rect(frame["x"], frame["y"], frame["Area Width"], frame["Area Height"])
                    where = f"{name}/{form} {frame['AnimationName']}"
                    if not sheet.get_rect().contains(area):
                        blank.append(where + " (outside its sheet)")
                        continue
                    background = frame["Background"]
                    if where not in NEARLY_EMPTY and \
                            empty(sheet.subsurface(area).copy(), (background["R"], background["G"], background["B"])):
                        blank.append(where)
        self.assertEqual(blank, [])

    def test_no_technique_pose_is_blank(self):
        self.maxDiff = None
        blank = []
        for name in roster.characters():
            path = os.path.join("Config", "characters", name, "specials.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as file:
                techniques = json.load(file).get("techniques", [])
            for technique in techniques:
                for form, sprites in (technique.get("forms") or {}).items():
                    form_path = os.path.join("Config", "characters", name, f"{form}.json")
                    if not isinstance(sprites.get("pose"), dict) or not os.path.exists(form_path):
                        continue
                    with open(form_path, encoding="utf-8") as file:
                        sheet_path = json.load(file)["Image path"]
                    other = sprites.get("pose_sheet") or {}
                    try:
                        sheet = load_sheet(sheet_path)
                        other_sheet = load_sheet(other["sheet"]) if other.get("sheet") else None
                    except (pygame.error, FileNotFoundError, OSError):
                        continue
                    for direction, cells in sprites["pose"].items():
                        if not isinstance(cells, list):
                            continue  # "right_flip"
                        # Some directions' poses on another sheet (pose_sheet)
                        sheet_here = other_sheet if direction in other.get("directions", ()) else sheet
                        for index, cell in enumerate(cells):
                            area = pygame.Rect(cell[:4])
                            where = f"{name}/{form} {technique['id']} {direction} {index}"
                            if sheet_here is None:
                                continue
                            if not sheet_here.get_rect().contains(area) or empty(sheet_here.subsurface(area).copy()):
                                blank.append(where)
        self.assertEqual(blank, [])


if __name__ == "__main__":
    unittest.main()
