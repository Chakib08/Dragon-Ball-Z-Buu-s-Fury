"""The people one talks to in the story mode: they stand or stroll, turn to
whoever talks to them, and are never part of a fight. Config/npcs.json cuts
them from their sheets; a fighter of the game can be one too (Krillin at
Kame House), drawn with his own sprites."""

import math
import random

import pygame

import story
from animation import Animator, load_sheet
from movement import resolve_movement_collisions
from npc_ai import direction_to
from utils import timing

ROWS = {"Down": 0, "Left": 1, "Right": 2, "Up": 3}
_frames = {}


def _cut(sheet_path, box):
    key = (sheet_path, box)
    if key not in _frames:
        sheet = load_sheet(sheet_path)
        x, y, width, height = box
        image = pygame.Surface((width, height))
        image.blit(sheet, (0, 0), box)
        # The colour of the sprite's own cell (the sheets alternate two)
        corners = [tuple(sheet.get_at(point))[:3] for point in
                   ((x, y), (x + width - 1, y), (x, y + height - 1), (x + width - 1, y + height - 1))]
        image.set_colorkey(max(set(corners), key=corners.count))
        _frames[key] = image
    return _frames[key]


class Folk(pygame.sprite.Sprite):
    BODY = (12, 8)
    SPEED = 0.35
    STROLL = 36
    hp = 1  # so that bodies stop at it (movement.solid_bodies)

    def __init__(self, who, feet, lines=(), strolls=False, info=None):
        """who: a person of Config/npcs.json, or a fighter. feet: where it
        stands. info: its entry on the map (shop, rest, quest...)."""
        super().__init__()
        self.who = who
        self.lines = list(lines)
        self.info = info or {}
        self.facing = "Down"
        entry = story.data()["people"]["folk"].get(who)
        self.entry = entry if entry and "sheet" in entry else None
        self.animator = None if self.entry else Animator(who)
        if self.animator is not None and self.info.get("form") in self.animator.forms:
            self.animator.set_form(self.info["form"])
        self.walking = 0.0
        self.image = self._image()
        self.rect = self.image.get_rect(midbottom=feet)
        self.position = [float(self.rect.x), float(self.rect.y)]
        self.old_position = list(self.position)
        self.feet = pygame.Rect(0, 0, 6, 4)
        self.feet.midbottom = self.rect.midbottom
        self.body_width, self.body_depth = self.BODY
        self.home = tuple(feet)
        self.strolls = strolls
        self.goal = None
        self.wait = random.uniform(40, 200)
        # A scene's actor: frames it plays instead of standing (see play)
        self.playing = None

    def play(self, frames, ticks_per_frame=8, loop=False, macro=None):
        """Show these frames (a scene's pose: hurt, transforming...), once
        then the last one stays, or over and over. None: stand again.
        macro: their name (pose_frames), told to the other player of the
        story mode for 2 players (see snapshot)."""
        self.playing = {"frames": list(frames), "ticks": ticks_per_frame, "loop": loop, "clock": 0.0,
                        "macro": macro} if frames else None
        self.image = self._image()

    def frame_index(self):
        playing = self.playing
        if not playing:
            return 0
        index = int(playing["clock"] // playing["ticks"])
        count = len(playing["frames"])
        return index % count if playing["loop"] else min(index, count - 1)

    def snapshot(self):
        """What the other player of the story mode for 2 players needs to
        draw this person (src/coop.py)."""
        state = {"who": self.who, "x": self.rect.midbottom[0], "y": self.rect.midbottom[1],
                 "facing": self.facing}
        if self.info.get("form"):
            state["form"] = self.info["form"]
        if self.playing and self.playing.get("macro"):
            state["macro"], state["i"] = self.playing["macro"], self.frame_index()
        return state

    def pose_frames(self, macro):
        """A fighter's frames "<macro> 0..n"; a person of npcs.json only has
        "Fly <direction>" ones, if its sheet draws it flying ("fly": its
        columns)."""
        if self.animator is not None:
            return self.animator.frames(macro)
        words = macro.split()
        if words[0] != "Fly" or not self.entry.get("fly"):
            return []
        row = ROWS.get(words[1] if len(words) > 1 else "Down", 0)
        cell = self.entry["cell"]
        return [_cut(self.entry["sheet"], (self.entry["x"] + column * cell, self.entry["y"] + row * 32, cell, 32))
                for column in self.entry["fly"]]

    @property
    def done_playing(self):
        playing = self.playing
        return playing is None or playing["loop"] or \
            playing["clock"] >= playing["ticks"] * len(playing["frames"])

    @property
    def name(self):
        return self.info.get("name") or story.person_name(self.who)

    @property
    def body(self):
        body = pygame.Rect(0, 0, self.body_width, self.body_depth)
        body.midbottom = self.rect.midbottom
        return body

    def _image(self):
        playing = getattr(self, "playing", None)
        if playing:
            index = int(playing["clock"] // playing["ticks"])
            count = len(playing["frames"])
            return playing["frames"][index % count if playing["loop"] else min(index, count - 1)]
        if self.animator is not None:
            return self.animator.image_by_name(f"IDLE {self.facing}", self.facing == "Left")
        column = 0
        if self.walking and self.entry["columns"] >= 6:
            column = 2 + int(self.walking // 8) % 4
        row = ROWS[self.facing]
        if self.entry["columns"] == 2 and row == 3:
            column = 0
        cell = self.entry["cell"]
        return _cut(self.entry["sheet"], (self.entry["x"] + column * cell, self.entry["y"] + row * 32, cell, 32))

    def update(self):
        if self.playing:
            self.playing["clock"] += timing.ticks()
        self.rect.topleft = self.position
        self.feet.midbottom = self.rect.midbottom
        self.image = self._image()

    def save_location(self):
        self.old_position = list(self.position)

    def image_offset(self):
        return (self.rect.width - self.image.get_width()) // 2, self.rect.height - self.image.get_height()

    def face(self, point):
        self.facing = direction_to(self.feet.center, point)
        self.walking = 0.0
        self.goal = None
        self.wait = 240
        self.image = self._image()

    def stroll(self, walls, bodies):
        """A few steps now and then, never far from its place."""
        if not self.strolls:
            return
        if self.goal is None:
            self.walking = 0.0
            self.wait -= timing.ticks()
            if self.wait <= 0:
                angle = random.uniform(0, 2 * math.pi)
                self.goal = (self.home[0] + math.cos(angle) * self.STROLL * random.random(),
                             self.home[1] + math.sin(angle) * self.STROLL * random.random())
            return
        dx, dy = self.goal[0] - self.feet.centerx, self.goal[1] - self.feet.bottom
        length = math.hypot(dx, dy)
        before = tuple(self.position)
        self.save_location()
        if length > 2:
            step = self.SPEED * timing.ticks()
            self.position[0] += dx / length * step
            self.position[1] += dy / length * step
            self.facing = direction_to((0, 0), (dx, dy))
            self.walking += timing.ticks()
            resolve_movement_collisions(self, walls, bodies)
        if length <= 2 or math.dist(before, self.position) < 0.05:
            self.goal = None
            self.wait = random.uniform(80, 320)


class Pickup(pygame.sprite.Sprite):
    """Something lying on the ground: walked over, it is picked up."""

    SIZE = 14
    _icons = {}

    def __init__(self, item, feet, key=None, count=1):
        super().__init__()
        self.item = item
        self.key = key
        self.count = count
        self.image = icon(item, self.SIZE)
        self.rect = self.image.get_rect(midbottom=feet)
        self.home = self.rect.y
        self.age = 0.0
        # What is dropped for a while only (None: it stays)
        self.life = None

    def update(self):
        self.age += timing.ticks()
        self.rect.y = self.home - round(2 + 2 * math.sin(self.age / 14))


ITEM_SHEET = "Graphics/assets/npc/items.png"
_item_icons = {}


def icon(item, size):
    """An item's picture fitted in a square of that size (shared)."""
    key = (item, size)
    if key in _item_icons:
        return _item_icons[key]
    image = pygame.Surface((size, size), pygame.SRCALPHA)
    try:
        if item == "zeni":
            pygame.draw.circle(image, (250, 210, 60), (size // 2, size // 2), size // 2 - 1)
            pygame.draw.circle(image, (150, 110, 20), (size // 2, size // 2), size // 2 - 1, 1)
        else:
            box = (story.ITEMS[item][3] if item in story.ITEMS else story.QUEST_ITEMS[item][1])
            cut = load_sheet(ITEM_SHEET).subsurface(box).convert_alpha()
            background = load_sheet(ITEM_SHEET).get_at((0, 0))
            for x in range(cut.get_width()):
                for y in range(cut.get_height()):
                    if cut.get_at((x, y))[:3] == background[:3]:
                        cut.set_at((x, y), (0, 0, 0, 0))
            ratio = min(size / cut.get_width(), size / cut.get_height())
            small = pygame.transform.smoothscale(cut, (max(1, round(cut.get_width() * ratio)),
                                                       max(1, round(cut.get_height() * ratio))))
            image.blit(small, small.get_rect(center=(size // 2, size // 2)))
    except (pygame.error, OSError, KeyError, ValueError):
        pygame.draw.rect(image, (230, 200, 90), image.get_rect().inflate(-4, -4))
    _item_icons[key] = image
    return image
