"""Story mode: its script and world (Config/story*.json) hold together, and
the engine plays them (story.py, story_world.py, story_scene.py)."""

import json
import math
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytmx

import arenas
import roster
import story
import story_world
from game import Game
from menu import Menu
from npc import HEROES, SaiyanNPC
from pathmanager import PathManager
from story_folk import Folk, Pickup
from story_scene import Adventure, StoryHero
from story_screens import StoryDialog, StoryMenu, face
from utils.config import Config

from average_stats import steady_module_fixtures

setUpModule, tearDownModule = steady_module_fixtures()


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode="")


def every_step():
    """(where it is, arc or quest, step) of the whole script."""
    for index, arc in enumerate(story.arcs()):
        for number, step in enumerate(arc["steps"]):
            yield f"{arc['id']} {number + 1}", arc, step
    for quest in story.side_quests():
        for number, step in enumerate(quest["steps"]):
            yield f"{quest['id']} {number + 1}", quest, step


def load_map(name, cache={}):
    if name not in cache:
        data = pytmx.TiledMap(PathManager.map_path(name))
        walls = [pygame.Rect(o.x, o.y, o.width, o.height) for o in data.objects if o.type == "collision"
                 and not (o.name or "").startswith(("exit_", "enter_", "spawn_"))]
        game_map = story_world.StoryMap(name, walls, None, data, [], [], None)
        game_map.setup(name)
        cache[name] = game_map
    return cache[name]


class StoryCase(unittest.TestCase):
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

    # ---- Playing ------------------------------------------------------------------
    def open(self):
        self.game = Game((1200, 540), "test", fullscreen=False)
        self.game.menu = Menu(self.game.resolution, self.game.controls)
        self.game.menu.choose("story")
        self.frame()
        self.play = self.game.scenes["adventure"].play
        return self.play.adventure

    def frame(self, count=1, events=()):
        for _ in range(count):
            self.ticks += 17
            self.game.loop_once(list(events))
            events = ()

    def settle(self):
        """Read what is said, and wait for the map to be there."""
        adventure = self.play.adventure
        for turn in range(5000):
            if not adventure.busy and not adventure.world.transitioning:
                return
            self.frame(1, [key(pygame.K_RETURN)] if turn % 3 == 0 else [])
        self.fail("someone never stops talking")

    def at(self, arc, step, place, quest=None):
        """A game at a step of the story, on that map, nothing being said."""
        adventure = self.open()
        progress = adventure.progress
        progress.arc, progress.step, progress.count = arc, step, 0
        progress.hero = progress.form = progress.forms = None
        adventure.dialogs.clear()
        adventure.card = None
        adventure.begun = (arc, step)
        adventure.build(place)
        return adventure

    def step_to(self, adventure, who):
        game_map = adventure.world.get_map()
        person = next(person for person in game_map.folk if person.who == who)
        for other in list(game_map.folk):
            if other is not person:
                game_map.folk.remove(other)
        adventure.world._place(game_map.spot(person.feet.midbottom, [person.body], 4))
        return person


class ScriptTests(StoryCase):
    def test_it_starts_on_namek_against_frieza_and_has_many_arcs(self):
        first = story.arcs()[0]
        self.assertEqual(first["hero"], "gohan_teen")
        foes = [foe for step in first["steps"] if step["do"] == "fight" for foe, _ in step["foes"]]
        # Each of his forms, as in the anime, the last one at 100%
        self.assertEqual(foes, ["frieza_first", "frieza_second", "frieza_second", "frieza_third", "frieza_final",
                                "frieza_final", "frieza_final"])
        heroes = [step["become"]["hero"] for step in first["steps"] if step["do"] == "fight" and step.get("become")]
        self.assertEqual(heroes, ["piccolo", "piccolo", "vegeta_log2", "goku_log2", "goku_log2"])
        # Neither Krillin nor Nail fights
        fighters = {name for step in first["steps"] if step["do"] == "fight"
                    for name, _ in [*step["foes"], *step.get("allies", ())]}
        self.assertFalse(fighters & {"krillin_namek", "krillin", "nail"})
        # Frieza is stronger than the hero in every fight, but the last one
        strengths = [step["foes"][0][1]["stronger"] for step in first["steps"] if step["do"] == "fight"]
        self.assertTrue(all(times > 2 for times in strengths[:-1]))
        self.assertLess(strengths[-1], 1)
        self.assertGreaterEqual(len(story.arcs()), 12)
        # The hero changes with the arcs
        self.assertGreaterEqual(len({arc["hero"] for arc in story.arcs()}), 8)
        self.assertGreaterEqual(len(story.side_quests()), 15)

    def test_every_step_is_complete(self):
        world = story_world.world()["maps"]
        folk = story.data()["people"]["folk"]
        for name, _, step in every_step():
            with self.subTest(step=name):
                self.assertIn(step["do"], story.STEP_KINDS)
                for place in (step.get("map"), step.get("warp")):
                    if place:
                        self.assertIn(place, world)
                        self.assertTrue(story_world.map_built(place), place)
                if step["do"] != "scene":
                    self.assertTrue(step["text"])
                if step["do"] in ("talk", "go", "collect", "fight"):
                    self.assertTrue(step["map"])
                if step["do"] == "talk":
                    self.assertTrue(step["say"])
                    who = step["who"]
                    self.assertTrue("sheet" in folk.get(who, {}) or roster.installed(who), who)
                if step["do"] == "kill":
                    self.assertIn(step["kind"], story.data()["people"]["wild"])
                    self.assertTrue(step["map"])
                if step["do"] == "collect":
                    self.assertIn(step["item"], story.QUEST_ITEMS)
                if step["do"] == "fight":
                    for foe, _ in step["foes"]:
                        self.assertTrue(roster.installed(foe), foe)
                    if step.get("music"):
                        self.assertTrue(os.path.exists(PathManager.soundtrack(step["music"])))
                for item in (*step.get("give", {}), *step.get("take", {})):
                    self.assertIn(item, {"xp", "zeni", *story.ITEMS, *story.QUEST_ITEMS})
                if step.get("become"):
                    self.assertTrue(roster.installed(step["become"]["hero"]))

    def test_whoever_speaks_has_a_name_and_a_portrait(self):
        for name, owner, step in every_step():
            for who, line in (*step.get("say", ()), *step.get("after", ()), *owner.get("say", ())):
                with self.subTest(step=name, who=who):
                    self.assertTrue(line)
                    self.assertTrue(story.person_name(who))
                    self.assertIsNotNone(face(who))

    def test_what_is_taken_was_collected_before(self):
        for owner in (*story.arcs(), *story.side_quests()):
            bag = {}
            for step in owner["steps"]:
                if step["do"] == "collect":
                    bag[step["item"]] = bag.get(step["item"], 0) + step["n"]
                for item, count in step.get("give", {}).items():
                    bag[item] = bag.get(item, 0) + count
                for item, count in step.get("take", {}).items():
                    with self.subTest(quest=owner["id"], item=item):
                        self.assertGreaterEqual(bag.get(item, 0), count)

    def test_side_quests_are_given_by_someone_who_is_there(self):
        for quest in story.side_quests():
            with self.subTest(quest=quest["id"]):
                people = story_world.map_info(quest["map"]).get("folk", ())
                entry = next((person for person in people if person["who"] == quest["giver"]), None)
                self.assertIsNotNone(entry)
                self.assertLessEqual(entry.get("from", 0), quest.get("to", 999))
                self.assertGreaterEqual(entry.get("to", 999), quest.get("from", 0))
                self.assertTrue(quest["reward"])

    def test_the_heros_final_technique_is_his(self):
        for name, owner, step in every_step():
            if step.get("finisher"):
                with self.subTest(step=name):
                    # Who the hero is by then: the arc's, or whom an earlier
                    # step made him (Vegeta turned Majin Vegeta by Babidi)
                    who, forms = owner["hero"], owner.get("forms")
                    for earlier in owner["steps"][:owner["steps"].index(step)]:
                        become = earlier.get("become") or {}
                        who, forms = become.get("hero", who), become.get("forms", forms)
                    hero = StoryHero(who, story.Progress(), forms)
                    self.assertIn(step["finisher"], [technique.id for technique in hero.techniques])


