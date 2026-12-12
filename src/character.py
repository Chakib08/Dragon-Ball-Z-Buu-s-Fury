import pygame

import roster
import sfx
from animation import AnimationDirection, AnimationType, Animator
from contact import most_reaching
from movement import resolve_movement_collisions
from techniques import load_techniques
from utils import timing
from utils.config import Config
from stats import AVERAGE_HP, character_stats

DIRECTION_VECTORS = {
    AnimationDirection.RIGHT.value: (1, 0),
    AnimationDirection.LEFT.value: (-1, 0),
    AnimationDirection.DOWN.value: (0, 1),
    AnimationDirection.UP.value: (0, -1),
}


class Character(pygame.sprite.Sprite):
    """A sprite that can move, fight, get hurt and be knocked out.

    What it looks like is its animator's business (self.animator, see
    animation.py): the forms, the frame shown and the walk cycle. The
    character decides what happens (moves, strikes, flinches) and tells the
    animator what to show.
    """

    BASE_FORM = Animator.BASE_FORM
    SUPER_FORM = Animator.SUPER_FORM
    SUPER_3_FORM = Animator.SUPER_3_FORM
    SUPER_FORMS = Animator.SUPER_FORMS

    MAX_HP = 200
    MAX_KI = 100
    WALK_SPEED = 1
    RUN_SPEED = 2
    # A Super Saiyan (powered up) walks and runs this much faster
    SUPER_SPEED_MULTIPLIER = 1.5
    # Share of incoming damage that gets through (lower = tougher)
    DAMAGE_TAKEN = 1.0
    SUPER_DAMAGE_TAKEN = 0.5
    # Minimum time between two hurt animations (0: every hit). Nobody gets
    # stun-locked: the player acts out of a flinch with a button press, an
    # NPC when its next strike is due (see CombatSystem)
    FLINCH_COOLDOWN_MS = 0
    # Whether a punch already thrown goes on through the hits taken (the
    # NPCs': see NPC.STRIKES_THROUGH_HITS)
    STRIKES_THROUGH_HITS = False
    # A form kept for good (a story fight's "keep_form": Super Saiyan Goku
    # against 100% Frieza): it cannot revert, and burns no ki
    stays_super = False
    # Moved by a story scene (flying over a cliff, into a ship): no wall
    # stops it then
    scripted = False
    # Time between two strikes: the same for the player and the NPCs
    ATTACK_COOLDOWN_MS = 400

    # Pushed this many map pixels away from whoever lands a hit, spread over
    # KNOCKBACK_FRAMES frames (slowing down as it goes)
    KNOCKBACK_DISTANCE = 4
    KNOCKBACK_FRAMES = 6
    # Guarding takes 70% less damage (the hit still pushes)
    BLOCK_DAMAGE_TAKEN = 0.3
    # Body on the ground (see body): this share of the standing sprite's
    # width (at least the legs), this deep. The depth keeps a character who
    # walks up to another from above from being drawn on top of him
    BODY_SHARE_OF_WIDTH = 0.75
    BODY_DEPTH = 10
    BODY_DEPTH_SHARE = 0.55
    MAX_FEET_WIDTH = 10
    LEGS_HEIGHT = 6
    MIN_BODY_WIDTH = 6

    # Animation clock units added per frame (higher = faster animation)
    ATTACK_CLOCK_SPEED = 20
    HURT_CLOCK_SPEED = 12
    SPECIAL_CLOCK_SPEED = 16
    FAINT_CLOCK_SPEED = 8

    can_transform = False
    # The player's side (NPCs say which side they are on, see npc.py)
    team = "heroes"

    def __init__(self, pos_x, pos_y, name):
        super().__init__()
        self.animator = Animator(name)
        if roster.stays_super(name):
            # A Super Saiyan for good (Majin Vegeta): see can_revert
            self.stays_super = True
        self.speed = 0
        self.position = [pos_x, pos_y]
        self.old_position = self.position.copy()
        self._measure_body()
        self.facing = AnimationDirection.DOWN.value

        self._apply_stats()
        self.hp = self.max_hp
        self.ki = self.max_ki
        self.last_flinch_ms = None
        self._powered_up = False
        self.blocking = False
        # Remaining push from the last hit: (x step, y step, frames left)
        self.knockback = None
        # Which move of the attack combo comes next
        self.attack_move_index = 0
        # Special techniques (ki), from Config/characters/<name>/specials.json
        self.techniques = load_techniques(self)

        # Short animation that locks the character (hurt, transform, special)
        self.action = None
        # While fused (evolution.py): who it was, its partner, when it ends
        self.fusion = None
        # After a fusion: when it can fuse again ({"ends_ms", "total_ms"})
        self.fusion_cooldown = None
        self.faint_frames = None
        self.faint_index = 0
        self.faint_clock = 0
        self.faint_finished = False

    def _measure_body(self):
        self.rect = self.image.get_rect()
        # What bumps into walls; capped so that a big sprite (Broly) still
        # fits through the passages everyone else uses
        self.feet = pygame.Rect(0, 0, min(self.rect.width / 4, self.MAX_FEET_WIDTH), 4)
        self.body_width = self._measure_body_width()
        # A big body is deeper too, or others could stand right in it
        self.body_depth = max(self.BODY_DEPTH, round(self.body_width * self.BODY_DEPTH_SHARE))

    @property
    def hp_scale(self):
        """The game counts health in its own small units (MAX_HP, twice as
        many for an NPC); shown, it is on the scale of the stats (stats.py:
        an average fighter has 3000 HP). Times this: a fighter at full health
        shows its card's HP exactly (more, made stronger by a level or a
        difficulty)."""
        stats = getattr(self, "stats", None)
        if stats is None:
            return AVERAGE_HP / self.MAX_HP
        return stats.hp / max(1, round(self.MAX_HP * stats.hp_factor))

    def shown_hp(self, amount):
        """An amount of health as the player sees it (see hp_scale)."""
        return round(amount * self.hp_scale)

    def _apply_stats(self):
        """The character's own strength (Config/stats.json)."""
        self.stats = stats = character_stats(self.character_name)
        # Its punches and kicks, and its special techniques (CombatSystem)
        self.power = stats.attack_factor
        self.special_power = stats.special_factor
        # Its speeds (WALK_SPEED and RUN_SPEED are everyone's base)
        self.walk_speed = self.WALK_SPEED * stats.speed_factor
        self.run_speed = self.RUN_SPEED * stats.speed_factor
        self.max_hp = round(self.MAX_HP * stats.hp_factor)
        self.max_ki = round(self.MAX_KI * stats.ki_factor)
        if getattr(self, "ki", None) is not None:
            self.ki = min(self.ki, self.max_ki)
        # base_damage_taken: a mode's own share (online play), else the class's
        self.damage_taken = getattr(self, "base_damage_taken", self.DAMAGE_TAKEN) / stats.defense_factor

    def become(self, name):
        """Turn into another character on the spot (a Potara fusion, Cell
        absorbing an android): its looks, stats and techniques, with the
        same share of HP, standing where this one stood."""
        share = self.hp / self.max_hp if self.max_hp else 1.0
        ground = self.rect.midbottom
        self.animator = Animator(name)
        self.action = None
        self.blocking = False
        self.knockback = None
        self._powered_up = False
        self.selected_level = 0
        self.faint_frames = None
        self.faint_index = 0
        self.faint_finished = False
        self._measure_body()
        self.rect.midbottom = ground
        self.position = [float(self.rect.x), float(self.rect.y)]
        self.update()
        self.save_location()
        self._apply_stats()
        self.hp = self.max_hp * share
        self.techniques = load_techniques(self)
        self.face_idle()

    # ---- Looks (the animator's) ---------------------------------------------------
    @property
    def image(self):
        """The frame to draw (pygame's sprite groups read it)."""
        return self.animator.image

    @image.setter
    def image(self, image):
        self.animator.image = image

    @property
    def animation_name(self):
        return self.animator.animation_name

    @animation_name.setter
    def animation_name(self, name):
        self.animator.animation_name = name

    @property
    def character_name(self):
        return self.animator.character_name

    @property
    def form(self):
        return self.animator.form

    @property
    def forms(self):
        return self.animator.forms

    def has_form(self, form):
        return self.animator.has_form(form)

    def set_form(self, form):
        self.animator.set_form(form)

    def has_animation(self, animation_name):
        return self.animator.has_animation(animation_name)

    def frame_count(self, animation_macro):
        return self.animator.frame_count(animation_macro)

    def frames(self, animation_macro, count=None):
        return self.animator.frames(animation_macro, count)

    def frame_image(self, animation_name, flipped=False):
        return self.animator.image_by_name(animation_name, flipped)

    def attack_moves(self, direction):
        return self.animator.attack_moves(direction)

    # ---- Online play ----------------------------------------------------------
    def snapshot(self):
        """What the other player needs to draw this character exactly."""
        state = {
            "x": round(self.position[0], 2),
            "y": round(self.position[1], 2),
            "facing": self.facing,
            "form": self.form,
            "hp": round(self.hp, 2),
            "max_hp": self.max_hp,
            "ki": round(self.ki, 2),
            "blocking": self.blocking,
            "powered": self.powered_up,
            # Who it is: a fusion or an absorption changes it
            "character": self.character_name,
        }
        if self.faint_frames:
            state["faint"] = self.faint_index
        else:
            key = self.animator.frame_key()
            if key is not None:
                state["frame"] = list(key)
        return state

    # ---- Position -------------------------------------------------------------
    def _measure_body_width(self):
        """Width the character takes on the ground, from the standing pose:
        most of the drawn width (arms, Broly's bulk), at least the legs."""
        image = self.frame_image("IDLE Down")
        mask = pygame.mask.from_surface(image)
        rects = mask.get_bounding_rects()
        if not rects:
            return self.MIN_BODY_WIDTH
        drawn = rects[0].unionall(rects[1:]).width
        width, height = image.get_size()
        legs = [x for x in range(width) for y in range(max(0, height - self.LEGS_HEIGHT), height)
                if mask.get_at((x, y))]
        legs_width = max(legs) - min(legs) + 1 if legs else 0
        return max(self.MIN_BODY_WIDTH, legs_width, round(drawn * self.BODY_SHARE_OF_WIDTH))

    @property
    def body(self):
        """The ground the character takes: other characters cannot walk
        into it (its feet, self.feet, are what bumps into walls)."""
        body = pygame.Rect(0, 0, self.body_width, self.body_depth)
        body.midbottom = self.rect.midbottom
        return body

    def update(self):
        self.rect.topleft = self.position
        self.feet.midbottom = self.rect.midbottom

    def save_location(self):
        self.old_position = self.position.copy()

    def image_offset(self):
        """Where to draw the current frame relative to the rect: frames have
        different sizes, so keep them centered with the feet on the ground
        (a frame can hang below the feet: a blade held down)."""
        dx, dy = self.animator.anchor_shift(self.image)
        return (
            (self.rect.width - self.image.get_width()) // 2 + dx,
            self.rect.height - self.image.get_height() + dy,
        )

    # ---- Looping animations -----------------------------------------------------
    def face_idle(self, direction=None):
        """Stand still, facing the given (or current) direction."""
        if direction is not None:
            self.facing = direction
        self.animator.reset()
        self.animator.show(f"IDLE {self.facing}",
                           flipped=self.facing == AnimationDirection.LEFT.value)

    def move(self, animation_macro, animation_count, movement=None):
        macro, side = animation_macro.split()
        self.facing = side
        self.speed = self.run_speed if macro == AnimationType.RUN.value else self.walk_speed
        if self.powered_up:
            self.speed *= self.SUPER_SPEED_MULTIPLIER

        if movement is None:
            movement = DIRECTION_VECTORS[side]
        length = (movement[0] ** 2 + movement[1] ** 2) ** 0.5
        if length == 0:
            return

        step = self.speed * timing.ticks()
        self.old_position = self.position.copy()
        self.position[0] += movement[0] / length * step
        self.position[1] += movement[1] / length * step
        self.animator.loop(animation_macro, animation_count, Config.CLOCK_SPEED, timing.ticks())

    def strike(self):
        """One attack move: a punch or a kick, the next one of the combo.

        Returns False if the character has no attack sprites.
        """
        moves = self.attack_moves(self.facing)
        if not moves:
            return False
        frames = moves[self.attack_move_index % len(moves)]
        self.attack_move_index += 1
        self._play("attack", frames, self.ATTACK_CLOCK_SPEED)
        sfx.play("miss")  # the swing (a hit adds its own sound)
        return True

    def strike_frame(self):
        """The frame of the current punch or kick that reaches out (the
        farthest towards where it faces), for contact (see contact.py); the
        current frame when not striking."""
        action = self.action
        if action is None or action["name"] != "attack":
            return self.image
        return most_reaching(action["frames"], self.facing)

    # ---- Forms ------------------------------------------------------------------
    @property
    def is_super(self):
        return self.form in self.SUPER_FORMS

    def transform(self):
        """Only characters that can transform do anything here (see saiyan.py)."""
        return False

    @property
    def powered_up(self):
        """Whether the Super Saiyan bonuses apply (more damage dealt, less
        taken). Transforming powers up; a character that only exists as a
        Super Saiyan looks the part but powers up separately (see power_up)."""
        return self.can_revert or self._powered_up or (self.stays_super and self.is_super)

    def power_up(self):
        self._powered_up = True

    @property
    def can_revert(self):
        """False for a character that only exists as a Super Saiyan, or that
        stays one (stays_super: no going back, no ki burnt)."""
        return self.is_super and self.has_form(self.BASE_FORM) and not self.stays_super

    def revert(self):
        """Back to the base form."""
        if self.can_revert:
            self.set_form(self.BASE_FORM)
            self.face_idle()

    # ---- Damage -----------------------------------------------------------------
    def take_damage(self, amount, source=None, push=1.0):
        """Lose health; source is the position the hit came from (it pushes
        the character away from there, push times the usual distance)."""
        if self.action is not None and self.action["name"] == "evolve":
            return 0  # untouchable while fusing or absorbing
        amount *= self.damage_taken
        if self.powered_up:
            amount *= self.SUPER_DAMAGE_TAKEN
        if self.blocking:
            amount *= self.BLOCK_DAMAGE_TAKEN
        finisher = getattr(self, "finisher", None)
        if finisher and getattr(self, "hit_by", None) != finisher and self.hp > 0:
            # Only that technique can beat it (an Epic Fight's quest)
            amount = min(amount, self.hp - 1)
        elif finisher and getattr(self, "finisher_kills", False) and self.hp > 0:
            # ...and it does at once (Trunks' sword through Mecha Frieza)
            amount = self.hp
        alive = self.hp > 0
        self.hp = max(0, self.hp - amount)
        if alive and self.hp <= 0 and getattr(self, "undying", False):
            # Training: never knocked out, its health fills up again
            self.hp = self.max_hp
            sfx.play("powerup")
            alive = False
        if amount > 0:
            if alive and self.hp <= 0:
                sfx.play("ko")
            elif self.blocking:
                sfx.play("block")
            else:
                sfx.play("melee" if push <= 1.0 else "impact")
        # Nothing stops some actions (Majin Vegeta's Final Explosion): hurt,
        # but neither pushed nor flinching
        steadfast = self.action is not None and self.action.get("steadfast") and self.hp > 0
        if amount > 0 and source is not None and not steadfast:
            self.push_from(source, push)
        if amount > 0 and self.hp > 0 and not self.blocking and not steadfast:
            self._flinch()
        return amount

    def push_from(self, source, strength=1.0):
        dx = self.feet.centerx - source[0]
        dy = self.feet.centery - source[1]
        length = (dx * dx + dy * dy) ** 0.5
        if length == 0:
            # Same spot: push away from where the character is facing
            dx, dy = DIRECTION_VECTORS[self.facing]
            dx, dy, length = -dx, -dy, 1
        # The steps add up to the full distance: first frames move the most
        frames = self.KNOCKBACK_FRAMES
        first_step = 2 * self.KNOCKBACK_DISTANCE * strength / (frames + 1)
        self.knockback = (dx / length * first_step, dy / length * first_step, frames)

    def update_knockback(self, collisions, bodies=()):
        """Move one step of the current push (stopped by walls and by other
        characters' bodies). Returns True while being pushed."""
        if self.knockback is None:
            return False
        step_x, step_y, frames = self.knockback
        # The push moves frames/KNOCKBACK_FRAMES of a step each 60 FPS frame
        # (slowing down as it goes). A slow device covers several frames at
        # once, maybe fractions: the distance between "frames left" f0 and
        # f1 is the sum of those shares, f(f+1)/2 / KNOCKBACK_FRAMES apart,
        # so the whole push is the same at any frame rate
        left = max(0.0, frames - timing.ticks())
        share = (frames * (frames + 1) - left * (left + 1)) / 2 / self.KNOCKBACK_FRAMES
        self.old_position = self.position.copy()
        self.position[0] += step_x * share
        self.position[1] += step_y * share
        self.update()
        resolve_movement_collisions(self, collisions, bodies)
        frames = left
        self.knockback = (step_x, step_y, frames) if frames > 1e-6 else None
        return True

    # ---- Blocking ---------------------------------------------------------------
    def start_block(self):
        """Guard: half the damage and no flinch while it is held.
        Returns False when the character cannot guard right now."""
        if self.hp <= 0 or self.action is not None:
            self.stop_block()
            return False
        if not self.blocking:
            self.blocking = True
            self.animator.reset()
        name = f"Block {self.facing} 0"
        if self.has_animation(name):
            self.animator.show(f"Block {self.facing}", frame=name,
                               flipped=self.facing == AnimationDirection.LEFT.value)
        else:
            # No guard sprite in this form: hold the standing pose
            self.face_idle()
        return True

    def stop_block(self):
        if self.blocking:
            self.blocking = False
            self.face_idle()

    def _flinch(self):
        # Not while transforming, and not again right after the last flinch
        # Transforming and teleporting cannot be interrupted
        if self.action is not None and self.action["name"] in ("transform", "teleport"):
            return
        if self.STRIKES_THROUGH_HITS and self.action is not None and self.action["name"] == "attack":
            return
        now = pygame.time.get_ticks()
        if (
            self.FLINCH_COOLDOWN_MS
            and self.last_flinch_ms is not None
            and now - self.last_flinch_ms < self.FLINCH_COOLDOWN_MS
        ):
            return
        if self.start_action("hurt", f"Hurt {self.facing}", clock_speed=self.HURT_CLOCK_SPEED):
            self.last_flinch_ms = now

    # ---- One-shot actions (hurt, transform, special) ------------------------------
    def start_action(self, name, animation_macro, clock_speed, hold_ticks=0,
                     on_last_frame=None, on_done=None):
        """Play "<macro> 0..n" once. Returns False if the frames are missing.

        on_last_frame fires when the last frame appears, on_done when the
        action is over (after the last frame was held for hold_ticks).
        """
        frames = self.frames(animation_macro)
        if not frames:
            return False
        self._play(name, frames, clock_speed, hold_ticks, on_last_frame, on_done)
        return True

    def _play(self, name, frames, clock_speed, hold_ticks=0, on_last_frame=None, on_done=None,
              on_frame=None):
        """on_frame: (index, callback), called when frame index appears."""
        self.action = {
            "name": name,
            "frames": frames,
            "index": 0,
            "clock": 0,
            "clock_speed": clock_speed,
            "hold_ticks": hold_ticks,
            "on_last_frame": on_last_frame,
            "on_done": on_done,
            "on_frame": on_frame,
        }
        self.animator.reset()
        self.image = frames[0]
        self._fire_frame_callback(self.action)
        if len(frames) == 1:
            self._fire_last_frame(self.action)

    @staticmethod
    def _fire_frame_callback(action):
        on_frame = action.get("on_frame")
        if on_frame is not None and action["index"] >= on_frame[0]:
            action["on_frame"] = None
            on_frame[1]()

    def cancel_hurt(self):
        """Stop a hurt animation early (the player acting out of a flinch)."""
        if self.action is not None and self.action["name"] == "hurt":
            self.action = None
            self.face_idle()

    @staticmethod
    def _fire_last_frame(action):
        callback, action["on_last_frame"] = action["on_last_frame"], None
        if callback is not None:
            callback()

    def update_action(self):
        """Advance the running action. Returns True while the character is busy."""
        action = self.action
        if action is None:
            return False

        frames = action["frames"]
        last = len(frames) - 1
        self.image = frames[action["index"]]
        ticks = timing.ticks()
        if action["index"] < last:
            action["clock"] += action["clock_speed"] * ticks
            if action["clock"] >= Config.CLOCK_LIMIT:
                action["clock"] = 0
                action["index"] += 1
                self.image = frames[action["index"]]
                self._fire_frame_callback(action)
                if action["index"] == last:
                    self._fire_last_frame(action)
            return True

        if action["hold_ticks"] > 0:
            action["hold_ticks"] -= ticks
            return True
        action["clock"] += action["clock_speed"] * ticks
        if action["clock"] < Config.CLOCK_LIMIT:
            return True

        self.action = None
        if action["on_done"] is not None:
            action["on_done"]()
        if self.action is None:  # on_done may have started the next action
            self.face_idle()
            return False
        return True

    # ---- Knock-out --------------------------------------------------------------
    def _load_faint_frames(self):
        flipped = self.facing == AnimationDirection.LEFT.value
        names = [f"Faint {index}" for index in range(self.frame_count("Faint"))]
        if names:
            images = [self.frame_image(name, flipped) for name in names]
        else:
            images = self._falling_frames()
        frames = []
        for frame in images:
            # Pad the shorter "lying down" frames to the standing height
            colorkey = frame.get_colorkey()
            size = (frame.get_width(), max(self.rect.height, frame.get_height()))
            if colorkey is None:
                # A scaled sheet's frames: see-through by their own alpha
                padded = pygame.Surface(size, pygame.SRCALPHA)
                padded.fill((0, 0, 0, 0))
            else:
                padded = pygame.Surface(size)
                padded.fill(colorkey)
                padded.set_colorkey(colorkey)
            padded.blit(frame, (0, padded.get_height() - frame.get_height()))
            frames.append(padded)
        return frames

    def _falling_frames(self):
        """No knock-out sprites (Frieza's sheet, a Super Saiyan only one...):
        hit, then its side pose tipping over forward onto the ground."""
        left = self.facing == AnimationDirection.LEFT.value
        side = (AnimationDirection.LEFT if left else AnimationDirection.RIGHT).value
        count = self.frame_count(f"Hurt {side}")
        if not count:
            return []
        frames = [self.frame_image(f"Hurt {side} {count - 1}", left)]
        standing = self.frame_image(f"IDLE {side}", left)
        # (a scaled sheet's frames have no colour key: their alpha instead)
        colorkey = standing.get_colorkey() or (0, 0, 0, 0)
        standing = standing.subsurface(standing.get_bounding_rect()).copy()
        # Without the shadow under its feet
        width, height = standing.get_size()
        for y in range(height - 4, height):
            for x in range(width):
                if standing.get_at((x, y))[:3] == (0, 0, 0):
                    standing.set_at((x, y), colorkey)
        for angle in (45, 90):
            turned = pygame.transform.rotate(standing, angle if left else -angle)
            # Only what is drawn: it lies on the ground, not above it
            frames.append(turned.subsurface(turned.get_bounding_rect()).copy())
        # Lying, its body is on the ground, not held up by its hair: what
        # hangs lower than the legs' half is cut
        lying = frames[-1]
        half = lying.get_width() // 2
        legs = pygame.Rect(half if left else 0, 0, half, lying.get_height())
        ground = lying.subsurface(legs).get_bounding_rect().bottom
        frames[-1] = lying.subsurface((0, 0, lying.get_width(), ground)).copy()
        return frames

    def faint(self):
        """Play the knock-out animation once, then stay on the ground."""
        if self.faint_finished:
            return
        if self.faint_frames is None:
            # The knock-out sprites only exist in the base form
            self.action = None
            self.blocking = False
            self.set_form(self.BASE_FORM)
            self.animator.reset()
            self.faint_frames = self._load_faint_frames()
        if not self.faint_frames:
            # No knock-out sprites for this character: just stand still
            self.face_idle()
            self.faint_finished = True
            return

        self.animation_name = f"Faint {self.facing}"
        self.image = self.faint_frames[self.faint_index]
        if self.faint_index == len(self.faint_frames) - 1:
            self.faint_finished = True
            return
        self.faint_clock += self.FAINT_CLOCK_SPEED * timing.ticks()
        if self.faint_clock >= Config.CLOCK_LIMIT:
            self.faint_clock = 0
            self.faint_index += 1
