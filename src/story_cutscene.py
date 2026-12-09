"""A story scene played on the map (a "scene" step's "acts"): actors fly in
around the hero, speak, transform, rise, blow up... while the player only
watches. Config/story.json, an act:

    ["cast", who, [dx, dy], form, how] who comes there (from the hero's
                                    feet), facing him; form: one of its
                                    sheets; how: "fly" (the default: it
                                    flies down and lands) or "here" (it is
                                    there: someone lying on the ground)
    ["face", who, other]            who turns to other ("hero" is the hero)
    ["turn", who, direction]        who turns that way ("Left"...): its back
                                    to someone (Goku, before Majin Vegeta
                                    knocks him out)
    ["say", [[who, line], ...]]     lines said (the world waits)
    ["wait", seconds]
    ["pose", who, macro, seconds]   its frames "<macro> 0..n" (looped; the
                                    hero too: Trunks hitting the ground)
    ["transform", who, new, form]   its "Transform" frames, a flash, and it
                                    is new (in that form) from then on
    ["lift", who, pixels, seconds]  it rises, hurt, held by an unseen force
    ["blast", who, target]          who fires (its "Special" pose) at
                                    target, which is hit (hurt, a flash);
                                    either may be the hero
    ["strike", who, target]         who punches target (either may be the
                                    hero), who is hurt
    ["parry", who, target, technique]
                                    who attacks with that technique's pose
                                    (Trunks' Sword Slash) and target blocks
                                    it: nobody is hurt
    ["fall", who]                   it is knocked out: falls, and lies there
                                    (the hero too, until it rises or the
                                    scene is over); a Super Saiyan back to
                                    normal, if only then it has those frames
    ["rise", "hero"]                the hero gets up
    ["explode", who]                it blows up, and is gone
    ["power_up", form]              the hero transforms (aura, shout)
    ["leave", who]                  it flies away (the hero too: hidden
                                    until the scene is over)
    ["land", "hero", who, [dx, dy]] the hero flies down next to who (or
                                    where it stands, without who)
    ["place", "hero", who, [dx, dy]] the hero is there at once, next to who
                                    (no flying: behind a black screen)
    ["fly", "hero", [x, y]]         the hero flies to that point of the map
    ["run", "hero", [x, y]]         ...runs there
    ["run", "hero", who, [dx, dy]]  ...runs up to who (Trunks rushing Goku)
    ["hide", "hero"]                the hero is gone (into a ship)
    ["fade", colour, seconds]       the screen turns black or white, and
                                    stays so (across steps) until:
    ["unfade", seconds]

The actors are people (story_folk.Folk): never part of a fight, and gone
when the scene is over. Who flies uses its "Fly <direction>" frames when
its sheet has them; the others float, standing.
"""

import math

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
# A punch: the striker's pose, then the hit
STRIKE_SECONDS = 0.4
# A blocked attack: the attacker's pose, then the clash
PARRY_SECONDS = 0.6
# A flash (Explosion: 7 frames of 4 ticks) is over before anyone speaks:
# while they do, the world is frozen, and it would hide who is there
FLASH_SECONDS = 0.5
# Flying in or away: from (or to) this high above, at this speed (px/s)
FLY_HEIGHT = 220
FLY_SPEED = 320
RUN_SPEED = 150
COLOURS = {"black": (0, 0, 0), "white": (255, 255, 255)}


def fly_frames(actor, direction):
    """(Its flying frames that way, else (it floats) standing; their name.)"""
    frames = actor.pose_frames(f"Fly {direction}")
    return (frames, f"Fly {direction}") if frames else ([actor.image], None)


