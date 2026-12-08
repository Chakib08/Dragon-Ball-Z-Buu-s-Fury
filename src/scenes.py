"""The screens the game shows, one at a time: the menu (with its character
and team screens), a story (arcade) fight, the online lobby and an online
match.

Each scene says what it does with a frame, which keys the controller's
buttons stand for on it, whether Escape opens the quit prompt there, and how
it lays itself out again when the screen changes size. The game (game.py)
owns what every scene shares: the display, the player's input, the quit
prompt and the menu itself; a new screen is a new Scene subclass registered
in SCENES.
"""

import pygame

import epic
import sfx
from epic_screens import AllClearedScreen, EpicIntro, QuestPanel, WaveBanner
from utils import timing
from menu import State
from result_screen import ResultScreen
from story_scene import StoryPlay
from training import TrainingPanel

# What the controller's buttons stand for on each kind of screen (see
# gamepad.py): presses become the keys the screens already understand
# In a fight the controller is read as actions (controls.py); only Menu is a
# key, Escape, which pauses
FIGHT_KEYS = {"menu": pygame.K_ESCAPE}
MENU_KEYS = {"up": pygame.K_UP, "down": pygame.K_DOWN, "left": pygame.K_LEFT, "right": pygame.K_RIGHT,
             "a": pygame.K_RETURN, "menu": pygame.K_RETURN, "b": pygame.K_ESCAPE, "x": pygame.K_SPACE}
# X: new 1v1 room, RB: new team room, Y: refresh, A: join the first room
LOBBY_KEYS = {**MENU_KEYS, "a": pygame.K_1, "b": pygame.K_ESCAPE, "x": pygame.K_c, "rb": pygame.K_t,
              "y": pygame.K_r}
# Story mode's dialogs and menus
STORY_KEYS = {**MENU_KEYS, "x": pygame.K_RETURN, "b": pygame.K_ESCAPE, "view": pygame.K_TAB}
RESULT_KEYS = {"a": pygame.K_RETURN, "b": pygame.K_ESCAPE, "menu": pygame.K_RETURN}
# Pause (Quit / Main menu / No): no button quits by accident
PAUSE_KEYS = {"x": pygame.K_RETURN, "y": pygame.K_m, "b": pygame.K_ESCAPE, "menu": pygame.K_ESCAPE}


class Scene:
    name = None
    # A fight is on screen: the quit prompt offers "Main menu" too
    in_fight = False

    def __init__(self, game):
        self.game = game

    def gamepad_presses(self):
        """(button -> key map, buttons pressed this frame). Menus read the
        stick as a D-pad, with repeat."""
        return MENU_KEYS, self.game.gamepad.menu_presses()

    def escape_opens_prompt(self):
        """Whether Escape (or the back button) asks to quit here; elsewhere
        it means "back" and the scene handles it."""
        return False

    def frame(self, events, paused):
        """Handle this frame's events and draw."""
        raise NotImplementedError

    def resize(self, size):
        """The screen changed size: lay out what this scene owns."""


class MenuScene(Scene):
    name = "menu"

    def escape_opens_prompt(self):
        return self.game.menu.state == State.START

    def frame(self, events, paused):
        game = self.game
        game.menu.launch_menu(game.screen, game.resolution, events)
        if game.menu.isPlaying:
            if game.menu.story:
                game.start_adventure()
            elif game.menu.story_coop:
                game.open_coop_lobby()
            elif game.menu.online:
                game.open_lobby()
            else:
                game.start_story()


