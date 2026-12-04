"""The story mode for 2 players (src/coop.py): two games, the host's and the
partner's, joined by a pair of linked connections (a lobby server only
relays their messages, see test_online_server.py)."""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

import coop
import story
from game import Game
from menu import Menu
from npc import HEROES
from utils.config import Config


class LinkedNet:
    """One end of a connection whose other end is another game's: what one
    sends, the other polls (as JSON, like the server relays it)."""

    def __init__(self):
        self.other = None
        self.inbox = []
        self.status = "connected"
        self.error = ""
        self.sent = []

    @property
    def connected(self):
        return self.status == "connected"

    def send(self, message):
        self.sent.append(message)
        if self.other is not None and self.other.status == "connected":
            self.other.inbox.append(json.loads(json.dumps(message)))
        return True

    send_state = send

    def poll(self):
        messages, self.inbox = self.inbox, []
        return messages

    def start_udp(self, token, port=None):
        pass

    def stop_udp(self):
        pass

    def close(self):
        if self.status == "connected" and self.other is not None:
            self.other.inbox.append({"t": "opponent_left"})
        self.status = "offline"


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode="")


class PartnerChoiceTests(unittest.TestCase):
    def setUp(self):
        self.progress = story.Progress()

    def test_a_fights_first_ally_else_the_arcs_partner_who_is_not_the_hero(self):
        progress = self.progress
        self.assertEqual(coop.partner_for(progress, "gohan_teen"), ("vegeta_log2", None))
        # Vegeta himself: then Gohan is his partner
        self.assertEqual(coop.partner_for(progress, "vegeta_log2")[0], "gohan_teen")
        step = {"allies": [["gohan_teen", None]]}
        self.assertEqual(coop.partner_for(progress, "piccolo", step), ("gohan_teen", None))

    def test_every_arc_has_partners_and_the_trunks_arc_is_gohans(self):
        for arc in story.arcs():
            with self.subTest(arc=arc["id"]):
                self.assertTrue(arc.get("partners"))
        progress = self.progress
        progress.arc = next(i for i, arc in enumerate(story.arcs()) if arc["id"] == "trunks")
        self.assertEqual(coop.partner_for(progress, "trunks_future")[0], "gohan_teen")


class CoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))
        if not story.playable():
            raise unittest.SkipTest("story maps or sheets not installed (setup.sh)")

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.ticks = 1000
        for patcher in (patch("story.user_settings.settings_path",
                              return_value=os.path.join(self.folder, "user_settings.json")),
                        patch("pygame.time.get_ticks", side_effect=lambda: self.ticks)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.host_net, self.guest_net = LinkedNet(), LinkedNet()
        self.host_net.other, self.guest_net.other = self.guest_net, self.host_net
        self.host = self._game(self.host_net)
        self.guest = self._game(self.guest_net)
        self.host.start_coop({"t": "start", "slot": 0, "mode": "story", "opponent": {"name": "Bob"}})
        self.guest.start_coop({"t": "start", "slot": 1, "mode": "story", "opponent": {"name": "Ann"}})
        self.play = self.host.scenes["adventure"].play

    def _game(self, net):
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution, game.controls)
        game.net = net
        return game

    def frame(self, count=1, host_events=(), guest_events=()):
        for _ in range(count):
            self.ticks += 17
            self.host.loop_once(list(host_events))
            self.guest.loop_once(list(guest_events))
            host_events = guest_events = ()

    def run_until(self, done, limit=3000):
        for turn in range(limit):
            if done():
                return
            busy = self.play.adventure is not None and self.play.adventure.busy
            self.frame(1, [key(pygame.K_RETURN)] if busy and turn % 3 == 0 else [])
        self.fail("it never happened")

    def at(self, arc, step, place):
        """The host's story at that step, on that map (as test_story.at)."""
        adventure = self.play.adventure
        progress = adventure.progress
        progress.arc, progress.step, progress.count = arc, step, 0
        progress.hero = progress.form = progress.forms = None
        adventure.dialogs.clear()
        adventure.card = None
        adventure.begun = None
        adventure.build(place)
        adventure.begin_step()
        return adventure

    # ---- The tests ------------------------------------------------------------------
    def test_the_host_plays_the_story_and_the_partner_plays_beside_him(self):
        self.assertEqual((self.host.scene, self.guest.scene), ("adventure", "coop"))
        self.frame(3)
        adventure = self.play.adventure
        self.assertIsNotNone(adventure)  # a new story (no saved game)
        guest = self.guest.coop
        # The partner sees the host's map, the arc's card, and plays Vegeta
        self.run_until(lambda: guest.world is not None)
        self.assertEqual(guest.world.current_map, adventure.world.current_map)
        self.assertEqual(self.guest.character.character_name, "vegeta_log2")
        self.assertIsNotNone(guest.card)
        self.assertTrue(guest.watching)
        # The host closes the card and talks: the partner sees the same line
        self.run_until(lambda: adventure.card is None)
        self.frame(3)
        self.assertIsNone(guest.card)
        # The partner's fighter is in the host's world, on the heroes' side
        host = self.host.coop
        self.run_until(lambda: host.partner in adventure.world.partners)
        self.assertIs(host.partner.team, HEROES)
        self.assertIn(host.partner, adventure.world.combat.heroes)
        # ...where the partner's own game put it
        self.guest.character.position[0] += 40
        self.guest.character.update()
        self.frame(10)
        self.assertAlmostEqual(host.partner.position[0], self.guest.character.position[0], delta=4)
        # The host's hero is drawn in the partner's game
        self.assertIsNotNone(guest.host_hero)
        self.assertEqual(guest.host_hero.character_name, adventure.hero.character_name)

    def test_in_a_fight_the_partner_plays_the_ally_and_both_hit_and_get_hit(self):
        self.frame(3)
        self.run_until(lambda: self.play.adventure.card is None)
        adventure = self.at(0, 5, "new_namek")  # Gohan and Vegeta against Frieza's first form
        self.run_until(lambda: adventure.fight is not None)
        self.assertEqual(adventure.fight.allies, [])  # (Vegeta: the partner)
        guest = self.guest.coop
        self.run_until(lambda: guest.world is not None and guest.world.opponents and not guest.watching)
        self.assertEqual(self.guest.character.character_name, "vegeta_log2")
        frieza = adventure.fight.foes[0]
        puppet = guest.world.opponents[0]
        self.assertEqual(puppet.character_name, "frieza_first")
        # The partner's hit lands on the host's Frieza
        before = frieza.hp
        guest.world.combat._hit_target(puppet, 100, self.guest.character.feet.center, attacker=self.guest.character)
        self.frame(2)
        self.assertLess(frieza.hp, before)
        # ...and shows its red digits in the partner's game only
        self.assertTrue(guest.world.combat.damage_numbers.numbers)
        # Frieza's hit on the partner: the partner's game applies it
        partner = self.host.coop.partner
        before = self.guest.character.hp
        adventure.world.combat._hit_target(partner, 50, frieza.feet.center)
        self.frame(2)
        self.assertLess(self.guest.character.hp, before)
        # Knocked out, the partner is up again once the fight is over
        self.guest.character.hp = 0
        self.frame(60)
        frieza.hp = 0
        self.run_until(lambda: adventure.fight is None)
        self.frame(5)
        self.assertEqual(self.guest.character.hp, self.guest.character.max_hp)

    def test_the_partner_sees_the_hosts_scenes_and_only_watches(self):
        self.frame(3)
        self.run_until(lambda: self.play.adventure.card is None)
        adventure = self.at(0, 6, "new_namek")  # Frieza transforms, strikes Krillin down
        guest = self.guest.coop
        self.run_until(lambda: adventure.cutscene is not None and "krillin_namek" in adventure.cutscene.actors)
        self.frame(3)
        self.assertIn("krillin_namek", {person.who for person in guest.world.get_map().folk})
        self.assertTrue(guest.watching)
        self.assertNotIn(self.guest.character, guest.world.get_map().group)  # (it only watches)

    def test_when_the_partner_leaves_the_host_goes_on_alone(self):
        self.frame(3)
        host = self.host.coop
        self.run_until(lambda: host.partner is not None and host.partner in self.play.adventure.world.partners)
        self.guest.back_to_menu()
        self.frame(2)
        self.assertTrue(host.left)
        self.assertEqual(self.play.adventure.world.partners, [])
        self.assertEqual(self.host.scene, "adventure")

    def test_when_the_host_leaves_the_partner_goes_back_to_the_menu(self):
        self.frame(3)
        self.host.back_to_menu()
        self.frame(2)
        self.assertEqual(self.guest.coop.ended, "left")
        self.ticks += 5000
        self.frame(2)
        self.assertEqual(self.guest.scene, "menu")


class CoopMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def test_story_for_2_players_is_its_own_entry_and_opens_its_lobby(self):
        self.assertIn("story2", [item for item, _, _ in Menu.MAIN_ITEMS])
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution, game.controls)
        if not story.playable():
            self.skipTest("story maps or sheets not installed (setup.sh)")
        with patch.object(game.net, "connect"):
            game.menu.choose("story2")
            game.loop_once([])
        self.assertEqual(game.scene, "lobby")
        self.assertTrue(game.lobby.coop)
        # Only story rooms are shown; creating one makes a story room
        game.lobby.net = type("Net", (), {"connected": True, "sent": [], "status": "connected",
                                          "send": lambda self, m: self.sent.append(m) or True})()
        game.lobby.rooms = []
        game.lobby.create_room()
        self.assertEqual(game.lobby.net.sent[-1]["mode"], "story")


if __name__ == "__main__":
    unittest.main()


class CoopThroughTheServerTests(CoopTests):
    """The same, through a real lobby server: a story room, then the two
    games over real connections."""

    def setUp(self):
        import time
        from net import NetClient
        from test_online_server import ServerThread, wait_for
        self.folder = tempfile.mkdtemp()
        self.ticks = 1000
        for patcher in (patch("story.user_settings.settings_path",
                              return_value=os.path.join(self.folder, "user_settings.json")),
                        patch("pygame.time.get_ticks", side_effect=lambda: self.ticks)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.server = ServerThread()
        self.addCleanup(self.server.stop)
        nets = []
        for name in ("Ann", "Bob"):
            net = NetClient()
            net.connect("127.0.0.1", self.server.port)
            wait_for(net, "welcome")
            net.send({"t": "hello", "name": name, "character": "goku", "version": 5})
            wait_for(net, "rooms")
            self.addCleanup(net.close)
            nets.append(net)
        host_net, guest_net = nets
        host_net.send({"t": "create", "mode": "story", "map": "map"})
        room = wait_for(host_net, "waiting")["room"]
        guest_net.send({"t": "join", "room": room})
        starts = wait_for(host_net, "start"), wait_for(guest_net, "start")
        self.host, self.guest = self._game(host_net), self._game(guest_net)
        self.host.start_coop(starts[0])
        self.guest.start_coop(starts[1])
        self.play = self.host.scenes["adventure"].play
        self._sleep = time.sleep

    def frame(self, count=1, host_events=(), guest_events=()):
        for _ in range(count):
            super().frame(1, host_events, guest_events)
            host_events = guest_events = ()
            self._sleep(0.002)  # (the messages cross the server)

    def test_the_host_plays_the_story_and_the_partner_plays_beside_him(self):
        self.frame(3)
        guest = self.guest.coop
        self.run_until(lambda: guest.world is not None)
        self.assertEqual(self.guest.character.character_name, "vegeta_log2")
        host = self.host.coop
        self.run_until(lambda: host.partner is not None and host.partner in self.play.adventure.world.partners)
        self.assertEqual(host.partner.player_name, "Bob")

    # (the others need no server)
    test_in_a_fight_the_partner_plays_the_ally_and_both_hit_and_get_hit = None
    test_the_partner_sees_the_hosts_scenes_and_only_watches = None
    test_when_the_partner_leaves_the_host_goes_on_alone = None
    test_when_the_host_leaves_the_partner_goes_back_to_the_menu = None