class Cutscene:
    def __init__(self, adventure, acts, on_done):
        self.adventure = adventure
        self.acts = list(acts)
        self.on_done = on_done
        self.actors = {}
        self.current = None
        self.left = 0.0
        self.finished = False
        self.hero_hidden = False
        # Scenes move the hero over walls (flying, into a ship)
        adventure.hero.scripted = True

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

    def _hero_direction(self, target):
        from story_scene import story_world_direction
        return story_world_direction(self.adventure.hero, target)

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
        hero = self.adventure.hero
        if kind == "cast":
            who, offset = args[0], args[1] if len(args) > 1 else (0, -60)
            actor = self._cast(who, offset, args[2] if len(args) > 2 else None)
            if actor is not None and (args[3] if len(args) > 3 else "fly") == "fly":
                self._fly_in(actor)
        elif kind == "face":
            actor, other = self._actor(args[0]), self._actor(args[1])
            if actor is not None and other is not None:
                if actor is hero:
                    actor.facing = self._hero_direction(other)
                    actor.face_idle()
                else:
                    actor.face(other.feet.center)
        elif kind == "turn":
            actor = self._actor(args[0])
            if actor is hero:
                hero.facing = args[1]
                hero.face_idle()
            elif actor is not None:
                actor.facing = args[1]
                actor.walking, actor.goal = 0.0, None
                actor.image = actor._image()
        elif kind == "say":
            self.adventure.say(args[0])
        elif kind == "wait":
            self.current, self.left = ("wait", None), float(args[0])
        elif kind == "pose":
            actor = self._actor(args[0])
            seconds = float(args[2]) if len(args) > 2 else 1.0
            if actor is hero:
                frames = hero.frames(args[1])
                if frames:
                    self.current, self.left = ("hero_pose", frames), seconds
            elif actor is not None:
                actor.play(actor.pose_frames(args[1]), POSE_TICKS, loop=True, macro=args[1])
                self.current, self.left = ("pose", actor), seconds
        elif kind == "transform":
            actor = self._actor(args[0])
            if actor is not None:
                sfx.play("powerup")
                actor.play(actor.pose_frames("Transform"), TRANSFORM_TICKS, macro="Transform")
                self.current = ("transform", args)
        elif kind == "lift":
            actor = self._actor(args[0])
            if actor is not None:
                macro = f"Hurt {actor.facing}" if actor.pose_frames(f"Hurt {actor.facing}") else "Hurt Down"
                actor.play(actor.pose_frames(macro)[:1], POSE_TICKS, macro=macro)
                seconds = float(args[2]) if len(args) > 2 else 1.0
                self.current = ("lift", (actor, float(args[1]) / max(0.01, seconds)))
                self.left = seconds
        elif kind in ("blast", "strike"):
            self._attack(kind, args[0], args[1])
        elif kind == "parry":
            self._parry(args[0], args[1], args[2] if len(args) > 2 else None)
        elif kind == "fall" and args[0] == "hero":
            self._knock_out_hero()
        elif kind == "fall":
            actor = self._actor(args[0])
            if actor is not None:
                animator = actor.animator
                if not actor.pose_frames("Faint") and animator is not None and animator.form != "base" \
                        and "base" in animator.forms and animator.forms["base"].frame_count("Faint"):
                    # Knocked out, a Super Saiyan is one no more (Goku, his
                    # SSJ sheet without knock-out frames)
                    animator.set_form("base")
                macro = "Faint" if actor.pose_frames("Faint") else f"Hurt {actor.facing}"
                frames = actor.pose_frames(macro)
                actor.play(frames, POSE_TICKS * 2, macro=macro)
                self.current, self.left = ("wait", None), POSE_TICKS * 2 * len(frames) / timing.REFERENCE_FPS
        elif kind == "rise":
            self._hero_rises()
        elif kind == "explode":
            actor = self._remove(args[0])
            if actor is not None:
                sfx.play("impact")
                self._flash(actor, 64)
            self.current, self.left = ("wait", None), 0.8
        elif kind == "power_up":
            self._power_up(args[0] if args else "ssj")
        elif kind == "leave":
            if args[0] == "hero":
                self._move_hero((hero.feet.centerx, hero.feet.bottom - FLY_HEIGHT * 1.5), "fly", then_hide=True)
            else:
                actor = self.actors.get(args[0])
                if actor is not None:
                    self._fly(actor, (0, -FLY_HEIGHT * 1.5), "Up", remove=True)
        elif kind == "land":
            near = self._actor(args[1]) if len(args) > 1 and args[1] else None
            offset = args[2] if len(args) > 2 else (0, 0)
            feet = near.feet.midbottom if near is not None else hero.feet.midbottom
            target = (feet[0] + offset[0], feet[1] + offset[1])
            self._show_hero()
            self._place_hero((target[0], target[1] - FLY_HEIGHT))
            self._move_hero(target, "fly")
        elif kind == "place":
            near = self._actor(args[1]) if len(args) > 1 and args[1] else None
            offset = args[2] if len(args) > 2 else (0, 0)
            feet = near.feet.midbottom if near is not None else hero.feet.midbottom
            self._show_hero()
            self._place_hero((feet[0] + offset[0], feet[1] + offset[1]))
            if near is not None:
                hero.facing = self._hero_direction(near)
            hero.face_idle()
        elif kind in ("fly", "run"):
            self._show_hero()
            if isinstance(args[1], str):
                # Up to someone: next to it (offset from its feet)
                near = self._actor(args[1])
                offset = args[2] if len(args) > 2 else (0, 0)
                if near is not None:
                    feet = near.feet.midbottom
                    self._move_hero((feet[0] + offset[0], feet[1] + offset[1]), kind)
            else:
                self._move_hero(tuple(args[1]), kind)
        elif kind == "hide":
            self._hide_hero()
        elif kind in ("fade", "unfade"):
            colour = COLOURS.get(args[0], (0, 0, 0)) if kind == "fade" else None
            seconds = float(args[1] if kind == "fade" and len(args) > 1 else args[0] if args and kind == "unfade"
                            else 1.0)
            self.adventure.fade_to(colour, seconds)
            self.current = ("fade", None)

    def _step(self):
        """The act going on: True once it is over."""
        kind, data = self.current
        seconds = timing.ticks() / timing.REFERENCE_FPS
        hero = self.adventure.hero
        if kind in ("wait", "pose", "hero_pose"):
            self.left -= seconds
            if kind == "hero_pose" and (hero.action is None or hero.action["name"] != "pose"):
                hero._play("pose", data, POSE_CLOCK_SPEED)
            if self.left > 0:
                return False
            if kind == "pose":
                data.play(None)
            if kind == "hero_pose":
                hero.action = None
                hero.face_idle()
        elif kind in ("blast", "strike"):
            self.left -= seconds
            if self.left > 0:
                return False
            attacker, who = data
            target = self._actor(who)
            if attacker is not hero:
                attacker.play(None)
            if target is not None:
                sfx.play("impact" if kind == "blast" else "melee")
                self._flash(target, 32 if kind == "blast" else 20)
                if target is hero:
                    hero.start_action("hurt", f"Hurt {hero.facing}", POSE_CLOCK_SPEED)
                else:
                    macro = f"Hurt {target.facing}" if target.pose_frames(f"Hurt {target.facing}") else "Hurt Down"
                    target.play(target.pose_frames(macro)[:1], POSE_TICKS, macro=macro)
                self.current, self.left = ("wait", None), FLASH_SECONDS
                return False
        elif kind == "parry":
            self.left -= seconds
            if self.left > 0:
                return False
            attacker, defender = data
            if attacker is hero:
                hero.action = None
                hero.face_idle()
            else:
                attacker.play(None)
            sfx.play("block")
            self._flash(defender, 20)
            self.current, self.left = ("hold_block", defender), FLASH_SECONDS
            return False
        elif kind == "hold_block":
            self.left -= seconds
            if self.left > 0:
                return False
            if data is hero:
                hero.stop_block()
                hero.face_idle()
            else:
                data.play(None)
        elif kind == "lift":
            actor, speed = data
            self.left -= seconds
            actor.position[1] -= speed * seconds
            actor.update()
            if self.left > 0:
                return False
        elif kind == "fly_actor":
            actor, goal, remove, landing = data
            if not self._advance(actor, goal, FLY_SPEED * seconds):
                return False
            actor.play(None)
            if remove:
                self._remove(next((who for who, a in self.actors.items() if a is actor), None))
            elif landing:
                actor.face(hero.feet.center)
        elif kind == "move_hero":
            goal, how, then_hide = data
            # (who cannot fly floats, standing)
            frames = hero.frames(f"{'Fly' if how == 'fly' else 'Run'} {hero.facing}") or \
                [hero.animator.image_by_name(f"IDLE {hero.facing}", hero.facing == "Left")]
            if hero.action is None or hero.action["name"] != "scene_move":
                hero._play("scene_move", frames, POSE_CLOCK_SPEED)
            feet = hero.feet.midbottom
            speed = FLY_SPEED if how == "fly" else RUN_SPEED
            distance = math.dist(feet, goal)
            step = min(distance, speed * seconds)
            if distance > 0.5:
                self._place_hero((feet[0] + (goal[0] - feet[0]) * step / distance,
                                  feet[1] + (goal[1] - feet[1]) * step / distance))
                if distance - step > 0.5:
                    return False
            hero.action = None
            hero.face_idle()
            if then_hide:
                self._hide_hero()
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
                    replaced.face(hero.feet.center)
                self.current, self.left = ("wait", None), FLASH_SECONDS
                return False
        elif kind == "rise":
            if hero.action is not None and hero.action["name"] == "rising":
                return False
            hero.face_idle()
        elif kind == "power_up":
            if hero.action is not None:
                return False
        elif kind == "fade":
            if not self.adventure.fade_done():
                return False
        self.current = None
        return True

    # ---- Moving ----------------------------------------------------------------------
    @staticmethod
    def _advance(actor, goal, step):
        """Moves actor's feet towards goal; True once there."""
        feet = actor.rect.midbottom
        distance = math.dist(feet, goal)
        if distance <= step:
            actor.rect.midbottom = goal
        else:
            actor.rect.midbottom = (round(feet[0] + (goal[0] - feet[0]) * step / distance),
                                    round(feet[1] + (goal[1] - feet[1]) * step / distance))
        actor.position = [float(actor.rect.x), float(actor.rect.y)]
        actor.update()
        return distance <= step

    def _fly_in(self, actor):
        """It comes from high above, flying, and lands where it stands."""
        goal = actor.rect.midbottom
        actor.rect.midbottom = (goal[0], goal[1] - FLY_HEIGHT)
        actor.position = [float(actor.rect.x), float(actor.rect.y)]
        frames, macro = fly_frames(actor, "Down")
        actor.play(frames, POSE_TICKS, loop=True, macro=macro)
        actor.update()
        self.current = ("fly_actor", (actor, goal, False, True))

    def _fly(self, actor, offset, direction, remove=False):
        feet = actor.rect.midbottom
        frames, macro = fly_frames(actor, direction)
        actor.play(frames, POSE_TICKS, loop=True, macro=macro)
        self.current = ("fly_actor", (actor, (feet[0] + offset[0], feet[1] + offset[1]), remove, False))

    def _place_hero(self, feet):
        hero = self.adventure.hero
        hero.position[0] += feet[0] - hero.feet.midbottom[0]
        hero.position[1] += feet[1] - hero.feet.midbottom[1]
        hero.update()
        hero.save_location()

    def _move_hero(self, goal, how, then_hide=False):
        hero = self.adventure.hero
        feet = hero.feet.midbottom
        if math.dist(feet, goal) > 1:
            hero.facing = _direction(feet, goal)
        hero.action = None
        self.current = ("move_hero", (goal, how, then_hide))

    def _hide_hero(self):
        hero = self.adventure.hero
        group = self.world.get_map().group
        if hero in group:
            group.remove(hero)
        self.hero_hidden = True

    def _show_hero(self):
        if self.hero_hidden:
            self.world.get_map().group.add(self.adventure.hero)
            self.hero_hidden = False

    # ---- Fighting --------------------------------------------------------------------
    def _attack(self, kind, attacker_name, target_name):
        attacker, target = self._actor(attacker_name), self._actor(target_name)
        if attacker is None or target is None:
            return
        hero = self.adventure.hero
        pose = "Special" if kind == "blast" else "Attack"
        if attacker is hero:
            attacker.facing = self._hero_direction(target)
            frames = hero.frames(f"{pose} {hero.facing}")
            if frames:
                hero._play(kind, frames[:6] if kind == "strike" else frames, POSE_CLOCK_SPEED,
                           hold_ticks=POSE_TICKS * 2)
            else:
                hero.face_idle()
        else:
            attacker.face(target.feet.center)
            macro = f"{pose} {attacker.facing}"
            frames = attacker.pose_frames(macro)
            if kind == "blast" and not frames:
                macro = f"Attack {attacker.facing}"
                frames = attacker.pose_frames(macro)[:3]
            attacker.play(frames[:6] if kind == "strike" else frames, POSE_TICKS, macro=macro)
        if kind == "blast":
            sfx.play("laser")
        self.current = (kind, (attacker, target_name))
        self.left = BLAST_SECONDS if kind == "blast" else STRIKE_SECONDS

    def _parry(self, attacker_name, defender_name, technique=None):
        """attacker swings (a technique's pose, else a punch), defender
        guards: the blow is blocked."""
        attacker, defender = self._actor(attacker_name), self._actor(defender_name)
        if attacker is None or defender is None:
            return
        hero = self.adventure.hero
        if attacker is hero:
            hero.facing = self._hero_direction(defender)
            frames = (hero.frames(f"Tech {technique} {hero.facing}") if technique else []) or \
                hero.frames(f"Attack {hero.facing}")[:6]
            if frames:
                hero._play("parry", frames, POSE_CLOCK_SPEED, hold_ticks=POSE_TICKS * 2)
        else:
            attacker.face(defender.feet.center)
            macro = f"Tech {technique} {attacker.facing}" if technique else ""
            frames = attacker.pose_frames(macro) if macro else []
            if not frames:
                macro = f"Attack {attacker.facing}"
                frames = attacker.pose_frames(macro)[:6]
            attacker.play(frames, POSE_TICKS, macro=macro)
        if defender is hero:
            hero.facing = self._hero_direction(attacker)
            hero.start_block()
        else:
            defender.face(attacker.feet.center)
            macro = f"Block {defender.facing}"
            defender.play(defender.pose_frames(macro), POSE_TICKS, loop=True, macro=macro)
        sfx.play("sword" if technique and "sword" in technique else "melee")
        self.current = ("parry", (attacker, defender))
        self.left = PARRY_SECONDS

    def _knock_out_hero(self):
        """The hero falls, and lies there until it rises or the scene is
        over (its knock-out frames, held: the world keeps showing them)."""
        hero = self.adventure.hero
        frames = hero._load_faint_frames()
        if not frames:
            return
        hero._play("knocked_out", frames, hero.FAINT_CLOCK_SPEED, hold_ticks=10 ** 9)
        self.current = ("wait", None)
        self.left = len(frames) * Config.CLOCK_LIMIT / hero.FAINT_CLOCK_SPEED / timing.REFERENCE_FPS

    def _hero_rises(self):
        """Up again: its knock-out frames, backwards."""
        hero = self.adventure.hero
        frames = hero._load_faint_frames() if hero.action is None or hero.action["name"] != "knocked_out" \
            else hero.action["frames"]
        hero.faint_frames = None
        hero.faint_index, hero.faint_clock, hero.faint_finished = 0, 0, False
        if frames:
            hero._play("rising", list(reversed(frames)), hero.FAINT_CLOCK_SPEED)
            self.current = ("rise", None)
        else:
            hero.action = None
            hero.face_idle()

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
        self._show_hero()
        hero.scripted = False
        if hero.action is not None and hero.action["name"] in ("knocked_out", "scene_move", "pose", "rising",
                                                                "parry"):
            hero.action = None  # (up again: the next step may need it)
            hero.face_idle()
        if self.on_done:
            self.on_done()


def _direction(start, goal):
    dx, dy = goal[0] - start[0], goal[1] - start[1]
    if abs(dx) > abs(dy):
        return "Right" if dx > 0 else "Left"
    return "Down" if dy > 0 else "Up"
