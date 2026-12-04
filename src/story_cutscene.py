"""A story scene played on the map (a "scene" step's "acts"): actors appear
around the hero, speak, transform, rise, blow up... while the player only
watches. Config/story.json, an act:

    ["cast", who, [dx, dy], form]   who appears there (from the hero's feet),
                                    facing him; form: one of its sheets
    ["face", who, other]            who turns to other ("hero" is the hero)
    ["say", [[who, line], ...]]     lines said (the world waits)
    ["wait", seconds]
    ["pose", who, macro, seconds]   its frames "<macro> 0..n" (looped)
    ["transform", who, new, form]   its "Transform" frames, a flash, and it
                                    is new (in that form) from then on
    ["lift", who, pixels, seconds]  it rises, hurt, held by an unseen force
    ["blast", who, target]          who fires (its "Special" pose) at
                                    target, which is hit (hurt, a flash);
                                    either may be the hero
    ["fall", who]                   it is knocked out: falls, and lies there
                                    (the hero too, until the scene is over)
    ["explode", who]                it blows up, and is gone
    ["power_up", form]              the hero transforms (aura, shout)
    ["leave", who]

The actors are people (story_folk.Folk): never part of a fight, and gone
when the scene is over.
"""

import sfx
from effects import Explosion
from story_folk import Folk
from utils import timing
from utils.config import Config

TRANSFORM_TICKS = 9
POSE_TICKS = 8
# How tall an actor may be: no one appears that close under a person
TALL = 64
# The hero's own poses (Character clocks: a frame every CLOCK_LIMIT)
POSE_CLOCK_SPEED = 12
# A blast: the shooter's pose, then the hit
BLAST_SECONDS = 0.5
# A flash (Explosion: 7 frames of 4 ticks) is over before anyone speaks:
# while they do, the world is frozen, and it would hide who is there
FLASH_SECONDS = 0.5


