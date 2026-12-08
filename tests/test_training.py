"""Training Mode (training.py): pick a character and one partner; the
partner stands still until "Fight back" is on, and nobody is ever beaten."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import training
from menu import Menu, State
from npc import HEROES
from utils.config import Config
from average_stats import steady_module_fixtures

setUpModule, tearDownModule = steady_module_fixtures()


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


class TrainingMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def test_character_then_one_partner_then_the_arena(self):
        menu = Menu((1200, 540))
        menu.choose("training")
        self.assertTrue(menu.training)
        self.assertEqual(menu.state, State.CHARACTER_SELECT)
        menu._choose_character("goku")
        # No allies: straight to the partner
        self.assertEqual(menu.state, State.ENEMY_SELECT)
        menu.selected_enemies = []
        menu._toggle("vegeta", True)
        menu._toggle("broly", True)
        self.assertEqual(menu.selected_enemies, ["broly"])  # only one partner
        menu._continue(True)
        self.assertEqual(menu.state, State.MAP_SELECT)
        menu.go_back()
        menu.go_back()
        self.assertEqual(menu.state, State.CHARACTER_SELECT)

    def test_other_modes_are_not_training(self):
        menu = Menu((1200, 540))
        menu.choose("training")
        menu.choose("arcade")
        self.assertFalse(menu.training)


class TrainingFightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def game(self):
        from game import Game
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution)
        game.menu.training = True
        game.menu.selected_character = "goku"
        game.menu.selected_enemies = ["vegeta", "broly"]
        game.menu.selected_allies = ["krillin"]
        game.start_story()
        return game

    def partners(self, game):
        return [npc for npc in game.map_manager.get_map().npcs if npc.team != HEROES]

    def test_one_partner_standing_still_and_no_allies(self):
        game = self.game()
        npcs = game.map_manager.get_map().npcs
        self.assertEqual([npc.character_name for npc in self.partners(game)], ["vegeta"])
        self.assertFalse([npc for npc in npcs if npc.team == HEROES])
        partner = self.partners(game)[0]
        self.assertTrue(partner.passive)
        # Right next to the player, it still does nothing
        partner.position = [game.character.position[0] + 30, game.character.position[1]]
        partner.update()
        hp = game.character.hp
        where = tuple(partner.position)
        for _ in range(300):
            game.loop_once([])
        self.assertIsNone(partner.target)
        self.assertEqual(game.character.hp, hp)
        # Not walking its patrol route either
        self.assertEqual(tuple(partner.position), where)

    def test_far_away_it_still_stands_still(self):
        game = self.game()
        partner = self.partners(game)[0]
        where = tuple(partner.position)
        for _ in range(300):
            game.loop_once([])
        self.assertEqual(tuple(partner.position), where)

    def test_the_button_and_b_make_it_fight_back(self):
        game = self.game()
        partner = self.partners(game)[0]
        panel = game.scenes["story"].training
        self.assertIsNotNone(panel)
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=panel.rect.center, button=1)
        left = panel.process([click])
        self.assertEqual(left, [])  # the click is not a punch
        self.assertTrue(panel.fighting)
        self.assertFalse(partner.passive)
        panel.process([key(training.TOGGLE_KEY)])
        self.assertFalse(panel.fighting)
        self.assertTrue(partner.passive)

    def test_nobody_is_beaten_and_the_fight_never_ends(self):
        game = self.game()
        partner = self.partners(game)[0]
        for fighter in (partner, game.character):
            fighter.take_damage(fighter.max_hp * 10)
            self.assertEqual(fighter.hp, fighter.max_hp)
        game.loop_once([])
        self.assertIsNone(game.story_outcome())
        self.assertIsNone(game.scenes["story"].result)

    def test_leaving_ends_training(self):
        game = self.game()
        game.back_to_menu()
        self.assertFalse(game.menu.training)
        game.menu.training = False
        game.start_story()
        self.assertIsNone(game.scenes["story"].training)


if __name__ == "__main__":
    unittest.main()