class WorldTests(StoryCase):
    def test_every_map_is_built_and_wide_enough(self):
        self.assertGreaterEqual(len(story_world.world()["maps"]), 90)
        for name in story_world.world()["maps"]:
            with self.subTest(map=name):
                self.assertTrue(story_world.map_built(name))
                self.assertGreater(len(load_map(name).cells), 40)

    def test_every_way_can_be_walked_into_and_out_of(self):
        for name in story_world.world()["maps"]:
            game_map = load_map(name)
            for rect, target, _ in game_map.exits:
                with self.subTest(map=name, to=target):
                    self.assertTrue(any(pygame.Rect(x * 8 - 6, y * 8 - 5, 12, 10).colliderect(rect.inflate(4, 4))
                                        for x, y in game_map.cells))
                    spot = game_map.spot(rect.center)
                    self.assertLess(math.dist(spot, rect.center), 70)
                    feet = pygame.Rect(0, 0, 10, 6)
                    feet.midbottom = spot
                    # One does not go straight back
                    self.assertFalse(any(feet.colliderect(other) for other, _, _ in game_map.exits))

    def test_every_map_is_reached_on_foot_from_where_one_lands(self):
        world = story_world.world()
        for name, info in world["maps"].items():
            with self.subTest(map=name):
                self.assertIsNotNone(story_world.route(world["regions"][info["region"]]["hub"], name))

    def test_there_are_rooms_to_enter(self):
        inside = [name for name, info in story_world.world()["maps"].items() if info.get("inside")]
        self.assertGreaterEqual(len(inside), 30)
        self.assertIn("house", {target for _, target, _ in story_world.links("east_district_439")})

    def test_everyone_stands_on_ground_one_can_reach(self):
        for name, info in story_world.world()["maps"].items():
            game_map = load_map(name)
            for person in info.get("folk", ()):
                with self.subTest(map=name, who=person["who"]):
                    spot = game_map.spot(game_map.local_point(person["at"]))
                    self.assertLess(math.dist(spot, game_map.local_point(person["at"])), 90)
                    self.assertIsNotNone(Folk(person["who"], spot).image)

    def test_story_maps_are_not_offered_as_arenas(self):
        with open(os.path.join(Config.ROOT_DIR, "Config", "story_maps.json"), encoding="utf-8") as file:
            ids = {entry["id"] for entry in json.load(file)["maps"]}
        self.assertFalse(ids & set(arenas.available()))

    def test_setup_installs_what_the_story_needs(self):
        with open(os.path.join(Config.ROOT_DIR, "setup.sh"), encoding="utf-8") as file:
            text = file.read()
        for entry in story_world.sources().values():
            if not entry.get("builtin"):
                self.assertIn(f"Graphics/assets/maps/{entry['source']}.png", text)
        for person in story.data()["people"]["folk"].values():
            if "sheet" in person:
                self.assertIn(person["sheet"], text)
        self.assertIn("Graphics/assets/npc/items.png", text)

    def test_wild_enemies_are_not_playable_characters(self):
        for kind in story.data()["people"]["wild"]:
            self.assertNotIn(kind, roster.characters())