class Cutscene:
    def __init__(self, adventure, acts, on_done):
        self.adventure = adventure
        self.acts = list(acts)
        self.on_done = on_done
        self.actors = {}
        self.current = None
        self.left = 0.0
        self.finished = False

    @property
    def world(self):
        return self.adventure.world

    # ---- The actors ------------------------------------------------------------------
    def _actor(self, who):
        return self.adventure.hero if who == "hero" else self.actors.get(who)

    def _cast(self, who, offset, form=None, near=None):
        game_map = self.world.get_map()
        feet = near or self.adventure.hero.feet.midbottom
        point = (feet[0] + offset[0], feet[1] + offset[1])
        # Nobody appears on the hero, another actor, or the people there:
        # nor just below them, where a tall actor (King Cold) would hide them
        taken = [self.adventure.hero.body, *(actor.body for actor in self.actors.values()),
                 *(person.rect.union(person.rect.move(0, TALL)).inflate(16, 0) for person in game_map.folk)]
        spot = game_map.spot(point, taken, 2) if near is None else point
        try:
            actor = Folk(who, spot, info={"form": form} if form else None)
        except (FileNotFoundError, OSError):
            return None  # its sheet is not installed: the scene goes on
        actor.face(self.adventure.hero.feet.center)
        self.actors[who] = actor
        game_map.folk.append(actor)
        game_map.group.add(actor)
        return actor

    def _remove(self, who):
        actor = self.actors.pop(who, None)
        if actor is None:
            return None
        game_map = self.world.get_map()
        if actor in game_map.folk:
            game_map.folk.remove(actor)
        game_map.group.remove(actor)
        return actor

    def _flash(self, actor, size=40):
        self.world.combat.add_effect(Explosion(actor.rect.center, size))

    # ---- Playing ---------------------------------------------------------------------
    def update(self):
        """One frame (while nobody speaks). Returns True once it is over."""
        if self.finished:
            return True
        hero = self.adventure.hero
        # The world does not read the player's buttons: the hero's own
        # animation (transforming) goes on here
        hero.update_action()
        while not self.finished:
            if self.current is not None and not self._step():
                return False
            if self.adventure.dialogs:
                return False
            if not self.acts:
                self.finish()
                return True
            self._start(self.acts.pop(0))
        return True

    def _start(self, act):
        kind, args = act[0], act[1:]
        self.current = None
        if kind == "cast":
            who, offset = args[0], args[1] if len(args) > 1 else (0, -60)
            self._cast(who, offset, args[2] if len(args) > 2 else None)
        elif kind == "face":
            actor, other = self._actor(args[0]), self._actor(args[1])
            if actor is not None and other is not None:
                if actor is self.adventure.hero:
                    from story_scene import story_world_direction
                    actor.facing = story_world_direction(actor, other)
                    actor.face_idle()
                else:
                    actor.face(other.feet.center)
        elif kind == "say":
            self.adventure.say(args[0])
        elif kind == "wait":
            self.current, self.left = ("wait", None), float(args[0])
        elif kind == "pose":
            actor = self._actor(args[0])
            if actor is not None and actor is not self.adventure.hero:
                actor.play(actor.pose_frames(args[1]), POSE_TICKS, loop=True)
                self.current, self.left = ("pose", actor), float(args[2]) if len(args) > 2 else 1.0
        elif kind == "transform":
            actor = self._actor(args[0])
            if actor is not None:
                sfx.play("powerup")
                actor.play(actor.pose_frames("Transform"), TRANSFORM_TICKS)
                self.current = ("transform", args)
        elif kind == "lift":
            actor = self._actor(args[0])
            if actor is not None:
                frames = actor.pose_frames(f"Hurt {actor.facing}") or actor.pose_frames("Hurt Down")
                actor.play(frames[:1], POSE_TICKS)
                seconds = float(args[2]) if len(args) > 2 else 1.0
                self.current = ("lift", (actor, float(args[1]) / max(0.01, seconds)))
                self.left = seconds
        elif kind == "blast":
            shooter, target = self._actor(args[0]), self._actor(args[1])
            if shooter is not None and target is not None:
                if shooter is self.adventure.hero:
                    from story_scene import story_world_direction
                    shooter.facing = story_world_direction(shooter, target)
                    if not shooter.start_action("blast", f"Special {shooter.facing}", POSE_CLOCK_SPEED,
                                                hold_ticks=POSE_TICKS * 2):
                        shooter.face_idle()
                else:
                    shooter.face(target.feet.center)
                    frames = shooter.pose_frames(f"Special {shooter.facing}") or \
                        shooter.pose_frames(f"Attack {shooter.facing}")[:3]
                    shooter.play(frames, POSE_TICKS)
                sfx.play("laser")
                self.current, self.left = ("blast", (shooter, args[1])), BLAST_SECONDS
        elif kind == "fall" and args[0] == "hero":
            self._knock_out_hero()
        elif kind == "fall":
            actor = self._actor(args[0])
            if actor is not None:
                frames = actor.pose_frames("Faint") or actor.pose_frames(f"Hurt {actor.facing}")
                actor.play(frames, POSE_TICKS * 2)
                self.current, self.left = ("wait", None), POSE_TICKS * 2 * len(frames) / timing.REFERENCE_FPS
        elif kind == "explode":
            actor = self._remove(args[0])
            if actor is not None:
                sfx.play("impact")
                self._flash(actor, 64)
            self.current, self.left = ("wait", None), 0.8
        elif kind == "power_up":
            self._power_up(args[0] if args else "ssj")
        elif kind == "leave":
            self._remove(args[0])

    def _step(self):
        """The act going on: True once it is over."""
        kind, data = self.current
        seconds = timing.ticks() / timing.REFERENCE_FPS
        if kind in ("wait", "pose"):
            self.left -= seconds
            if self.left > 0:
                return False
            if kind == "pose":
                data.play(None)
        elif kind == "blast":
            self.left -= seconds
            if self.left > 0:
                return False
            shooter, who = data
            target = self._actor(who)
            if shooter is not self.adventure.hero:
                shooter.play(None)
            if target is not None:
                sfx.play("impact")
                self._flash(target, 32)
                if target is not self.adventure.hero:
                    frames = target.pose_frames(f"Hurt {target.facing}") or target.pose_frames("Hurt Down")
                    target.play(frames[:1], POSE_TICKS)
                self.current, self.left = ("wait", None), FLASH_SECONDS
                return False
        elif kind == "lift":
            actor, speed = data
            self.left -= seconds
            actor.position[1] -= speed * seconds
            actor.update()
            if self.left > 0:
                return False
        elif kind == "transform":
            who, new = data[0], data[1]
            actor = self._actor(who)
            if actor is not None and not actor.done_playing:
                return False
            if actor is not None:
                self._remove(who)
                self._flash(actor)
                replaced = self._cast(new, (0, 0), data[2] if len(data) > 2 else None, near=actor.feet.midbottom)
                if replaced is not None:
                    replaced.face(self.adventure.hero.feet.center)
                self.current, self.left = ("wait", None), FLASH_SECONDS
                return False
        elif kind == "power_up":
            if self.adventure.hero.action is not None:
                return False
        self.current = None
        return True

    def _knock_out_hero(self):
        """The hero falls, and lies there until the scene is over (its
        knock-out frames, held: the world keeps showing them)."""
        hero = self.adventure.hero
        frames = hero._load_faint_frames()
        if not frames:
            return
        hero._play("knocked_out", frames, hero.FAINT_CLOCK_SPEED, hold_ticks=10 ** 9)
        self.current = ("wait", None)
        self.left = len(frames) * Config.CLOCK_LIMIT / hero.FAINT_CLOCK_SPEED / timing.REFERENCE_FPS

    def _power_up(self, form):
        hero = self.adventure.hero
        if not hero.has_form(form):
            return
        sfx.shout(hero.character_name)
        # Its transformation frames, else its powering-up pose (the aura
        # still bursts around it)
        macro = "Transform" if hero.frame_count("Transform") else f"Special {hero.facing}"
        started = hero.start_action("transform", macro, hero.TRANSFORM_CLOCK_SPEED,
                                    hold_ticks=hero.TRANSFORM_HOLD_TICKS * 3,
                                    on_done=lambda: hero._become_super(form))
        if not started:
            hero._become_super(form)
            hero.face_idle()
        self.current = ("power_up", None)

    def finish(self):
        """Over: the actors leave, and the story goes on."""
        if self.finished:
            return
        self.finished = True
        for who in list(self.actors):
            self._remove(who)
        hero = self.adventure.hero
        if hero.action is not None and hero.action["name"] == "knocked_out":
            hero.action = None  # (up again: the next step may need it)
            hero.face_idle()
        if self.on_done:
            self.on_done()
