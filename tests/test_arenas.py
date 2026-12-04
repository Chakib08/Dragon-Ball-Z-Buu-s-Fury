"""Arenas: built from map pictures, chosen after the teams, fought on in
arcade and online (arenas.py, tools/build_arenas.py)."""

import json
import os
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import arenas  # noqa: E402
import png_to_map  # noqa: E402
from menu import Menu, State  # noqa: E402
from utils.config import Config  # noqa: E402
from average_stats import use_average_stats  # noqa: E402

GRASS, WATER = (96, 168, 64), (64, 120, 232)


class ArenaCase(unittest.TestCase):
    """A built arena "test_arena" (grass, a lake on the left) in a
    temporary folder the game finds its arenas in."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))
        cls.folder = tempfile.mkdtemp()
        picture = pygame.Surface((640, 480))
        picture.fill((71, 255, 187))  # a rip's mint background around the area
        picture.fill(GRASS, (40, 40, 480, 320))
        picture.fill(WATER, (40, 40, 80, 320))
        path = os.path.join(cls.folder, "rip.png")
        pygame.image.save(picture, path)
        png_to_map.convert(path, "test_arena", out_dir=cls.folder, crop=(20, 20, 520, 360), water=True,
                           block_colours=[(71, 255, 187)], walk_areas=[(40, 40, 520, 360)],
                           thumbnail=os.path.join(cls.folder, "test_arena_thumb.png"))

    def setUp(self):
        use_average_stats(self)
        entries = [{"id": "map", "name": "Goku's Home", "builtin": True},
                   {"id": "test_arena", "name": "Test Arena", "source": "rip"},
                   {"id": "not_built", "name": "Not Built", "source": "missing"}]
        for patcher in (patch("arenas.arenas_dir", return_value=self.folder),
                        patch("arenas._entries", entries)):
            patcher.start()
            self.addCleanup(patcher.stop)


class ArenaTests(ArenaCase):
    def test_only_built_arenas_are_offered(self):
        self.assertEqual(arenas.available(), ("map", "test_arena"))
        self.assertEqual(arenas.name("test_arena"), "Test Arena")
        self.assertIsNotNone(arenas.thumbnail("test_arena"))

    def test_the_arena_comes_after_the_opponents_and_starts_the_fight(self):
        resolution = (1200, 540)
        screen = pygame.Surface(resolution)
        key = lambda code: pygame.event.Event(pygame.KEYDOWN, key=code)
        menu = Menu(resolution)
        menu.state = State.ENEMY_SELECT
        menu.launch_menu(screen, resolution, [key(pygame.K_RETURN)])
        self.assertEqual(menu.state, State.MAP_SELECT)
        menu.launch_menu(screen, resolution, [])
        self.assertEqual(set(menu.arena_rects), {"map", "test_arena"})
        menu.launch_menu(screen, resolution, [key(pygame.K_RIGHT)])
        self.assertEqual(menu.selected_arena, "test_arena")
        self.assertFalse(menu.isPlaying)
        menu.launch_menu(screen, resolution, [key(pygame.K_RETURN)])
        self.assertTrue(menu.isPlaying)

    def test_an_arcade_fight_happens_on_the_chosen_arena(self):
        from game import Game
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution)
        game.menu.selected_arena = "test_arena"
        game.menu.selected_enemies = ["gohan", "vegeta"]
        game.start_story()
        game_map = game.map_manager.get_map()
        self.assertEqual(game.map_manager.world_file, "test_arena")
        spawn = game_map.get_object("spawn_world")
        self.assertAlmostEqual(game.character.rect.midbottom[0], spawn.x, delta=1)
        self.assertEqual(game_map.portals, [])
        self.assertEqual(len(game_map.npcs), 2)
        # The lake is blocked
        self.assertTrue(any(rect.collidepoint(40, 100) for rect in game_map.collisions))
        for _ in range(30):
            game.loop_once([])

    def test_a_missing_arena_falls_back_to_gokus_home(self):
        from map import MapManager
        from saiyan import Saiyan
        manager = MapManager(pygame.display.get_surface(), Saiyan(0, 0, False, "goku"), arena_name="not_built")
        self.assertEqual(manager.world_file, "map")


class ConfigTests(unittest.TestCase):
    """The arenas of Config/arenas.json and the pictures setup.sh installs."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "Config", "arenas.json"), encoding="utf-8") as file:
            cls.entries = json.load(file)["arenas"]

    def test_setup_installs_every_arenas_picture(self):
        with open(os.path.join(ROOT, "setup.sh"), encoding="utf-8") as file:
            installed = dict(reversed(pair) for pair in
                             re.findall(r'"(maps/\S+)\s+Graphics/assets/maps/(\S+)\.png"', file.read()))
        for entry in self.entries:
            if entry.get("builtin"):
                continue
            with self.subTest(arena=entry["id"]):
                path = installed[entry["source"]]
                # dbz-assets keeps the two games' maps apart
                self.assertRegex(path, r"^maps/(bf|log2)/")
                if entry["source"].startswith("log2-"):
                    self.assertEqual(path, f"maps/log2/{entry['source'][5:]}.png")

    def test_a_map_is_built_again_when_its_entry_changes(self):
        """setup.sh keeps the maps already built: unless how they are made
        changed (better walls reach everyone who sets up again)."""
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import build_arenas
        entry = dict(next(e for e in self.entries if e["id"] == "cell_games"))
        folder = tempfile.mkdtemp()
        calls = []
        with patch.object(build_arenas, "OUT", folder), \
                patch.object(build_arenas.png_to_map, "convert", side_effect=lambda *a, **k: calls.append(k)), \
                patch.object(build_arenas.os.path, "exists", return_value=True):
            self.assertEqual(build_arenas.build(entry), "built")
            self.assertEqual(build_arenas.build(entry), "kept")
            entry["blocked"] = [[0, 0, 8, 8]]
            self.assertEqual(build_arenas.build(entry), "built")
            with patch.object(build_arenas, "BUILD_VERSION", build_arenas.BUILD_VERSION + 1):
                self.assertEqual(build_arenas.build(entry), "built")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0]["min_island"], 3)  # (its own: keeps the small ledges)

    def test_no_arena_twice(self):
        ids = [entry["id"] for entry in self.entries]
        self.assertEqual(len(ids), len(set(ids)))

    def test_everyone_can_reach_everyone_in_the_built_arenas(self):
        import pytmx
        for entry in self.entries:
            path = os.path.join(ROOT, "Graphics", "assets", "arenas", f"{entry['id']}.tmx")
            if entry.get("builtin") or not os.path.exists(path):
                continue
            with self.subTest(arena=entry["id"]):
                data = pytmx.TiledMap(path)
                walls = [pygame.Rect(int(o.x), int(o.y), int(o.width), int(o.height))
                         for o in data.objects if o.type == "collision"]
                points = {o.name: (o.x, o.y) for o in data.objects if o.name and o.type != "collision"}
                start = tuple(int(value // 8) for value in points["spawn_world"])
                seen, todo = {start}, [start]
                while todo:
                    x, y = todo.pop()
                    for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        feet = pygame.Rect(cell[0] * 8 - 7, cell[1] * 8 - 4, 14, 8)
                        if cell not in seen and feet.collidelist(walls) == -1:
                            seen.add(cell)
                            todo.append(cell)
                targets = [points["spawn_rival"]]
                targets += [(points[f"vegeta_path_{i}"][0] + 16, points[f"vegeta_path_{i}"][1] + 32) for i in range(4)]
                for x, y in targets:
                    self.assertTrue(any((int(x // 8) + dx, int(y // 8) + dy) in seen
                                        for dx in (-1, 0, 1) for dy in (-1, 0, 1)), (x, y))


class OnlineArenaTests(ArenaCase):
    def test_both_players_fight_on_the_hosts_arena_on_its_two_spawns(self):
        import online
        from test_online_match import FakeNet, fake_game
        net_a, net_b = FakeNet(), FakeNet()
        a = online.OnlineMatch(fake_game("goku"), net_a, {"slot": 0, "map": "test_arena",
                                                          "opponent": {"character": "vegeta"}})
        b = online.OnlineMatch(fake_game("vegeta"), net_b, {"slot": 1, "map": "test_arena",
                                                            "opponent": {"character": "goku"}})
        for match in (a, b):
            self.assertEqual(match.arena, "test_arena")
        game_map = a.game.map_manager.get_map()
        spawn, rival = game_map.get_object("spawn_world"), game_map.get_object("spawn_rival")
        self.assertAlmostEqual(a.player.rect.midbottom[0], spawn.x, delta=1)
        self.assertAlmostEqual(b.player.rect.midbottom[0], rival.x, delta=1)
        self.assertEqual((a.player.facing, b.player.facing), ("Right", "Left"))
        # Each sees the other where it really is
        self.assertAlmostEqual(a.opponent.position[0], b.player.position[0], delta=1)

    def test_an_arena_this_game_lacks_is_goku_s_home(self):
        import online
        from test_online_match import FakeNet, fake_game
        match = online.OnlineMatch(fake_game("goku"), FakeNet(), {"slot": 0, "map": "../../etc",
                                                                  "opponent": {"character": "vegeta"}})
        self.assertEqual(match.arena, "map")

    def test_the_lobby_creates_rooms_on_its_arena_and_shows_theirs(self):
        import online
        from test_online_match import FakeNet
        net = FakeNet()
        net.connect = lambda host, port: None
        lobby = online.LobbyScreen(net, (1200, 540), "goku", name="Chakib", arena="test_arena")
        lobby.create_room("1v1")
        self.assertEqual(net.sent[-1]["map"], "test_arena")
        self.assertEqual(lobby.room_label({"host": "Bob", "character": "vegeta", "mode": "1v1",
                                           "map": "test_arena"}), "1v1: Bob (Vegeta) - Test Arena")


class ServerArenaTests(unittest.TestCase):
    def test_a_room_keeps_its_arena_and_refuses_odd_names(self):
        sys.path.insert(0, os.path.join(ROOT, "server"))
        import lobby_server
        self.assertEqual(lobby_server.Room(1, None, "1v1", "kamis_lookout").map, "kamis_lookout")
        self.assertEqual(lobby_server.Room(1, None, "1v1", "../../x").map, "map")
        self.assertEqual(lobby_server.Room(1, None, "1v1", None).map, "map")


if __name__ == "__main__":
    unittest.main()