class PlayTests(StoryCase):
    def test_the_player_does_not_choose_the_character(self):
        adventure = self.open()
        self.assertEqual(self.game.scene, "adventure")
        self.assertEqual(self.game.character.character_name, "gohan_teen")
        self.assertIsNotNone(adventure.card)  # "Arc 1 - Showdown on Namek"

    def run_until(self, done, limit=4000):
        """Play (reading what is said) until done() is true."""
        adventure = self.play.adventure
        for turn in range(limit):
            if done():
                return
            self.frame(1, [key(pygame.K_RETURN)] if adventure.busy and turn % 3 == 0 else [])
        self.fail("it never happened")

    def test_the_first_arc_from_beginning_to_end(self):
        adventure = self.open()
        self.settle()
        self.assertEqual(adventure.world.current_map, "new_namek")
        self.step_to(adventure, "krillin_namek")
        adventure.talk()
        self.settle()
        self.step_to(adventure, "dende")
        adventure.talk()
        self.settle()
        self.assertEqual(adventure.progress.step, 2)
        adventure.world.arrive("namek_temple1")
        self.frame(2)
        self.settle()
        for _ in range(8):
            if adventure.progress.step != 2:
                break
            next(npc for npc in adventure.world.get_map().npcs if npc.hp > 0).hp = 0
            self.frame(2)
            self.settle()
        self.assertGreater(adventure.progress.level, 1)
        # The Dragon Balls are gone: Vegeta waits for Goku to heal, at his ship
        adventure.world.arrive("namek_temple3")
        self.frame(2)
        self.settle()
        self.assertEqual(adventure.progress.step, 4)
        self.assertEqual(story_world.zone("new_namek", adventure.progress), story_world.HOSTILE)
        adventure.world.arrive("namek_ship")
        self.frame(2)
        self.settle()
        self.step_to(adventure, "vegeta_log2")
        adventure.talk()
        self.settle()
        self.assertEqual(adventure.progress.step, 5)
        adventure.world.arrive("new_namek")
        # Gohan and Vegeta against his first form, much stronger than Gohan
        self.run_until(lambda: adventure.fight is not None)
        self.assertEqual(adventure.world.get_map().folk, [])  # the Namekians are gone
        frieza = adventure.fight.foes[0]
        self.assertEqual(frieza.character_name, "frieza_first")
        self.assertEqual(frieza.max_hp, round(3 * adventure.hero.max_hp))
        vegeta, = adventure.fight.allies
        self.assertEqual(vegeta.character_name, "vegeta_log2")
        self.assertTrue(vegeta.form_locked)
        self.assertLess(vegeta.attack_damage, SaiyanNPC(0, 0, False, "vegeta_log2", 0, [], team=HEROES).attack_damage)
        frieza.hp = 0
        # He transforms before our eyes, and strikes Krillin down
        self.run_until(lambda: adventure.cutscene is not None)
        self.assertTrue(self.game.input_locked)
        actors = adventure.cutscene.actors
        self.run_until(lambda: "frieza_second" in actors)
        self.assertNotIn("frieza_first", actors)
        self.run_until(lambda: "krillin_namek" in actors)
        krillin = actors["krillin_namek"]
        landing = krillin.feet.bottom  # (he flies in: lands lower)
        self.run_until(lambda: krillin.playing is not None and krillin.playing["frames"] == krillin.pose_frames("Faint"))
        self.assertGreater(krillin.feet.bottom, landing)

        def hold_on(hero_name, foe_name):
            self.run_until(lambda: adventure.fight is not None and adventure.fight.foes[0].character_name == foe_name)
            self.assertEqual(self.game.character.character_name, hero_name)
            self.assertIn("survive", adventure.fight.step)
            adventure.hero.hp = adventure.hero.max_hp = 10 ** 6
            adventure.fight.elapsed = adventure.fight.step["survive"]

        # The second form crushes Gohan and Vegeta; Piccolo arrives, takes off
        # his weights, and is the one who wins
        hold_on("gohan_teen", "frieza_second")
        self.run_until(lambda: adventure.cutscene is not None and "piccolo" in adventure.cutscene.actors)
        self.run_until(lambda: adventure.fight is not None)
        self.assertEqual((self.game.character.character_name, self.game.character.form), ("piccolo", "ssj"))
        self.assertEqual(adventure.fight.foes[0].character_name, "frieza_second")
        adventure.fight.foes[0].hp = 0
        # The third form overpowers Piccolo and Gohan, and beams Piccolo down
        hold_on("piccolo", "frieza_third")
        self.run_until(lambda: self.game.character.action is not None
                       and self.game.character.action["name"] == "knocked_out")
        # The final form beats Vegeta and Gohan
        hold_on("vegeta_log2", "frieza_final")
        # He kills Dende; Goku arrives, and Frieza kills Vegeta
        self.run_until(lambda: adventure.cutscene is not None and "dende" in adventure.cutscene.actors)
        self.run_until(lambda: "goku_log2" in adventure.cutscene.actors)
        self.run_until(lambda: self.game.character.action is not None
                       and self.game.character.action["name"] == "knocked_out")
        self.assertIsNone(adventure.fight)
        # Final form against Goku, who cannot transform yet
        self.run_until(lambda: adventure.fight is not None and self.game.character.character_name == "goku_log2")
        self.assertEqual(adventure.fight.foes[0].character_name, "frieza_final")
        self.assertEqual(self.game.character.super_levels, [])
        adventure.fight.foes[0].hp = 0
        # Krillin is lifted, blows up, and Goku becomes a Super Saiyan
        self.run_until(lambda: adventure.cutscene is not None and "krillin_namek" in adventure.cutscene.actors)
        krillin = adventure.cutscene.actors["krillin_namek"]
        self.run_until(lambda: adventure.cutscene.current is not None and adventure.cutscene.current[0] == "lift")
        ground = krillin.feet.bottom
        self.run_until(lambda: "krillin_namek" not in adventure.cutscene.actors)
        self.assertLess(krillin.feet.bottom, ground - 20)
        self.assertNotIn(krillin, adventure.world.get_map().folk)
        self.run_until(lambda: self.game.character.form == "ssj")
        # The last fight: 100% Frieza, bigger, against Super Saiyan Goku
        self.run_until(lambda: adventure.fight is not None)
        self.assertFalse(self.game.input_locked)
        self.assertEqual((self.game.character.character_name, self.game.character.form), ("goku_log2", "ssj"))
        frieza = adventure.fight.foes[0]
        self.assertEqual((frieza.character_name, frieza.form), ("frieza_final", "ssj"))
        self.assertGreater(frieza.forms["ssj"].scale, frieza.forms["base"].scale)
        # Goku stays a Super Saiyan the whole fight: no going back, no ki burnt
        goku = self.game.character
        self.assertFalse(goku.transform())
        goku.ki = 1
        self.frame(120)
        self.assertEqual(goku.form, "ssj")
        self.assertTrue(goku.powered_up)
        self.assertGreater(goku.ki, 1)
        # His hits on Frieza show their red damage digits (the story's map too)
        combat = adventure.world.combat
        numbers = combat.damage_numbers
        combat._hit_target(frieza, 50, goku.feet.center, attacker=goku)
        with patch.object(numbers, "draw", wraps=numbers.draw) as draw:
            self.frame(1)
        self.assertTrue(numbers.numbers)
        draw.assert_called()
        self.assertLess(frieza.max_hp, adventure.hero.max_hp)  # (now, he is easy to beat)
        frieza.hp = 0
        # Namek explodes: Goku runs into his ship, and the screen turns white
        self.run_until(lambda: adventure.cutscene is not None and adventure.cutscene.hero_hidden)
        self.run_until(lambda: adventure.fade is not None and adventure.fade["colour"] == (255, 255, 255)
                       and adventure.fade_done())
        self.run_until(lambda: adventure.progress.arc == 1)
        self.assertIsNone(adventure.fade)
        self.assertEqual(self.game.character.character_name, "trunks_teen")

    def test_gohan_dies_and_trunks_becomes_a_super_saiyan(self):
        """The History of Trunks, before he goes back in time."""
        adventure = self.at(1, 0, "training_ground")
        self.assertEqual(adventure.progress.arc_data["start"], "training_ground")
        self.frame(2)
        self.step_to(adventure, "gohan_future")
        adventure.talk()
        # Nobody flies off or lands between two places: the screen goes
        # black, and they are there
        seen = {"moves": [], "fades": []}

        def watching(done):
            def check():
                cutscene = adventure.cutscene
                if cutscene is not None and cutscene.current is not None and cutscene.current[0] == "move_hero":
                    seen["moves"].append(adventure.world.current_map)
                if adventure.fade is not None and adventure.fade["to"] and \
                        (not seen["fades"] or seen["fades"][-1] != adventure.fade["colour"]):
                    seen["fades"].append(adventure.fade["colour"])
                return done()
            return check

        # Gohan sees the smoke: black, and they are in the city
        self.run_until(watching(lambda: adventure.world.current_map == "west_city"))
        self.assertIn((0, 0, 0), seen["fades"])
        self.run_until(watching(lambda: adventure.fight is not None))
        self.assertEqual([ally.character_name for ally in adventure.fight.allies], ["gohan_future"])
        self.assertEqual(self.game.character.super_levels, [])
        self.assertEqual(adventure.fight.step["survive"], 90)
        for android in adventure.fight.foes:  # much stronger than Trunks
            self.assertEqual(android.max_hp, round(2.5 * adventure.hero.max_hp))
        adventure.hero.hp = adventure.hero.max_hp = 10 ** 6
        adventure.fight.elapsed = adventure.fight.step["survive"]
        # Gohan knocks Trunks out: he falls, and everything goes black
        self.run_until(lambda: self.game.character.action is not None
                       and self.game.character.action["name"] == "knocked_out")
        self.run_until(lambda: adventure.fade is not None and adventure.fade["colour"] == (0, 0, 0)
                       and adventure.fade_done())
        # Next time, Gohan fights them alone: he is hit, falls, and lies there
        self.run_until(lambda: self.game.character.character_name == "gohan_future")
        self.run_until(lambda: self.game.character.action is not None
                       and self.game.character.action["name"] == "knocked_out")
        # Trunks wakes up, gets up and goes
        self.run_until(watching(lambda: self.game.character.character_name == "trunks_teen"))
        self.run_until(watching(lambda: self.game.character.action is not None
                                and self.game.character.action["name"] == "rising"))
        # ...and finds him in the ruins of Gingertown: next to him when the
        # screen clears
        self.run_until(watching(lambda: adventure.world.current_map == "ginger_town" and adventure.cutscene is not None
                                and "gohan_future" in adventure.cutscene.actors))
        gohan = adventure.cutscene.actors["gohan_future"]
        self.assertEqual(self.game.character.character_name, "trunks_teen")
        self.run_until(watching(lambda: adventure.fade is None))
        self.assertLess(math.dist(self.game.character.feet.center, gohan.feet.center), 70)
        self.assertEqual(seen["moves"], [])  # nobody flew
        seen["fades"].clear()
        # He hits the ground in anger
        self.run_until(watching(lambda: self.game.character.action is not None
                                and self.game.character.action["name"] == "pose"))
        self.assertEqual(self.game.character.action["frames"], self.game.character.frames("Anger"))
        # His own transformation: crying over Gohan, then golden
        self.assertEqual(self.game.character.frame_count("Transform"), 6)
        self.run_until(watching(lambda: self.game.character.action is not None
                                and self.game.character.action["name"] == "transform"))
        # Flashes of white as he transforms
        self.assertIn((255, 255, 255), seen["fades"])
        self.run_until(lambda: self.game.character.form == "ssj")
        self.assertIs(gohan.image, gohan.playing["frames"][-1])  # lying there
        self.assertEqual(self.game.character.character_name, "trunks_teen")
        # All turns white; years later, he goes back in time
        self.run_until(lambda: adventure.fade is not None and adventure.fade["colour"] == (255, 255, 255)
                       and adventure.fade_done())
        self.run_until(lambda: adventure.progress.arc == 2)
        self.assertEqual(self.game.character.character_name, "trunks_future")

    def test_trunks_cuts_mecha_frieza_down_before_goku_lands(self):
        adventure = self.at(2, 0, "northern_wastelands")
        adventure.begun = None
        adventure.begin_step()
        # The Z Fighters wait for Goku; Frieza and King Cold land
        team = {person.who for person in adventure.world.get_map().folk}
        self.assertTrue({"piccolo", "vegeta_log2", "krillin", "bulma"} <= team)
        self.run_until(lambda: adventure.cutscene is not None and "king_cold" in adventure.cutscene.actors)
        # His soldiers first, in front of Frieza and King Cold, the Z Fighters
        # watching from afar
        self.run_until(lambda: adventure.fight is not None)
        self.assertEqual({foe.character_name for foe in adventure.fight.foes}, {"wild_soldier"})
        folk = {person.who: person for person in adventure.world.get_map().folk}
        self.assertTrue({"piccolo", "frieza_mecha", "king_cold"} <= set(folk))
        for who in ("piccolo", "vegeta_log2", "krillin", "bulma"):
            for foe in adventure.fight.foes:
                self.assertGreater(math.dist(folk[who].feet.center, foe.feet.center), 120, who)
        self.assertLess(math.dist(folk["frieza_mecha"].feet.center, self.game.character.feet.center), 150)
        for foe in adventure.fight.foes:
            foe.hp = 0
        # Mecha Frieza: only the sword beats him, and in one blow
        self.run_until(lambda: adventure.fight is not None and adventure.fight.foes[0].character_name == "frieza_mecha")
        frieza = adventure.fight.foes[0]
        self.assertEqual(self.game.character.form, "ssj")
        frieza.take_damage(10 ** 6)
        self.assertGreaterEqual(frieza.hp, 1)
        frieza.hit_by = "sword_slash"
        frieza.take_damage(1)
        frieza.hit_by = None
        self.assertEqual(frieza.hp, 0)
        # He falls apart, and Trunks blasts King Cold
        self.run_until(lambda: adventure.cutscene is not None and "king_cold" in adventure.cutscene.actors)
        cold = adventure.cutscene.actors["king_cold"]
        self.run_until(lambda: "king_cold" not in adventure.cutscene.actors)
        self.assertNotIn(cold, adventure.world.get_map().folk)
        # Goku lands. Trunks becomes a Super Saiyan, Goku too, and Goku
        # blocks his Sword Slash
        self.run_until(lambda: adventure.cutscene is not None and "goku_log2" in adventure.cutscene.actors)
        self.run_until(lambda: self.game.character.form == "ssj")
        parried = []

        def parry():
            cutscene = adventure.cutscene
            if cutscene is not None and cutscene.current is not None and cutscene.current[0] == "parry":
                attacker, defender = cutscene.current[1]
                parried.append((attacker, defender.who, defender.animator.form,
                                defender.playing and defender.playing.get("macro"),
                                self.game.character.action and self.game.character.action["frames"]))
            return adventure.progress.step == 5
        hp = self.game.character.hp
        self.run_until(parry)
        attacker, who, form, macro, frames = parried[0]
        self.assertIs(attacker, self.game.character)
        self.assertEqual((who, form), ("goku_log2", "ssj"))
        self.assertTrue(macro.startswith("Block"))
        self.assertEqual(frames, self.game.character.frames(f"Tech sword_slash {self.game.character.facing}"))
        self.assertEqual(self.game.character.hp, hp)  # nobody is hurt
        # Then they talk, away from the others
        goku = next(person for person in adventure.world.get_map().folk if person.who == "goku_log2")
        others = [person for person in adventure.world.get_map().folk if person.who in ("piccolo", "vegeta_log2")]
        for person in others:
            self.assertGreater(abs(person.feet.centerx - goku.feet.centerx), 150)
        self.step_to(adventure, "goku_log2")
        adventure.talk()
        self.settle()
        self.step_to(adventure, "bulma")
        adventure.talk()
        self.run_until(lambda: adventure.progress.arc == 3)
        self.assertEqual(self.game.character.character_name, "goku_log2")

    def test_gokus_heart_gives_out_against_android_19(self):
        adventure = self.at(4, 2, "amenbo_gas")
        self.frame(2)
        self.settle()
        adventure.fight.foes[0].hp = 0
        # Goku falls, sick; Vegeta takes over
        self.run_until(lambda: adventure.cutscene is not None and "goku_log2" in adventure.cutscene.actors)
        self.assertEqual((self.game.character.character_name, self.game.character.form), ("vegeta_log2", "ssj"))
        goku = adventure.cutscene.actors["goku_log2"]
        self.run_until(lambda: goku.playing is not None and goku.playing["frames"] == goku.pose_frames("Faint"))
        self.run_until(lambda: adventure.fight is not None)
        self.assertEqual(adventure.fight.foes[0].character_name, "android19")
        self.assertEqual(self.game.character.character_name, "vegeta_log2")

    def hero_is(self):
        return self.game.character.character_name, self.game.character.form

    def fight_is(self, step, foe, hero):
        """Wait for the fight of that step (its foe), and who the player is
        in it."""
        adventure = self.play.adventure
        self.run_until(lambda: adventure.progress.step == step and adventure.fight is not None
                       and adventure.fight.foes[0].character_name == foe and not adventure.busy)
        self.frame(2)
        self.assertEqual(self.hero_is(), hero)
        return adventure.fight

    def test_super_vegeta_then_super_trunks_then_tien_against_cell(self):
        arc = next(index for index, data in enumerate(story.arcs()) if data["id"] == "semi")
        adventure = self.at(arc, 3, "ti_big")
        adventure.begun = None
        adventure.begin_step()
        # Super Vegeta beats Semi-Perfect Cell... and lets him become perfect
        fight = self.fight_is(3, "cell_semi_perfect", ("vegeta_log2", "ssj2"))
        fight.foes[0].hp = 1
        # Trunks tries to stop him
        fight = self.fight_is(4, "cell_semi_perfect", ("trunks", "ssj"))
        fight.foes[0].hp = 1
        # Super Trunks holds out against Perfect Cell...
        fight = self.fight_is(5, "cell_perfect", ("trunks", "ssj2"))
        self.assertIn("survive", fight.step)
        self.game.character.hp = self.game.character.max_hp = 10 ** 6
        fight.elapsed = fight.step["survive"] - 0.1
        # ...then Tien, who cannot win: he only has to last
        fight = self.fight_is(6, "cell_perfect", ("tien", "base"))
        self.assertIn("survive", fight.step)
        cell = fight.foes[0]
        self.assertGreater(cell.max_hp, 2 * self.game.character.max_hp)
        self.game.character.hp = self.game.character.max_hp = 10 ** 6
        fight.elapsed = fight.step["survive"] - 0.1
        self.run_until(lambda: adventure.progress.arc == arc + 1)

    def test_goku_fights_cell_first_and_gives_up(self):
        arc = next(index for index, data in enumerate(story.arcs()) if data["id"] == "games")
        adventure = self.at(arc, 6, "cell_games")
        adventure.begun = None
        adventure.begin_step()
        fight = self.fight_is(7, "cell_perfect", ("goku_log2", "ssj"))
        lines = [line for _, line in fight.step["after"]]
        self.assertIn("give up", " ".join(lines))
        fight.foes[0].hp = 1
        # Then Gohan, a Super Saiyan 2, against the seven Cell Juniors, with
        # all the Z Fighters (as in the Epic Fight)
        fight = self.fight_is(8, "cell_jr", ("gohan_teen", "ssj2"))
        self.assertEqual(len(fight.foes), 7)
        self.assertEqual(sorted(ally.character_name for ally in fight.allies),
                         ["goku_log2", "krillin", "piccolo", "tien", "trunks", "vegeta_log2", "yamcha"])

    def test_babidis_servants_and_the_other_world_fighters_are_in_the_main_story(self):
        """Not side quests: Yamu, Pui Pui, Mini-Yakon, Dabura and Babidi
        himself in Babidi's ship; Olibu, Pikkon and Super Janemba in the
        Other World Tournament, the last arc."""
        foes = {arc["id"]: [foe for step in arc["steps"] for foe, _ in step.get("foes", ())]
                for arc in story.arcs()}
        self.assertEqual([name for name in foes["majin"] if name in ("yamu", "puipui", "yakon", "dabura", "babidi")],
                         ["yamu", "puipui", "yakon", "dabura", "babidi"])
        self.assertEqual(story.arcs()[-1]["id"], "otherworld")
        self.assertEqual(foes["otherworld"], ["olibu", "pikkon", "janemba"])
        janemba = next(step for step in story.arcs()[-1]["steps"] if step.get("foes", [[None]])[0][0] == "janemba")
        self.assertEqual(janemba["allies"], [["pikkon", None]])

    def test_majin_vegeta_knocks_goku_out_from_behind_in_the_desert(self):
        arc = next(index for index, data in enumerate(story.arcs()) if data["id"] == "majin")
        adventure = self.at(arc, 7, "bab_core")
        adventure.begun = None
        adventure.begin_step()
        # Babidi sends them to the desert
        fight = self.fight_is(8, "goku", ("majin_vegeta", "ssj"))
        self.assertEqual(adventure.world.current_map, "diablo_desert")
        fight.foes[0].hp = 1
        self.run_until(lambda: adventure.cutscene is not None and "goku" in adventure.cutscene.actors)
        goku = adventure.cutscene.actors["goku"]
        hero = self.game.character
        struck = []

        def strike():
            cutscene = adventure.cutscene
            if cutscene is not None and cutscene.current is not None and cutscene.current[0] == "strike":
                # Goku has his back to him: he looks away from Vegeta
                side = "Left" if hero.feet.centerx > goku.feet.centerx else "Right"
                struck.append((goku.facing, side, cutscene.current[1][0] is hero))
            return bool(struck)
        self.run_until(strike)
        facing, side, by_hero = struck[0]
        self.assertTrue(by_hero)
        self.assertEqual(facing, side)
        # He falls, knocked out; Vegeta goes to face Buu alone
        self.run_until(lambda: goku.playing is not None and goku.playing["frames"] == goku.pose_frames("Faint"))
        self.fight_is(10, "buu", ("majin_vegeta", "ssj"))

    def test_majin_vegeta_finishes_buu_with_his_final_explosion_and_buu_comes_back(self):
        arc = next(index for index, data in enumerate(story.arcs()) if data["id"] == "majin")
        adventure = self.open()
        progress = adventure.progress
        # As Babidi made him (the arc's step 7)
        progress.arc, progress.step, progress.count = arc, 10, 0
        progress.hero, progress.form, progress.forms = "majin_vegeta", "ssj", ["ssj"]
        adventure.dialogs.clear()
        adventure.card = None
        adventure.build("diablo_desert")
        fight = self.fight_is(10, "buu", ("majin_vegeta", "ssj"))
        buu = fight.foes[0]
        self.assertEqual(buu.finisher, "final_explosion")
        combat = self.game.map_manager.combat
        # Nothing else beats him
        combat._hit_target(buu, 100_000, buu.feet.center, 1.0, "final_flash")
        self.assertGreater(buu.hp, 0)
        combat._hit_target(buu, 100_000, buu.feet.center, 1.0, "final_explosion")
        self.assertEqual(buu.hp, 0)
        # Then he is down for good, and Buu pulls himself back together
        self.run_until(lambda: adventure.cutscene is not None and "buu" in adventure.cutscene.actors)
        hero = self.game.character
        # Lying there, his own knock-out frames: his hair gone black
        self.assertEqual(hero.action["name"], "knocked_out")
        self.assertEqual(len(hero.action["frames"]), 4)

    def test_whoever_a_quest_sends_to_is_there_at_every_talk_step(self):
        adventure = self.open()
        adventure.card = None
        for index, arc in enumerate(story.arcs()):
            for number, step in enumerate(arc["steps"]):
                if step["do"] != "talk":
                    continue
                with self.subTest(arc=arc["id"], step=number):
                    progress = adventure.progress
                    progress.arc, progress.step = index, number
                    progress.hero = progress.form = progress.forms = None
                    game_map = adventure.world.load_map(step["map"])
                    adventure.world.populate(game_map)
                    self.assertTrue(any(person.who == step["who"] for person in game_map.folk))

    def test_one_walks_behind_a_tree_and_in_front_of_it(self):
        from overhead import Overhead
        adventure = self.at(3, 0, "east_district_439")
        group = adventure.world.get_map().group
        trees = [s for s in group.sprites() if isinstance(s, Overhead) and s.rect.width <= 96 and s.rect.height >= 40]
        if not trees:
            self.skipTest("the map pictures are not installed (setup.sh)")
        tree, hero = trees[0], adventure.hero
        for dy, behind in ((-18, True), (8, False)):
            hero.position = [tree.rect.centerx - hero.rect.width / 2, tree.rect.bottom + dy - hero.rect.height]
            hero.update()
            with self.subTest(behind=behind):
                # Nothing stops him there: only the tree's foot blocks
                self.assertFalse(any(wall.colliderect(hero.feet) for wall in adventure.world.get_map().collisions))
                self.assertEqual(group.depth_layer(tree) > group.depth_layer(hero), behind)
        self.frame(2)  # (drawn among the characters)

    def test_namek_trees_block_at_their_foot_and_houses_wholly(self):
        from overhead import Overhead
        adventure = self.at(0, 0, "new_namek")
        game_map = adventure.world.get_map()
        if not any(isinstance(s, Overhead) for s in game_map.group.sprites()):
            self.skipTest("the map pictures are not installed (setup.sh)")
        import arenas
        entry = next(e for e in arenas._load() if e["id"] == "new_namek")
        left, top = entry["crop"][:2]
        walls = game_map.collisions
        for x0, y0, x1, y1 in entry["props"]:  # its trees: (around) a pole and its top
            with self.subTest(pole=(x0, y0)):
                foot = pygame.Rect(0, 0, 4, 4)
                foot.midbottom = ((x0 + x1) // 2 - left, y1 - 3 - top)
                self.assertTrue(any(wall.colliderect(foot) for wall in walls))
                behind = foot.move(0, -40)
                self.assertFalse(any(wall.colliderect(behind) for wall in walls))
        # A house (its middle) is a wall
        houses = [s for s in game_map.group.sprites() if isinstance(s, Overhead) and s.rect.width >= 60]
        self.assertTrue(houses)
        for house in houses:
            with self.subTest(house=tuple(house.rect)):
                middle = pygame.Rect(0, 0, 4, 4)
                middle.center = house.rect.center
                self.assertTrue(any(wall.colliderect(middle) for wall in walls))

    def test_there_is_enough_to_beat_and_to_find(self):
        adventure = self.open()
        for index, arc in enumerate(story.arcs()):
            for number, step in enumerate(arc["steps"]):
                if step["do"] not in ("kill", "collect"):
                    continue
                with self.subTest(arc=arc["id"], step=number):
                    progress = adventure.progress
                    progress.arc, progress.step, progress.count = index, number, 0
                    game_map = adventure.world.load_map(step["map"])
                    adventure.world.populate(game_map)
                    if step["do"] == "kill":
                        found = [npc for npc in game_map.npcs if npc.character_name == step["kind"]]
                        self.assertGreaterEqual(len(found), min(step["n"], 6))
                    else:
                        found = [p for p in game_map.pickups if p.item == step["item"]]
                        self.assertGreaterEqual(len(found), step["n"])

    def test_people_turn_to_whoever_talks_to_them_and_block_the_way(self):
        adventure = self.at(3, 0, "east_district_439")
        person = adventure.world.get_map().folk[0]
        person.face((person.feet.centerx - 30, person.feet.centery))
        self.assertEqual(person.facing, "Left")
        hero = adventure.hero
        adventure.world._place((person.feet.centerx, person.feet.bottom + 40))
        for _ in range(60):
            hero.old_position = list(hero.position)
            hero.position[1] -= 1
            hero.update()
            adventure.world.check_collisions()
        self.assertFalse(hero.body.colliderect(person.body))

    def test_wild_enemies_fight_and_leave_xp(self):
        adventure = self.at(3, 0, "e439_forest")
        wolves = [npc for npc in adventure.world.get_map().npcs if npc.character_name == "wild_wolf"]
        self.assertGreaterEqual(len(wolves), 3)
        wolf = wolves[0]
        adventure.world._place((wolf.feet.centerx + 24, wolf.feet.bottom))
        hp = adventure.hero.hp = 100
        self.frame(400)
        self.assertTrue(wolf.combat_engaged)
        self.assertLess(adventure.hero.hp, hp + 5)
        xp = adventure.progress.xp
        wolf.hp = 0
        self.frame(2)
        self.assertGreater(adventure.progress.xp, xp)
        self.frame(400)
        self.assertNotIn(wolf, adventure.world.get_map().npcs)

    def test_they_leave_the_hero_alone_from_afar(self):
        adventure = self.at(3, 0, "e439_forest")
        for npc in adventure.world.get_map().npcs:
            self.assertEqual(npc.aggro_range, adventure.world.AGGRO)

    def test_a_quests_fight_cannot_be_left(self):
        adventure = self.at(0, 5, "new_namek")
        self.frame(2)
        self.settle()
        self.assertIsNotNone(adventure.fight)
        rect, _, _ = adventure.world.get_map().exits[0]
        adventure.world._place(rect.center)
        self.frame(5)
        self.assertFalse(adventure.world.transitioning)
        self.assertTrue(all(reason for _, _, reason in adventure.destinations()))

    def test_frieza_is_fought_in_the_middle_of_the_village_not_by_the_ship(self):
        # Every fight on Namek's village map is in its middle...
        fights = [step for step in story.arcs()[0]["steps"] if step["do"] == "fight" and step["map"] == "new_namek"]
        self.assertEqual(len(fights), 7)
        self.assertTrue(all(step.get("at") == [450, 1465] for step in fights))
        # ...where the hero and Frieza are, far from the ship he came by
        adventure = self.at(0, 5, "new_namek")
        self.frame(2)
        self.settle()
        self.assertIsNotNone(adventure.fight)
        game_map = adventure.world.get_map()
        middle = game_map.local_point((450, 1465))
        ship = game_map.local_point((375, 1870))
        feet = adventure.hero.feet.midbottom
        self.assertLess(math.dist(feet, middle), 40)
        self.assertGreater(math.dist(feet, ship), 300)
        for foe in adventure.fight.foes:
            self.assertGreater(math.dist(foe.feet.midbottom, ship), 250)

    def test_knocked_out_one_tries_again(self):
        adventure = self.at(0, 5, "new_namek")
        self.frame(2)
        self.settle()
        adventure.hero.hp = 0
        self.frame(200)
        self.assertIsNotNone(adventure.result)
        self.frame(1, [key(pygame.K_RETURN)])
        self.assertIsNone(adventure.result)
        self.assertEqual(adventure.hero.hp, adventure.hero.max_hp)
        self.frame(2)
        self.settle()
        self.assertIsNotNone(adventure.fight)
        self.assertEqual((adventure.progress.arc, adventure.progress.step), (0, 5))

    def test_a_fight_to_survive_ends_with_the_time(self):
        adventure = self.at(5, 6, "west_city_highway")
        self.frame(2)
        self.settle()
        adventure.hero.hp = adventure.hero.max_hp = 10 ** 6
        adventure.fight.elapsed = adventure.fight.step["survive"] - 0.1
        self.frame(30)
        self.assertIsNone(adventure.fight)

    def test_the_spirit_bomb_is_needed_against_kid_buu(self):
        adventure = self.at(15, 3, "king_kais_planet")
        self.frame(2)
        self.settle()
        buu = adventure.fight.foes[0]
        buu.take_damage(10 ** 6)
        self.assertGreater(buu.hp, 0)
        buu.hit_by = "spirit_bomb"
        buu.take_damage(10 ** 6)
        self.assertEqual(buu.hp, 0)
        self.assertTrue([npc for npc in adventure.world.get_map().npcs if npc.team == HEROES])

    def test_a_side_quest(self):
        adventure = self.at(3, 0, "roshis_island")
        person = self.step_to(adventure, "maron")
        self.assertEqual(adventure.offer_of(person)["id"], "maron")
        adventure.talk()
        self.settle()
        self.assertIn("maron", adventure.progress.quests)
        letter = next(p for p in adventure.world.get_map().pickups if p.item == "paper")
        adventure.world._place(letter.rect.midbottom)
        self.frame(3)
        self.assertEqual(adventure.progress.has("paper"), 1)
        self.step_to(adventure, "maron")
        adventure.talk()
        self.settle()
        self.assertIn("maron", adventure.progress.done)
        self.assertEqual(adventure.progress.has("paper"), 0)

    def test_flying(self):
        adventure = self.at(3, 0, "east_district_439")
        reasons = {region: reason for region, _, reason in adventure.destinations()}
        self.assertIsNone(reasons["capsule"])
        self.assertEqual(reasons["paozu"], "You are here")
        self.assertEqual(reasons.get("namek", "Too far to fly"), "Too far to fly")
        self.assertNotIn("buu", reasons)  # not known yet
        adventure.fly("capsule")
        self.frame(80)
        self.assertEqual(adventure.world.current_map, "capsule_corporation")
        adventure.world.arrive("cc_lab")
        self.assertTrue(all(reason for _, _, reason in adventure.destinations()))  # go outside first

    def test_wherever_a_quest_sends_to_can_be_reached(self):
        """From where the step before ends: walking, flying or taken there."""
        adventure = self.open()
        regions = story_world.world()["regions"]
        progress = adventure.progress
        for index, arc in enumerate(story.arcs()):
            here = arc["start"]
            progress.arc = index
            for number, step in enumerate(arc["steps"]):
                progress.step = number
                here = step.get("warp") or here
                goal = step.get("map")
                if not goal:
                    continue
                with self.subTest(arc=arc["id"], step=number):
                    if story_world.route(here, goal) is None:
                        self.assertEqual(regions[story_world.region_of(here)]["planet"],
                                         regions[story_world.region_of(goal)]["planet"])
                        adventure.world.current_map = here
                        self.assertIn(story_world.region_of(goal), [r for r, _, _ in adventure.destinations()])
                here = goal

    def test_resting_the_shop_and_the_bag(self):
        adventure = self.at(3, 0, "west_city")
        self.step_to(adventure, "woman_orange")
        progress = adventure.progress
        progress.zeni, progress.bag = 70, {}
        adventure.talk()
        for turn in range(200):
            if adventure.menu:
                break
            self.frame(1, [key(pygame.K_RETURN)] if turn % 3 == 0 and adventure.dialogs else [])
        self.assertTrue(adventure.menu.shop)
        adventure.menu.focus = 0
        self.frame(1, [key(pygame.K_RETURN)])
        self.assertEqual((progress.has("herb"), progress.zeni), (1, 10))
        self.frame(1, [key(pygame.K_RETURN)])  # not enough money
        self.assertEqual((progress.has("herb"), progress.zeni), (1, 10))
        self.frame(1, [key(pygame.K_ESCAPE)])
        self.assertIsNone(adventure.menu)
        adventure.hero.hp = 10
        adventure.quick_heal()
        self.assertGreater(adventure.hero.hp, adventure.hero.max_hp * 0.4)
        self.assertEqual(progress.has("herb"), 0)
        adventure.hero.hp = 5
        adventure.world.arrive("house")
        self.step_to(adventure, "chichi")
        with patch.object(adventure, "awaited", return_value=None):
            adventure.talk()
        self.settle()
        self.assertEqual(adventure.hero.hp, adventure.hero.max_hp)

    def test_the_attack_button_talks_next_to_someone(self):
        adventure = self.at(3, 0, "house")
        adventure.world._place(adventure.world.get_map().start)
        adventure.world.get_map().folk[0].position[0] += 500  # nobody near
        adventure.world.get_map().folk[0].update()
        self.frame(2)
        self.assertFalse(self.game.touch_controls.talking)
        self.frame(1, [key(pygame.K_a)])
        self.assertIsNone(adventure.hero.action)  # a town: no fighting
        self.frame(60)
        adventure.world.populate(adventure.world.get_map())
        self.step_to(adventure, "chichi")
        self.frame(2)
        self.assertTrue(self.game.touch_controls.talking)
        # The keyboard's, then the touch screen's
        self.frame(1, [key(pygame.K_a)])
        self.assertTrue(adventure.dialogs)
        self.assertIsNone(adventure.hero.action)
        adventure.dialogs.clear()
        spot = self.game.touch_controls.buttons["attack"]
        self.frame(1, [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=spot)])
        self.assertTrue(adventure.dialogs)
        adventure.dialogs.clear()
        self.game.release_input()
        # T still does too
        self.frame(1, [key(pygame.K_t)])
        self.assertTrue(adventure.dialogs)

    def test_a_map_is_a_town_or_the_wild(self):
        """People live in towns, enemies roam the wild: never both. Quests
        send the player to beat enemies in the wild, to talk in towns."""
        maps = story_world.world()["maps"]
        for name, info in maps.items():
            with self.subTest(map=name):
                self.assertFalse(info.get("wild") and info.get("folk"))
        for name, owner, step in every_step():
            with self.subTest(step=name):
                if step["do"] == "kill":
                    self.assertEqual(story_world.zone(step["map"]), story_world.HOSTILE)
                if step["do"] == "talk":
                    self.assertEqual(story_world.zone(step["map"]), story_world.PEACEFUL)
        for quest in story.side_quests():
            with self.subTest(quest=quest["id"]):
                self.assertEqual(story_world.zone(quest["map"]), story_world.PEACEFUL)

    def test_the_namekians_village_is_a_town_until_frieza_comes(self):
        adventure = self.at(0, 0, "new_namek")
        self.assertEqual(story_world.zone("new_namek", adventure.progress), story_world.PEACEFUL)
        self.assertTrue(adventure.world.get_map().folk)
        self.assertFalse(adventure.world.get_map().npcs)
        adventure.progress.step = 5  # Frieza transforms, before Piccolo's fight
        adventure.world.populate(adventure.world.get_map())
        self.assertEqual(story_world.zone("new_namek", adventure.progress), story_world.HOSTILE)
        self.assertEqual(adventure.world.get_map().folk, [])
        self.assertFalse(adventure.world.get_map().npcs)  # nobody attacks during a scene
        adventure.progress.arc = 1  # Namek is a town again, once the arc is over
        self.assertEqual(story_world.zone("new_namek", adventure.progress), story_world.PEACEFUL)

    def test_no_fighting_in_town(self):
        adventure = self.at(3, 0, "east_district_439")
        self.frame(2)
        self.assertTrue(self.game.peaceful)
        self.assertLessEqual({"attack", "special", "super", "block"}, self.game.touch_controls.disabled)
        adventure.hero.ki = adventure.hero.max_ki
        for code in (pygame.K_a, pygame.K_d, pygame.K_s):
            self.frame(1, [key(code)])
            self.assertIsNone(adventure.hero.action)
            self.assertIsNone(self.game.map_manager.combat.charge)
        self.assertEqual(adventure.hero.form, "base")
        self.assertTrue(any("No fighting" in message[0] for message in adventure.toasts.messages))
        # The grayed buttons are drawn (and the talk button is not grayed)
        self.game.touch_controls.draw(self.game.screen, "Kamehameha", "SSJ")
        # In the wild, everything works
        adventure.world.arrive("e439_forest")
        self.frame(2)
        self.assertFalse(self.game.peaceful)
        self.assertEqual(self.game.touch_controls.disabled, frozenset())
        self.frame(1, [key(pygame.K_a)])
        self.assertEqual(adventure.hero.action["name"], "attack")

    def test_a_quests_fight_in_a_town_sends_the_people_away(self):
        adventure = self.at(9, 0, "pepper_town")
        self.assertTrue(adventure.world.get_map().folk)
        # The old wrestler's student, in the middle of Pepper Town
        adventure.progress.quests["wrestler"] = {"step": 0, "count": 0}
        adventure.build("pepper_town")
        self.frame(2)
        self.settle()
        self.assertIsNotNone(adventure.fight)
        self.assertFalse(self.game.peaceful)
        self.assertEqual(adventure.world.get_map().folk, [])

    def test_the_attack_button_never_talks_in_the_other_modes(self):
        self.at(3, 0, "house")
        self.game.back_to_menu()
        self.game.start_story()
        self.frame(3)
        self.assertFalse(self.game.talks)
        self.assertFalse(self.game.touch_controls.talking)

    def test_what_is_picked_up_goes_in_the_pocket(self):
        adventure = self.at(3, 0, "e439_cave")
        self.frame(2)
        bean = next(p for p in adventure.world.get_map().pickups if p.item == "senzu")
        adventure.world._place(bean.rect.midbottom)
        self.frame(3)
        self.assertEqual(adventure.progress.has("senzu"), 1)
        self.assertEqual([flight[0] for flight in adventure.pocket.flying], ["senzu"])  # it flies in
        self.assertTrue(any("pocket" in message[0] for message in adventure.toasts.messages))
        self.frame(60)
        self.assertEqual(adventure.pocket.flying, [])
        # B opens it, and it is listed there
        self.frame(1, [key(pygame.K_b)])
        menu = adventure.menu
        self.assertEqual(menu.tabs[menu.tab], "Pocket")
        self.assertIn("Senzu Bean x1", [row[0] for row in menu.list_rows()])

    def test_the_pocket_is_used_with_keys_and_taps_even_in_a_fight(self):
        adventure = self.at(0, 5, "new_namek")
        self.frame(2)
        self.settle()
        self.assertIsNotNone(adventure.fight)
        hero, progress = adventure.hero, adventure.progress
        progress.bag = {"herb": 2, "energy": 1, "senzu": 1}
        hero.max_hp, hero.hp, hero.ki = 1000, 100, 0
        self.frame(1, [key(pygame.K_1)])
        self.assertGreater(hero.hp, 500)
        self.frame(1, [key(pygame.K_2)])
        self.assertGreater(hero.ki, 90)
        hero.hp = 100
        tap = lambda rect: pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)
        self.frame(1, [tap(adventure.pocket.slot_rects["senzu"])])
        self.assertGreater(hero.hp, 900)
        self.assertEqual(progress.bag, {"herb": 1})
        self.frame(1, [key(pygame.K_3)])  # none left: nothing happens
        self.assertEqual(progress.bag, {"herb": 1})
        self.frame(1, [tap(adventure.pocket.bag_rect)])
        self.assertEqual(adventure.menu.tabs[adventure.menu.tab], "Pocket")

    def test_the_pocket_covers_nothing_on_any_screen(self):
        adventure = self.at(0, 5, "new_namek")
        self.frame(2)
        self.settle()
        for size in ((800, 480), (1200, 540), (1920, 1080), (2400, 1080)):
            with self.subTest(size=size):
                self.game.set_screen(pygame.display.set_mode(size))
                self.frame(2)
                pocket, touch = adventure.pocket, self.game.touch_controls
                stick = pygame.Rect(0, 0, round(2 * touch.stick_radius), round(2 * touch.stick_radius))
                stick.center = touch.stick_center
                for rect in (pocket.bag_rect, *pocket.slot_rects.values()):
                    self.assertTrue(pygame.Rect(0, 0, *size).contains(rect))
                    self.assertFalse(rect.colliderect(stick))
                    self.assertFalse(rect.colliderect(adventure.tracker.rect))
                    for center in touch.buttons.values():
                        self.assertGreater(math.dist(rect.center, center), touch.radius("attack"))

    def test_levels_make_the_hero_stronger(self):
        progress = story.Progress()
        weak = StoryHero("goku_log2", progress, [])
        progress.gain_xp(5000)
        self.assertGreater(progress.level, 5)
        strong = StoryHero("goku_log2", progress, [])
        self.assertGreater(strong.max_hp, weak.max_hp)
        self.assertGreater(strong.power, weak.power)

    def test_the_hero_has_no_fusion_of_his_own(self):
        hero = StoryHero("goku", story.Progress(), ["ssj"])
        self.assertNotIn("evolve", [technique.kind for technique in hero.techniques])
        self.assertEqual(hero.super_levels, ["ssj"])

    def test_the_menu_shows_every_page_on_every_screen(self):
        adventure = self.at(3, 0, "east_district_439")
        for size in ((800, 480), (1200, 540), (2400, 1080)):
            screen = pygame.Surface(size)
            menu = StoryMenu(size, adventure)
            for tab in range(len(menu.tabs)):
                with self.subTest(size=size, tab=tab):
                    menu._show_tab(tab)
                    menu.draw(screen)
                    self.assertTrue(menu.rect.width <= size[0] and menu.rect.height <= size[1])
                    for _, rect in menu.row_rects:
                        self.assertTrue(menu.rect.contains(rect))

    def test_a_long_list_scrolls_with_a_finger_and_a_tap_chooses(self):
        """On a phone: the places to fly to are more than the screen shows."""
        adventure = self.at(3, 0, "east_district_439")
        size = (1200, 540)
        screen = pygame.Surface(size)
        menu = StoryMenu(size, adventure, tab="Map")
        chosen = []
        rows = [(f"Place {i}", "", None, (lambda i=i: chosen.append(i))) for i in range(20)]
        menu.list_rows = lambda: rows
        menu.draw(screen)
        shown = [index for index, _ in menu.row_rects]
        self.assertEqual(shown[0], 0)
        self.assertLess(max(shown), 19)  # (not all of them fit)

        def finger(kind, x, y):
            return pygame.event.Event(kind, x=x / size[0], y=y / size[1], finger_id=0, touch_id=0, dx=0, dy=0)

        x, y = menu.list_rect.centerx, menu.list_rect.bottom - 10
        # Dragged up: the list scrolls, and nothing is chosen
        menu.process([finger(pygame.FINGERDOWN, x, y)])
        for step in range(1, 11):
            menu.process([finger(pygame.FINGERMOTION, x, y - step * 30)])
        menu.process([finger(pygame.FINGERUP, x, y - 300)])
        self.assertEqual(chosen, [])
        self.assertGreater(menu.scroll, 2)
        menu.draw(screen)
        later = [index for index, _ in menu.row_rects]
        self.assertGreater(max(later), max(shown))
        for _, rect in menu.row_rects:
            self.assertTrue(menu.list_rect.contains(rect))
        # A tap (down and up without moving) chooses the row under it
        index, rect = menu.row_rects[1]
        menu.process([finger(pygame.FINGERDOWN, *rect.center), finger(pygame.FINGERUP, *rect.center)])
        self.assertEqual(chosen, [index])
        # The mouse wheel scrolls too; it stops at both ends
        menu.process([pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=50)])
        self.assertEqual(menu.scroll, 0)
        menu.process([pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-50)])
        self.assertEqual(menu.scroll, 20 - menu.fits)
        # The keyboard's row stays in view
        menu.focus = 0
        menu.process([key(pygame.K_DOWN)])
        self.assertLessEqual(menu.scroll, menu.focus)
        # The side bar: shown, wide enough for a finger; its arrows move a
        # row, its track a page, its handle follows the finger
        menu._scroll_to(0, 20)
        menu.draw(screen)
        self.assertGreaterEqual(menu.track_rect.width, 22)
        self.assertTrue(menu.list_rect.contains(menu.track_rect))
        for _, rect in menu.row_rects:
            self.assertFalse(rect.colliderect(menu.track_rect))
        menu.process([finger(pygame.FINGERDOWN, *menu.down_rect.center), finger(pygame.FINGERUP, *menu.down_rect.center)])
        self.assertEqual(menu.scroll, 1)
        menu.process([finger(pygame.FINGERDOWN, *menu.up_rect.center), finger(pygame.FINGERUP, *menu.up_rect.center)])
        self.assertEqual(menu.scroll, 0)
        menu.draw(screen)
        below = (menu.track_rect.centerx, menu.track_rect.bottom - 2)
        menu.process([finger(pygame.FINGERDOWN, *below), finger(pygame.FINGERUP, *below)])
        self.assertEqual(menu.scroll, menu.fits - 1)
        menu._scroll_to(0, 20)
        menu.draw(screen)
        handle = menu.thumb_rect.center
        menu.process([finger(pygame.FINGERDOWN, *handle),
                      finger(pygame.FINGERMOTION, handle[0], menu.track_rect.bottom + 50),
                      finger(pygame.FINGERUP, handle[0], menu.track_rect.bottom + 50)])
        self.assertEqual(menu.scroll, 20 - menu.fits)  # (dragged to the end)
        self.assertEqual(chosen, [index])  # (nothing chosen by the bar)
        # A swipe sideways turns the page
        tab = menu.tab
        menu.process([finger(pygame.FINGERDOWN, x, y), finger(pygame.FINGERMOTION, x - 200, y),
                      finger(pygame.FINGERUP, x - 200, y)])
        self.assertEqual(menu.tab, (tab + 1) % len(menu.tabs))

    def test_a_long_line_is_cut_in_pages_and_all_of_it_is_read(self):
        text = "word " * 160
        dialog = StoryDialog((800, 480), [["chichi", text], ["goku", "Yes."]])
        read = []
        for _ in range(200):
            if dialog.index:
                break
            _, pages, page = dialog._pages()
            if not read or read[-1] != (page, pages[page]):
                read.append((page, pages[page]))
            dialog.next()
        self.assertGreater(len(read), 1)
        self.assertEqual(" ".join(" ".join(rows) for _, rows in read).split(), text.split())

    def test_the_screen_can_change_size_at_any_time(self):
        adventure = self.at(3, 0, "house")
        self.step_to(adventure, "chichi")
        adventure.talk()
        for size in ((800, 480), (1600, 900)):
            self.game.set_screen(pygame.display.set_mode(size))
            self.frame(3)
            self.assertTrue(pygame.Rect(0, 0, *size).contains(adventure.dialogs[0].rect))

    def test_tapping_the_objective_and_the_talk_button(self):
        adventure = self.at(3, 0, "house")
        self.step_to(adventure, "chichi")
        self.frame(2)
        tap = lambda spot: pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=spot)
        self.frame(1, [tap(adventure.talk_rect.center)])
        self.assertTrue(adventure.dialogs)
        adventure.dialogs.clear()
        self.frame(1, [tap(adventure.tracker.rect.center)])
        self.assertIsNotNone(adventure.menu)


