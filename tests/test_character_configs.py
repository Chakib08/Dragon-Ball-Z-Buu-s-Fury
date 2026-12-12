import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from animation import Animator, load_sheet
from utils.config import Config

ROSTER = ("goku", "vegeta", "gohan", "trunks", "broly")
# Sprite sheets ripped with a teal background; frames sit in (0, 64, 64) cells
SHEET_BACKGROUND = (0, 128, 128)
DIRECTIONS = ("Up", "Down", "Left", "Right")


class CharacterConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((100, 100))

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def required_animations(self):
        required = [f"IDLE {d}" for d in DIRECTIONS]
        for direction in DIRECTIONS:
            required += [f"Walk {direction} {i}" for i in range(4)]
            required += [f"Run {direction} {i}" for i in range(4)]
            required += [f"Attack {direction} {i}" for i in range(12)]
            required += [f"Hurt {direction} {i}" for i in range(2)]
            required += [f"Special {direction} {i}" for i in range(2)]
        return required

    def test_every_downloaded_form_has_all_required_animations(self):
        for name in ROSTER:
            animation = Animator(name)
            self.assertTrue(animation.forms, name)
            for form_name, form in animation.forms.items():
                for animation_name in self.required_animations():
                    with self.subTest(character=name, form=form_name, animation=animation_name):
                        self.assertTrue(form.has(animation_name))
                        self.assertGreater(form.image(animation_name).get_width(), 0)

    def test_friezas_anime_forms_can_fight_and_transform(self):
        """The story's Frieza forms (tools/build_frieza_forms.py)."""
        forms = ("frieza_first", "frieza_second", "frieza_third", "frieza_final")
        for name in forms:
            if not os.path.exists(os.path.join(Config.ROOT_DIR, "Graphics/assets/frieza/forms.png")):
                self.skipTest("Frieza's forms sheet not installed (setup.sh)")
            animation = Animator(name)
            for form_name, form in animation.forms.items():
                for animation_name in self.required_animations():
                    with self.subTest(character=name, form=form_name, animation=animation_name):
                        self.assertTrue(form.has(animation_name))
                        self.assertGreater(form.image(animation_name).get_width(), 0)
        # Each one turns into the next; the last one powers up to 100%
        for name in forms[:-1]:
            self.assertGreaterEqual(Animator(name).frame_count("Transform"), 3)
        final = Animator("frieza_final")
        # The final form is the game's own Frieza (dbz-assets: frieza/final.png)
        def sheet(name):
            with open(os.path.join(Config.ROOT_DIR, "Config", "characters", name, "base.json"), encoding="utf-8") as file:
                return json.load(file)["Image path"]

        self.assertEqual(sheet("frieza_final"), sheet("frieza"))
        self.assertGreaterEqual(final.frame_count("Special Down"), 3)
        self.assertGreater(final.forms["ssj"].image("IDLE Down").get_height(),
                           final.forms["base"].image("IDLE Down").get_height())

    def test_the_story_forms_face_left_and_right(self):
        """The game mirrors "Left" frames: the sheets drawn facing left
        (tools/build_story_forms.py) must still face both ways."""
        if not os.path.exists(os.path.join(Config.ROOT_DIR, "Graphics/assets/frieza/forms.png")):
            self.skipTest("Frieza's forms sheet not installed (setup.sh)")
        for name in ("frieza_first", "frieza_second", "frieza_third", "frieza_final", "krillin_namek",
                     "frieza_mecha", "king_cold"):
            form = Animator(name).forms["base"]
            for animation_name in ("IDLE", "Walk {} 1"):
                right = animation_name.format("Right") if "{}" in animation_name else f"{animation_name} Right"
                left = animation_name.format("Left") if "{}" in animation_name else f"{animation_name} Left"
                with self.subTest(character=name, animation=right):
                    shown_left = form.image(left, flipped=True)
                    mirrored_right = pygame.transform.flip(form.image(right), True, False)
                    self.assertEqual(pygame.image.tobytes(shown_left, "RGBA"),
                                     pygame.image.tobytes(mirrored_right, "RGBA"))
                    self.assertNotEqual(pygame.image.tobytes(shown_left, "RGBA"),
                                        pygame.image.tobytes(form.image(right), "RGBA"))

    def test_armored_trunks_flinches_when_hurt_in_every_form(self):
        """Hit, Trunks (armor) recoils, stars over his head (36, 37): not his
        41, arms flung over his head (dazed on his base and SSJ sheets, a
        power stance on the Super Trunks one)."""
        for form in ("base", "ssj", "ssj2"):
            path = os.path.join(Config.CONFIG_DIR, "trunks", f"{form}.json")
            if not os.path.exists(path):
                continue  # (Super Trunks not installed)
            with open(path, encoding="utf-8") as file:
                frames = {frame["AnimationName"]: frame for frame in json.load(file)["Animations"]}
            for direction in DIRECTIONS:
                columns = [frames[f"Hurt {direction} {index}"]["x"] // 32 for index in range(2)]
                self.assertEqual(columns, [36, 37], (form, direction))

    def test_nothing_spills_into_vegeta_log2s_frames_from_the_cell_above(self):
        """His sheets' shadows (and boots) touch the cell below: running
        right or left, a black line above his head, unless erased."""
        from saiyan import Saiyan
        try:
            vegeta = Saiyan(0, 0, False, "vegeta_log2")
        except (FileNotFoundError, pygame.error):
            self.skipTest("Vegeta (Legacy of Goku II) not installed")
        for form, animator in vegeta.forms.items():
            for name in animator.frames_by_name:
                image = animator.image(name)
                key = image.get_colorkey()
                stray = [x for x in range(image.get_width())
                         if image.get_at((x, 0)) != key and image.get_at((x, 1)) == key]
                self.assertEqual(stray, [], f"{form} {name} {animator.frames_by_name[name]}")

    def test_frames_stay_inside_their_sheet(self):
        for name in ROSTER:
            for form_name, form in Animator(name).forms.items():
                for frame in form.animations:
                    with self.subTest(character=name, form=form_name, animation=frame["AnimationName"]):
                        size = frame["Size"]
                        rect = pygame.Rect(frame["x"], frame["y"], size["Width"], size["Height"])
                        sheet = load_sheet(frame["Sheet"]) if "Sheet" in frame else form.sheet
                        self.assertTrue(sheet.get_rect().contains(rect))

    def test_characters_with_both_forms_can_play_the_transformation(self):
        for name in ROSTER:
            animation = Animator(name)
            if animation.has_form("base") and animation.has_form("ssj"):
                with self.subTest(character=name):
                    self.assertGreaterEqual(animation.frame_count("Transform"), 4)

    def test_every_character_has_a_base_and_a_super_saiyan_form(self):
        for name in ROSTER:
            if name == "broly":
                continue
            with self.subTest(character=name):
                animation = Animator(name)
                self.assertIn("base", animation.forms)
                self.assertIn("ssj", animation.forms)
                self.assertEqual(animation.form, "base")
        self.assertIn("ssj3", Animator("goku").forms)
        # Broly is already the Legendary Super Saiyan
        self.assertEqual(list(Animator("broly").forms), ["base"])

    def test_a_character_with_only_a_super_saiyan_sheet_is_always_one(self):
        with patch("animation.SpriteForm.sheet_exists", side_effect=lambda path: path.endswith("ssj.json")):
            vegeta = Animator("vegeta")
        self.assertEqual(list(vegeta.forms), ["ssj"])
        self.assertEqual(vegeta.form, "ssj")

    def test_a_form_whose_sheet_was_not_downloaded_is_skipped(self):
        with patch("animation.SpriteForm.sheet_exists", side_effect=lambda path: "base" in path):
            goku = Animator("goku")
        self.assertEqual(list(goku.forms), ["base"])
        with patch("animation.SpriteForm.sheet_exists", return_value=False):
            with self.assertRaises(FileNotFoundError):
                Animator("goku")

    def test_frame_background_is_the_colour_around_the_sprite(self):
        """The colour made transparent must be the one framing the sprite,
        whatever background the downloaded sheet uses."""
        for name in ROSTER:
            animation = Animator(name)
            for form in animation.forms.values():
                for frame in form.animations:
                    sheet = load_sheet(frame["Sheet"]) if "Sheet" in frame else form.sheet
                    with self.subTest(character=name, animation=frame["AnimationName"]):
                        size = frame["Size"]
                        crop = sheet.subsurface(
                            pygame.Rect(frame["x"], frame["y"], size["Width"], size["Height"])
                        )
                        width, height = crop.get_size()
                        border = [crop.get_at((x, y))[:3] for x in range(width) for y in (0, height - 1)]
                        border += [crop.get_at((x, y))[:3] for y in range(height) for x in (0, width - 1)]
                        background = frame["Background"]
                        self.assertEqual(
                            max(set(border), key=border.count),
                            (background["R"], background["G"], background["B"]),
                        )

    def test_frames_are_cut_once_and_shared_between_sprites(self):
        first, second = Animator("vegeta"), Animator("vegeta")
        self.assertIs(first.forms["ssj"], second.forms["ssj"])
        image = first.image_by_name("IDLE Right")
        self.assertIs(image, second.image_by_name("IDLE Right"))
        mirrored = first.image_by_name("IDLE Right", flipped=True)
        self.assertIsNot(mirrored, image)
        self.assertIs(mirrored, first.image_by_name("IDLE Right", flipped=True))
        self.assertEqual(first.frames("Walk Left", 4), second.frames("Walk Left", 4))

    def test_character_name_matches_folder_and_sheet(self):
        for name in ROSTER:
            for form in ("base", "ssj", "ssj3"):
                path = os.path.join(Config.CONFIG_DIR, name, f"{form}.json")
                if not os.path.exists(path):
                    continue
                with open(path, encoding="utf-8") as file:
                    data = json.load(file)
                with self.subTest(character=name, form=form):
                    self.assertEqual(data["Character"], name)
                    # Sheets live next to each other in the character's folder
                    self.assertTrue(data["Image path"].startswith(f"Graphics/assets/{name}/"))

    def test_ssj3_faces_the_same_way_as_ssj(self):
        """The SSJ3 and SSJ sheets come from different sites, which do not
        draw the side poses facing the same way: compare the bodies (below
        the hair) of the frames both have."""
        animation = Animator("goku")
        if "ssj3" not in animation.forms:
            self.skipTest("SSJ3 sheet not downloaded")

        def body(form, name):
            animation.set_form(form)
            image = animation.forms[form].image(name, False)
            mask = pygame.mask.from_surface(image)
            width, height = image.get_size()
            return {(x - width // 2, y - height) for x in range(width)
                    for y in range(height // 2, height) if mask.get_at((x, y))}

        ssj_names = animation.forms["ssj"].frames_by_name
        for name in animation.forms["ssj3"].frames_by_name:
            if not name.startswith(("IDLE Right", "Walk Right", "Run Right")) or name not in ssj_names:
                continue
            with self.subTest(frame=name):
                reference, frame = body("ssj", name), body("ssj3", name)
                mirrored = {(-x, y) for x, y in frame}
                overlap = lambda points: max(len(reference & {(x + dx, y) for x, y in points})
                                             for dx in range(-3, 4))
                self.assertGreaterEqual(overlap(frame), overlap(mirrored))

    def test_left_animations_mirror_the_right_ones(self):
        for name in ROSTER:
            animation = Animator(name)
            for macro in ("IDLE", "Walk 0", "Run 0", "Attack 0"):
                parts = macro.split()
                right = " ".join([parts[0], "Right"] + parts[1:])
                left = " ".join([parts[0], "Left"] + parts[1:])
                with self.subTest(character=name, animation=macro):
                    a, b = animation.sprites.frames_by_name.get(right), animation.sprites.frames_by_name.get(left)
                    self.assertEqual((a["x"], a["y"], a["Size"]), (b["x"], b["y"], b["Size"]))


if __name__ == "__main__":
    unittest.main()