class StoryScene(Scene):
    """An arcade fight or an Epic Fight, then its result (retry, the next
    Epic Fight, or back to the menu)."""

    name = "story"
    in_fight = True

    def __init__(self, game):
        super().__init__(game)
        # The ResultScreen once the fight is over
        self.result = None
        # An Epic Fight's versus card (before it starts) and wave banner;
        # the victory animation once every Epic Fight is won
        self.intro = None
        self.banner = None
        self.celebration = None
        self.quest_panel = None
        # Training Mode's "Fight back" button (training.py), else None
        self.training = None

    def begin(self, fight=None, training=None):
        """A fight starts: an Epic Fight shows its versus card first.
        training: the sparring partners in Training Mode, else None."""
        self.result = None
        self.training = TrainingPanel(self.game.resolution, training) if training is not None else None
        self.banner = None
        self.celebration = None
        self.intro = EpicIntro(self.game.resolution, fight) if fight is not None else None
        self.quest_panel = QuestPanel(self.game.resolution, fight) if fight is not None else None

    def gamepad_presses(self):
        pressed = self.game.gamepad.pressed
        waiting = self.result is not None or self.intro is not None or self.celebration is not None
        return (RESULT_KEYS if waiting else FIGHT_KEYS), pressed

    def escape_opens_prompt(self):
        # On the result screen Esc means "main menu"
        return self.result is None

    def frame(self, events, paused):
        game = self.game
        if self.intro is not None:
            # The versus card over the frozen fight
            game.play_frame([], True)
            self.intro.draw(game.screen)
            if not paused and self.intro.process(events):
                self.intro = None
                game.release_input()
            return
        if self.result is None:
            if self.training is not None and not paused:
                # A tap on its button is not a punch
                events = self.training.process(events)
            game.play_frame(events, paused)
            if self.training is not None:
                self.training.draw(game.screen)
            if not paused:
                # The fight's time (an Epic Fight's "survive" quest)
                game.quest_elapsed_ms += timing.ticks() * 1000 / timing.REFERENCE_FPS
            if self.quest_panel is not None:
                world = game.map_manager.maps.get("map")
                self.quest_panel.draw(game.screen, game.quest_elapsed_ms, world.npcs if world else ())
            outcome = game.story_outcome()
            if outcome == "victory" and game.next_wave():
                # An Epic Fight's next wave: the fight goes on
                fight = game.menu.epic
                self.banner = WaveBanner(game.resolution, game.epic_wave + 1, len(fight.waves))
                outcome = None
            if self.banner is not None:
                self.banner.draw(game.screen)
                if self.banner.done:
                    self.banner = None
            if outcome is not None:
                game.release_input()
                fight = getattr(game.menu, "epic", None)
                following = None
                if fight is not None and outcome == "victory":
                    before = epic.cleared()
                    epic.mark_cleared(fight)
                    following = epic.next_fight(fight)
                    everything = {f.id for f in epic.fights()}
                    if not everything <= before and everything <= epic.cleared():
                        # The last one: every Epic Fight is won
                        self.celebration = AllClearedScreen(game.resolution)
                self.result = ResultScreen(game.resolution, victory=outcome == "victory",
                                           next_label="Next fight" if following is not None else None)
                self.result.following = following
                sfx.play("victory" if outcome == "victory" else "ko")
            return
        # The fight is over: the world stays frozen behind the choice
        game.play_frame([], True)
        if self.celebration is not None:
            self.celebration.draw(game.screen)
            if not paused and self.celebration.process(events):
                self.celebration = None
                game.release_input()
            return
        choice = None if paused else self.result.process(events)
        self.result.draw(game.screen)
        if choice == "retry":
            following = getattr(self.result, "following", None)
            if following is not None:
                game.menu.epic = following  # on to the next Epic Fight
            game.start_story()
        elif choice == "menu":
            game.back_to_menu()

    def resize(self, size):
        if self.training is not None:
            self.training.resize(size)
        if self.quest_panel is not None:
            self.quest_panel = QuestPanel(size, self.quest_panel.fight)
        if self.result is not None:
            self.result.resize(size)
        if self.intro is not None:
            self.intro.resize(size)
        if self.celebration is not None:
            self.celebration.resize(size)


class LobbyScene(Scene):
    name = "lobby"

    def gamepad_presses(self):
        return LOBBY_KEYS, self.game.gamepad.menu_presses()

    def frame(self, events, paused):
        game = self.game
        action = game.lobby.update([] if paused else events)
        if action == "back":
            game.back_to_menu()
        elif isinstance(action, dict):
            if game.lobby.coop:
                game.start_coop(action)
            else:
                game.start_match(action)
        else:
            game.lobby.draw(game.screen)

    def resize(self, size):
        game = self.game
        if game.lobby is not None:
            game.lobby.resize(size, game.menu.menu_image if game.menu is not None else None)


class OnlineScene(Scene):
    name = "online"
    in_fight = True

    def gamepad_presses(self):
        return FIGHT_KEYS, self.game.gamepad.pressed

    def escape_opens_prompt(self):
        return True

    def frame(self, events, paused):
        game = self.game
        # An online match never pauses: the opponent keeps playing
        game.match.handle_messages(game.net.poll())
        game.play_frame(events, False)
        game.match.after_frame()
        game.match.draw(game.screen)
        if game.match.finished:
            game.end_match()

    def resize(self, size):
        if self.game.match is not None:
            self.game.match.resize(size)


class AdventureScene(Scene):
    """The story mode (story_scene.py)."""

    name = "adventure"
    in_fight = True

    def __init__(self, game):
        super().__init__(game)
        self.play = StoryPlay(game)

    def gamepad_presses(self):
        play = self.play
        pressed = self.game.gamepad.pressed
        if play.choice is not None or (play.adventure is not None and play.adventure.busy):
            # Up and down too, for the lists
            return STORY_KEYS, self.game.gamepad.menu_presses()
        keys = dict(FIGHT_KEYS)
        if play.adventure is not None and play.adventure.world.person_near() is None:
            keys["view"] = pygame.K_TAB  # nobody to talk to: the menu
        return keys, pressed

    def escape_opens_prompt(self):
        play = self.play
        return play.choice is None and play.adventure is not None and not play.adventure.busy

    def frame(self, events, paused):
        coop = self.game.coop
        if coop is not None:
            # The story mode for 2 players, as its host: the other player's
            # fighter and hits, and the story as it sees it
            coop.handle_messages(self.game.net.poll())
            paused = False  # (it never pauses: the other player keeps playing)
        if self.play.frame(events, paused) == "menu":
            self.game.back_to_menu()
            return
        if coop is not None:
            coop.after_frame()

    def resize(self, size):
        self.play.resize(size)


class CoopScene(Scene):
    """The story mode for 2 players, as the partner (coop.CoopGuest): the
    host's story, played beside its hero."""

    name = "coop"
    in_fight = True

    def gamepad_presses(self):
        return FIGHT_KEYS, self.game.gamepad.pressed

    def escape_opens_prompt(self):
        return True

    def frame(self, events, paused):
        game = self.game
        coop = game.coop
        coop.handle_messages(game.net.poll())
        coop.frame(events)
        coop.after_frame()
        if coop.finished:
            game.back_to_menu()


SCENES = (MenuScene, StoryScene, LobbyScene, OnlineScene, AdventureScene, CoopScene)