class SaveTests(StoryCase):
    def test_the_game_goes_on_where_it_was_left(self):
        adventure = self.at(4, 5, "amenbo_island")
        progress = adventure.progress
        progress.level, progress.zeni, progress.done = 9, 123, ["maron"]
        adventure.hero.hp = 77
        self.game.back_to_menu()
        self.game.menu.choose("story")
        self.frame()
        self.assertIsNotNone(self.play.choice)
        self.frame(1, [key(pygame.K_RETURN)])
        again = self.play.adventure
        self.assertEqual((again.progress.arc, again.progress.step, again.progress.level, again.progress.zeni,
                          again.progress.done), (4, 5, 9, 123, ["maron"]))
        self.assertEqual(again.world.current_map, "amenbo_island")
        self.assertAlmostEqual(again.hero.hp, 77, delta=1)

    def test_starting_over_is_asked_twice(self):
        self.at(4, 5, "amenbo_island")
        self.game.back_to_menu()
        self.game.menu.choose("story")
        self.frame()
        self.frame(1, [key(pygame.K_DOWN)])
        self.frame(1, [key(pygame.K_RETURN)])
        self.assertIsNone(self.play.adventure)  # "Erase the saved game?"
        self.frame(1, [key(pygame.K_RETURN)])  # no
        self.assertEqual(story.load().arc, 4)
        for code in (pygame.K_DOWN, pygame.K_RETURN, pygame.K_DOWN, pygame.K_RETURN):
            self.frame(1, [key(code)])
        self.assertEqual(self.play.adventure.progress.arc, 0)

    def test_every_step_of_the_story_can_be_saved_and_loaded(self):
        for index, arc in enumerate(story.arcs()):
            for number in range(len(arc["steps"])):
                progress = story.Progress()
                progress.arc, progress.step = index, number
                progress.map = arc["start"]
                progress.position = [10, 20]
                progress.save()
                self.assertEqual(story.load().to_json(), progress.to_json())

    def test_a_damaged_save_does_not_stop_the_game(self):
        for content in ("", "{", "[]", "null", '{"arc": 99, "step": "x", "bag": 3, "map": "nowhere", "quests": [1]}',
                        '{"arc": -4, "level": 1e9, "taken": {"a": 1}, "position": ["a"], "hp": "full"}'):
            with self.subTest(content=content):
                with open(story.save_path(), "w", encoding="utf-8") as file:
                    file.write(content)
                progress = story.load()
                if progress is not None:
                    self.assertIn(progress.arc, range(len(story.arcs())))
                    self.assertLessEqual(progress.level, story.MAX_LEVEL)
                    self.assertIsNone(progress.map)

    def test_what_was_picked_up_does_not_come_back(self):
        adventure = self.at(3, 0, "e439_cave")
        bean = adventure.world.get_map().pickups[0]
        adventure.picked_up(bean)
        adventure.world.arrive("e439_cave")
        self.assertNotIn(bean.key, [pickup.key for pickup in adventure.world.get_map().pickups])
        count = adventure.progress.has("senzu")
        adventure.picked_up(Pickup("senzu", (0, 0), bean.key))
        self.assertEqual(adventure.progress.has("senzu"), count)


class NobodyTalksInFightsTests(StoryCase):
    def test_the_talk_button_does_nothing_in_arcade(self):
        game = Game((1200, 540), "test", fullscreen=False)
        game.menu = Menu(game.resolution, game.controls)
        game.start_story()
        npc = game.map_manager.get_map().npcs[0]
        npc.combat_engaged = False
        game.character.position = list(npc.position)
        game.character.update()
        game.loop_once([key(pygame.K_t)])
        self.assertFalse(game.dialogBox.isBoxOpened)

    def test_epic_fights_have_nothing_to_say(self):
        with open(os.path.join(Config.ROOT_DIR, "Config", "epic_fights.json"), encoding="utf-8") as file:
            for fight in json.load(file)["fights"]:
                self.assertNotIn("intro", fight)


if __name__ == "__main__":
    unittest.main()
