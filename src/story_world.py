"""The story mode's world (Config/story_world.json): its maps, the ways
between them, who lives there and what roams there.

Every map is a portion of a place: an arena, one of Config/story_maps.json,
or Goku's house. A link joins two of them: walking into its rectangle on one
map leads to its rectangle on the other (a door, a path running off the
edge). Rectangles and places are given in the pixels of the map's picture;
an object's name for Goku's house (drawn in Tiled).
"""

import json
import math
import os
import random
from collections import deque

import pygame
import pyscroll
import pytmx

import arenas
import pathfinding
import story
from combat import CombatSystem
import overhead
from map import CharacterGroup, Map, MapManager, WORLD_MUSIC
from movement import resolve_movement_collisions, solid_bodies
from npc import HEROES, SaiyanNPC
from pathmanager import PathManager
from story_folk import Folk, Pickup
from utils import timing
from utils.config import Config

CELL = 8
# The two kinds of places: towns, where people live and nobody fights, and
# the wild, where enemies roam and nobody lives (a map is never both)
PEACEFUL, HOSTILE = "peaceful", "hostile"
# Feet of this size must fit everywhere people and things are put
FEET = (12, 6)
_sources = None


def sources():
    """{map id: its entry in arenas.json or story_maps.json}"""
    global _sources
    if _sources is None:
        _sources = {}
        for name, key in (("arenas.json", "arenas"), ("story_maps.json", "maps")):
            with open(os.path.join(Config.ROOT_DIR, "Config", name), encoding="utf-8") as file:
                _sources.update({entry["id"]: entry for entry in json.load(file)[key]})
    return _sources


def map_built(name):
    try:
        return os.path.exists(PathManager.map_path(name))
    except ValueError:
        return False


def world():
    return story.data()["world"]


def map_info(name):
    return world()["maps"][name]


def map_name(name):
    info = map_info(name)
    return info.get("name") or sources().get(name, {}).get("name") or name


def overrun(name, progress):
    """The map's "overrun" entry when the story has made it an enemy zone
    now (Frieza at the Namekians' village: its people gone, his soldiers
    there), else None. {"arc", "from": the step it starts at, "wild"}"""
    entry = map_info(name).get("overrun")
    if not entry or progress is None or progress.finished:
        return None
    return entry if progress.arc == entry["arc"] and progress.step >= entry["from"] else None


def zone(name, progress=None):
    """PEACEFUL or HOSTILE: a map with enemies roaming it is hostile (when
    the story is at progress)."""
    return HOSTILE if map_info(name).get("wild") or overrun(name, progress) else PEACEFUL


def region_of(name):
    return map_info(name)["region"]


def links(name):
    """[(this side's rectangle or object, the other map, its rectangle)]"""
    found = []
    for a, rect_a, b, rect_b in world()["links"]:
        if a == name:
            found.append((rect_a, b, rect_b))
        if b == name:
            found.append((rect_b, a, rect_a))
    return found


_routes = {}


def route(start, goal):
    """The maps to walk through from start to goal (goal last), or None when
    one has to fly."""
    key = (start, goal)
    if key not in _routes:
        came = {start: None}
        todo = deque([start])
        while todo and goal not in came:
            current = todo.popleft()
            for _, other, _ in links(current):
                if other not in came and map_built(other):
                    came[other] = current
                    todo.append(other)
        if goal not in came:
            _routes[key] = None
        else:
            path = [goal]
            while path[-1] != start:
                path.append(came[path[-1]])
            _routes[key] = path[-2::-1] if len(path) > 1 else []
    return _routes[key]


def ground(tmx_data, collisions, start):
    """The cells (CELL px) where feet fit that can be walked to from start."""
    width = tmx_data.width * tmx_data.tilewidth // CELL
    height = tmx_data.height * tmx_data.tileheight // CELL

    def free(cell):
        feet = pygame.Rect(cell[0] * CELL - FEET[0] // 2, cell[1] * CELL - FEET[1] // 2, *FEET)
        return feet.collidelist(collisions) == -1

    origin = None
    sx, sy = round(start[0] / CELL), round(start[1] / CELL)
    for radius in range(12):
        ring = [(sx + dx, sy + dy) for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1)
                if max(abs(dx), abs(dy)) == radius]
        origin = next((cell for cell in ring if free(cell)), None)
        if origin is not None:
            break
    if origin is None:
        return []
    seen = {origin}
    todo = deque([origin])
    while todo:
        x, y = todo.popleft()
        for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if cell not in seen and 0 < cell[0] < width and 0 < cell[1] < height and free(cell):
                seen.add(cell)
                todo.append(cell)
    return sorted(seen)


class StoryMap(Map):
    """A map, with the people, things and exits of the story."""

    def setup(self, name):
        self.id = name
        self.crop = sources().get(name, {}).get("crop") or (0, 0)
        self.folk = []
        self.pickups = []
        points = {obj.name: obj for obj in self.tmx_data.objects if obj.name and obj.type != "collision"}
        spawn = points.get("spawn_world") or next((obj for key, obj in points.items() if key.startswith("spawn_")),
                                                  None)
        start = (spawn.x, spawn.y) if spawn else (self.width / 2, self.height / 2)
        self.cells = ground(self.tmx_data, self.collisions, start)
        self.start = self.spot(start)
        # [(rectangle, map it leads to, that map's rectangle)]
        self.exits = [(self.local(rect), target, other) for rect, target, other in links(name)
                      if map_built(target)]

    @property
    def width(self):
        return self.tmx_data.width * self.tmx_data.tilewidth

    @property
    def height(self):
        return self.tmx_data.height * self.tmx_data.tileheight

    def local(self, place):
        """A rectangle of the picture (or an object's name) on this map."""
        if isinstance(place, str):
            for obj in self.tmx_data.objects:
                if obj.name == place:
                    return pygame.Rect(obj.x, obj.y, max(4, obj.width), max(4, obj.height))
            raise KeyError(place)
        x0, y0, x1, y1 = place
        return pygame.Rect(x0 - self.crop[0], y0 - self.crop[1], x1 - x0, y1 - y0)

    def local_point(self, point):
        return point[0] - self.crop[0], point[1] - self.crop[1]

    def spot(self, point, taken=(), away=0):
        """The ground closest to point where feet fit, off the exits, at
        least `away` px from everyone in taken (rectangles)."""
        best, score = None, None
        for x, y in self.cells:
            px, py = x * CELL, y * CELL
            distance = (px - point[0]) ** 2 + (py - point[1]) ** 2
            if score is not None and distance >= score:
                continue
            feet = pygame.Rect(px - 8, py - 6, 16, 12)
            if any(feet.colliderect(other.inflate(away, away)) for other in taken):
                continue
            if any(feet.inflate(6, 6).colliderect(rect) for rect, _, _ in getattr(self, "exits", ())):
                continue
            best, score = (px, py + FEET[1] // 2), distance
        return best or (point[0], point[1])

    def around(self, center, distance, count, taken=()):
        """count spots about that far from center, on ground one can reach."""
        taken = list(taken)
        spots = []
        for index in range(count):
            angle = 2 * math.pi * (index + 0.5) / max(1, count) - math.pi / 2
            wanted = (center[0] + math.cos(angle) * distance, center[1] + math.sin(angle) * distance)
            point = self.spot(wanted, taken, 10)
            spots.append(point)
            taken.append(pygame.Rect(point[0] - 10, point[1] - 10, 20, 14))
        return spots

    def spread(self, count, seed):
        """count spots all over the map (always the same for a seed)."""
        rng = random.Random(seed)
        cells = [cell for cell in self.cells
                 if math.dist((cell[0] * CELL, cell[1] * CELL), self.start) > 70] or self.cells
        spots = []
        for _ in range(count):
            choices = [cells[rng.randrange(len(cells))] for _ in range(12)] if cells else []
            if not choices:
                break
            # Far from the others already placed
            best = max(choices, key=lambda cell: min([math.dist((cell[0] * CELL, cell[1] * CELL), spot)
                                                      for spot in spots] or [0]))
            spots.append(self.spot((best[0] * CELL, best[1] * CELL)))
        return spots

    @property
    def bodies(self):
        return [person.body for person in self.folk]


class StoryWorld(MapManager):
    """The story's maps: like the arcade's map manager, with exits leading
    from a portion to the next, people to talk to and enemies that roam."""

    KEPT_MAPS = 3
    AGGRO = 90

    def __init__(self, screen, character, adventure, start, position=None):
        self.epic = False
        self.screen = screen
        self.character = character
        self.versus = False
        self.opponents = []
        self.enemies = self.allies = ()
        self.world_file = start
        self.combat = CombatSystem(character, screen.get_size())
        # Who is told about what happens (story_scene.Adventure)
        self.adventure = adventure
        self.definitions = {}
        self.maps = {}
        self.input_enabled = True
        self.transitioning = False
        self.transitioning_in = True
        self.transition_alpha = 0
        self.new_map = None
        self.new_position = None
        self.black_screen = pygame.Surface(screen.get_size())
        self.black_screen.fill((0, 0, 0))
        self.current_map = start
        game_map = self.load_map(start)
        self._place(position or game_map.start)
        self.current_music = game_map.music
        self.isMusicChanged = False

    # ---- Loading --------------------------------------------------------------------
    def load_map(self, name):
        if name in self.maps:
            game_map = self.maps.pop(name)
            self.maps[name] = game_map  # the last one used
            return game_map
        while len(self.maps) >= self.KEPT_MAPS:  # each holds a screen-sized buffer
            oldest = next(key for key in self.maps if key != self.current_map or len(self.maps) == 1)
            del self.maps[oldest]
        tmx_data = pytmx.load_pygame(PathManager.map_path(name))
        layer = pyscroll.orthographic.BufferedRenderer(pyscroll.data.TiledMapData(tmx_data), self.screen.get_size())
        layer.zoom = self.zoom_for(self.screen.get_size())
        collisions = [pygame.Rect(obj.x, obj.y, obj.width, obj.height)
                      for obj in tmx_data.objects if obj.type == "collision"
                      and not (obj.name or "").startswith(("exit_", "enter_", "spawn_"))]
        group = CharacterGroup(map_layer=layer, default_layer=1)
        group.add(*overhead.pieces(tmx_data))  # trees and houses over who is behind
        group.add(self.character)
        game_map = StoryMap(name, collisions, group, tmx_data, [], [], self._music(name))
        game_map.setup(name)
        self.maps[name] = game_map
        self.populate(game_map)
        return game_map

    @staticmethod
    def _music(name):
        track = map_info(name).get("music") or sources().get(name, {}).get("music")
        path = PathManager.soundtrack(track) if track else None
        return path if path and os.path.exists(path) else PathManager.soundtrack(WORLD_MUSIC)

    def set_screen(self, screen):
        super().set_screen(screen)

    # ---- Who is there ------------------------------------------------------------------
    def populate(self, game_map):
        """Put everyone and everything where the story says, now."""
        for sprite in (*game_map.folk, *game_map.pickups, *game_map.npcs):
            game_map.group.remove(sprite)
        game_map.folk.clear()
        game_map.pickups.clear()
        game_map.npcs.clear()
        progress = self.adventure.progress
        info = map_info(game_map.id)
        taken = []
        hero = progress.hero_now()[0]
        # A quest's fight here, or an enemy zone now: the people keep away
        fight = self.adventure.fight_here(game_map.id) or overrun(game_map.id, progress)
        for entry in info.get("folk", ()):
            # ...but those who "watch" (the Z Fighters, when Trunks fights)
            if fight and not (entry.get("watches") and not overrun(game_map.id, progress)):
                continue
            if not entry.get("from", 0) <= progress.arc <= entry.get("to", 999) or entry["who"] == hero:
                continue
            self._add_folk(game_map, entry["who"], game_map.local_point(entry["at"]), entry, taken)
        # Whoever the quests send the player to is always there
        for quest, step, _ in progress.steps():
            if step["do"] == "talk" and step["map"] == game_map.id and not fight and \
                    not any(person.who == step["who"] for person in game_map.folk):
                point = game_map.local_point(step["at"]) if step.get("at") else game_map.start
                self._add_folk(game_map, step["who"], point, {"who": step["who"], "lines": step.get("lines", [])},
                               taken)
            if step["do"] == "collect" and step["map"] == game_map.id:
                seed = f"{game_map.id}:{step['item']}"
                for index, spot in enumerate(game_map.spread(step["n"], seed)):
                    key = f"{quest['id'] if quest else progress.arc_data['id']}:{seed}:{index}"
                    if key not in progress.taken:
                        self.add_pickup(game_map, Pickup(step["item"], spot, key))
        for index, (item, point) in enumerate(info.get("items", ())):
            key = f"{game_map.id}:{item}:{index}"
            if key not in progress.taken:
                self.add_pickup(game_map, Pickup(item, game_map.spot(game_map.local_point(point)), key))
        step = progress.step_data
        if not self.adventure.fight_here(game_map.id) and not (step and step["do"] == "scene"):
            self.add_wild(game_map)  # (nobody attacks during a quest's fight, or a scene)

    def _add_folk(self, game_map, who, point, entry, taken):
        # Never on the hero, nor on each other
        spot = game_map.spot(point, taken, 4)
        try:
            person = Folk(who, spot, entry.get("lines", ()), entry.get("strolls", False), entry)
        except (FileNotFoundError, OSError):
            return None  # its sheet is not installed
        game_map.folk.append(person)
        game_map.group.add(person)
        taken.append(person.body)
        return person

    def add_pickup(self, game_map, pickup):
        game_map.pickups.append(pickup)
        game_map.group.add(pickup)

    def wild_wanted(self, game_map):
        """[(kind, how many)] roaming a map: its own, and those a quest
        sends the player after (there must be some to beat)."""
        taken = overrun(game_map.id, self.adventure.progress)
        wanted = dict(map(tuple, (taken or map_info(game_map.id)).get("wild", ())))
        for _, step, count in self.adventure.progress.steps():
            if step["do"] == "kill" and step.get("map") == game_map.id:
                left = max(0, step["n"] - count)
                wanted[step["kind"]] = max(wanted.get(step["kind"], 0), min(left, 6))
        return list(wanted.items())

    def add_wild(self, game_map):
        wild = self.wild_wanted(game_map)
        total = sum(count for _, count in wild)
        spots = game_map.spread(total, f"{game_map.id}:{random.random()}")
        for kind, count in wild:
            for _ in range(count):
                if not spots:
                    return
                self.add_enemy(game_map, kind, spots.pop(), wild=True)

    def add_enemy(self, game_map, name, spot, wild=False, options=None):
        """Someone to fight: a wild enemy (it stays near its place until the
        hero comes close), or a quest's foe."""
        options = options or {}
        enemy = SaiyanNPC(0, 0, False, name, 0, [])
        arc = self.adventure.progress.arc
        enemy.max_hp = max(1, round(enemy.max_hp * (1 + story.FOE_HP_PER_ARC * arc) * options.get("hp", 1.0)))
        enemy.hp = enemy.max_hp
        damage = (1 + story.FOE_DAMAGE_PER_ARC * arc) * options.get("dmg", 1.0)
        enemy.attack_damage *= damage
        enemy.technique_damage *= damage
        enemy.position = [spot[0] - enemy.rect.width / 2, spot[1] - enemy.rect.height]
        enemy.update()
        enemy.save_location()
        enemy.wild = wild
        enemy.form_locked = not options.get("power_up", False)
        if wild:
            enemy.aggro_range = self.AGGRO
            enemy.bar_label = story.wild_name(name)
            enemy.no_panel = True
            # A little round, near its place
            rects = [pygame.Rect(x - 16, y - 32, 16, 16) for x, y in game_map.around(spot, 28, 3)]
            enemy.points = rects
        game_map.npcs.append(enemy)
        game_map.group.add(enemy)
        return enemy

    def add_ally(self, game_map, name, form=None):
        import epic
        ally = SaiyanNPC(0, 0, False, name, 0, [], team=HEROES)
        taken = [self.character.body, *(npc.body for npc in game_map.npcs)]
        spot = game_map.spot(self.character.feet.midbottom, taken, 6)
        ally.position = [spot[0] - ally.rect.width / 2, spot[1] - ally.rect.height]
        ally.update()
        ally.save_location()
        ally.form_locked = True
        epic.start_in_form(ally, form)
        game_map.npcs.append(ally)
        game_map.group.add(ally)
        return ally

    def remove(self, game_map, fighter):
        if fighter in game_map.npcs:
            game_map.npcs.remove(fighter)
        game_map.group.remove(fighter)

    # ---- Moving between maps ---------------------------------------------------------
    def _place(self, spot):
        character = self.character
        character.position = [spot[0] - character.rect.width / 2, spot[1] - character.rect.height]
        character.update()
        character.save_location()

    def go(self, name, spot=None):
        """Fade to another map (or the same one, at spot)."""
        if self.transitioning:
            return
        self.transitioning = True
        self.transitioning_in = True
        self.transition_alpha = 0
        self.new_map, self.new_position = name, spot
        self.input_enabled = False

    def arrive(self, name, spot=None):
        """Be on a map at once. spot: a point, or the rectangle of the link
        taken."""
        self.combat.clear_effects()
        self.current_map = name
        game_map = self.load_map(name)
        self.character.knockback = None
        if isinstance(spot, (list, str)):
            rect = game_map.local(spot)
            spot = game_map.spot(rect.center)
        self._place(spot or game_map.start)
        # Whoever stands there steps aside, and the map is as it is now
        self.populate(game_map)
        game_map.group.center(self.character.rect.center)
        self.adventure.entered(game_map)
        return game_map

    def black_transition(self):
        if self.transitioning_in:
            self.transition_alpha += self.FADE_SPEED * timing.ticks()
            if self.transition_alpha >= 255:
                self.transition_alpha = 255
                self.transitioning_in = False
                self.arrive(self.new_map, self.new_position)
        else:
            self.transition_alpha -= self.FADE_SPEED * timing.ticks()
            if self.transition_alpha <= 0:
                self.transition_alpha = 0
                self.transitioning = False
                self.input_enabled = True

    def check_collisions(self):
        if self.transitioning:
            return
        game_map = self.get_map()
        if not self.adventure.locked_in:
            feet = self.character.feet
            for rect, target, other in game_map.exits:
                if feet.colliderect(rect):
                    self.go(target, other)
                    break
        bodies = [*solid_bodies(game_map.npcs, self.character), *game_map.bodies]
        if not self.character.scripted:
            resolve_movement_collisions(self.character, game_map.collisions, bodies)
        for npc in game_map.npcs:
            npc.speed = 1

    # ---- Talking -----------------------------------------------------------------------
    TALK_DISTANCE = 30

    def person_near(self):
        """Who the hero can talk to: the closest, rather in front of him."""
        game_map = self.get_map()
        feet = self.character.feet.center
        near = [person for person in game_map.folk
                if math.dist(person.feet.center, feet) <= self.TALK_DISTANCE]
        return min(near, key=lambda person: math.dist(person.feet.center, feet), default=None)

    def check_npc_collisions(self, dialogBox):
        """(The talk button, see Game.handle_input.)"""
        self.adventure.talk()

    # ---- Frame ----------------------------------------------------------------------------
    def update(self, player_attacking=False):
        super().update(player_attacking)
        game_map = self.get_map()
        for person in game_map.folk:
            others = [other.body for other in game_map.folk if other is not person]
            person.stroll(game_map.collisions, [self.character.body, *others])
        for pickup in list(game_map.pickups):
            if pickup not in game_map.pickups:
                continue  # (picking one up can change what lies there)
            if pickup.life is not None:
                pickup.life -= timing.ticks()
                if pickup.life <= 0:
                    game_map.pickups.remove(pickup)
                    game_map.group.remove(pickup)
                    continue
            if pickup.rect.inflate(6, 6).colliderect(self.character.feet.inflate(6, 10)):
                game_map.pickups.remove(pickup)
                game_map.group.remove(pickup)
                self.adventure.picked_up(pickup)

    def draw(self):
        group = self.get_group()
        group.draw(self.screen)
        to_screen = group._map_layer.translate_rect
        self.combat.draw_npc_bars(self.screen, self.get_map().npcs, to_screen)
        self.combat.draw_charge(self.screen, to_screen)
        self.combat.draw_damage_numbers(self.screen, to_screen)
        self.adventure.draw_markers(self.screen, to_screen)
        self.adventure.draw_fade(self.screen)
        group.center(self.character.rect.center)
        if self.transitioning:
            self.black_screen.set_alpha(int(self.transition_alpha))
            self.screen.blit(self.black_screen, (0, 0))

    # ---- The way to go ---------------------------------------------------------------------
    def way_to(self, goal_map):
        """Where to walk on this map to get to goal_map: the center of the
        exit to take; None when already there or when one must fly."""
        if goal_map is None or goal_map == self.current_map:
            return None
        path = route(self.current_map, goal_map)
        if not path:
            return None
        for rect, target, _ in self.get_map().exits:
            if target == path[0]:
                return rect.center
        return None
