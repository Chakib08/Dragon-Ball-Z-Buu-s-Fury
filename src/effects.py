"""Special technique effects (energy blasts, beams, ki balls, shockwaves).

Effects are sprites in map coordinates: the map draws and zooms them with
the characters. Each one is advanced once per frame with update_effect(),
given the characters it can hit. Hitting calls on_hit(target, damage,
source, push); an effect cast by the online opponent has no on_hit: it only
stops on the player (its own game applies the damage).
"""

import math

import pygame

from character import DIRECTION_VECTORS
from contact import drawn_rect, effect_touches, touches
from utils import timing

EFFECT_LAYER = 2
# The characters' layer (an aura is drawn with them, just behind its fighter)
CHARACTER_LAYER = 1


class Effect(pygame.sprite.Sprite):
    FRAME_TICKS = 4

    def __init__(self):
        super().__init__()
        self.done = False
        self.ticks = 0
        self.image = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.rect = self.image.get_rect()

    def update_effect(self, targets):
        """Advance one frame; set done when finished."""

    def tick(self):
        """Count this frame (in 60 FPS frames, see utils.timing)."""
        self.ticks += timing.ticks()

    def frame_number(self, ticks_per_frame=None):
        return int(self.ticks // (ticks_per_frame or self.FRAME_TICKS))

    @staticmethod
    def _alive(targets):
        return [target for target in targets if target.hp > 0]


class Spark(Effect):
    """Hit spark (or explosion) played once."""

    def __init__(self, frames, center):
        super().__init__()
        self.frames = frames
        self.center = center
        self.image = frames[0]
        self.rect = self.image.get_rect(center=center)

    def update_effect(self, targets):
        self.tick()
        index = self.frame_number()
        if index >= len(self.frames):
            self.done = True
            return
        self.image = self.frames[index]
        self.rect = self.image.get_rect(center=self.center)


class Explosion(Effect):
    """A fighter blowing up (a Cell Jr. knocked out): sparks, then a big
    yellow blast growing and fading where it stood. Its frames: the hit
    sparks of Vegito's and the blasts of Gotenks' Buu's Fury sheets."""

    SPARKS = ("Graphics/assets/effects/vegito_fx.gif", (13, 107, 247),
              ((290, 298, 14, 15), (340, 294, 14, 15), (362, 294, 16, 16)))
    BLASTS = ("Graphics/assets/effects/gotenks_fx.gif", (13, 107, 247),
              ((199, 466, 32, 32), (250, 447, 32, 32), (330, 449, 32, 32), (370, 448, 32, 32)))
    FRAME_TICKS = 4
    _frames = None

    @classmethod
    def frames(cls):
        """Sparks then blasts, or [] when the sheets are missing."""
        if cls._frames is None:
            from animation import load_sheet
            frames = []
            try:
                for path, background, boxes in (cls.SPARKS, cls.BLASTS):
                    sheet = load_sheet(path)
                    for x, y, width, height in boxes:
                        frame = pygame.Surface((width, height))
                        frame.blit(sheet, (0, 0), (x, y, width, height))
                        frame.set_colorkey(background)
                        frames.append(frame)
            except (pygame.error, FileNotFoundError, OSError):
                frames = []
            cls._frames = frames
        return cls._frames

    def __init__(self, center, size=48):
        """center: where it blows up; size: the blast's width at its biggest."""
        super().__init__()
        self.center = center
        self.size = size
        if not self.frames():
            self.done = True
            return
        self.update_effect(())

    def update_effect(self, targets):
        self.tick()
        frames = self.frames()
        index = self.frame_number()
        if index >= len(frames) + 2:
            self.done = True
            return
        frame = frames[min(index, len(frames) - 1)]
        # It swells as it goes, and fades over its last frames
        growth = 0.6 + 0.6 * min(1.0, index / max(1, len(frames) - 1))
        side = max(8, round(self.size * growth * frame.get_width() / 32))
        self.image = pygame.transform.scale(frame, (side, round(side * frame.get_height() / frame.get_width())))
        self.image.set_colorkey(frame.get_colorkey())
        if index >= len(frames) - 1:
            self.image.set_alpha(max(0, 255 - 85 * (index - len(frames) + 2)))
        self.rect = self.image.get_rect(center=self.center)


def chest_origin(caster, direction):
    """Where an effect leaves the body: its edge, at chest height."""
    dx, dy = DIRECTION_VECTORS[direction]
    return (
        caster.rect.centerx + dx * caster.rect.width / 2,
        caster.rect.centery + 2 + dy * caster.rect.height / 2,
    )


def scale_frame(image, factor):
    """Pixel-art resize (nearest pixel), keeping the transparent colour."""
    if abs(factor - 1) < 0.01:
        return image
    size = (max(1, round(image.get_width() * factor)), max(1, round(image.get_height() * factor)))
    scaled = pygame.transform.scale(image, size)
    if image.get_colorkey() is not None:
        scaled.set_colorkey(image.get_colorkey())
    return scaled


def charge_scale(power):
    """Size of a charged technique: 0.7x at a tap, 1.2x fully charged."""
    return 0.7 + 0.5 * power


class Aura(Effect):
    """The Super Saiyan aura: golden flames around a fighter while it
    transforms (and a moment after, fading), drawn behind it.

    Its frames are the three aura flames of Vegeta's Buu's Fury sheet,
    sized to the fighter (bigger around Cell or Majin Buu)."""

    # The golden flames (Vegeta's sheet), and the auras of their own: Goku
    # Black's pink one (Super Saiyan Rosé)
    STYLES = {
        "gold": {"sheet": "Graphics/assets/effects/fusion_dance.png", "background": (0, 128, 0),
                 "boxes": ((321, 353, 32, 32), (360, 353, 32, 32), (397, 353, 32, 32)), "height": 1.35},
        "rose": {"sheet": "Graphics/assets/effects/goku_black_fx.png", "background": (87, 137, 170),
                 "boxes": ((437, 72, 96, 78), (547, 72, 96, 78), (657, 72, 96, 78)), "height": 1.5},
        # Super Saiyan Blue: the golden flames turned blue (red and blue swapped)
        "blue": {"sheet": "Graphics/assets/effects/fusion_dance.png", "background": (0, 128, 0),
                 "boxes": ((321, 353, 32, 32), (360, 353, 32, 32), (397, 353, 32, 32)), "height": 1.35,
                 "swap_red_blue": True},
    }
    CHARACTER_STYLES = {"goku_black": "rose"}
    FORM_STYLES = {"ssjb": "blue"}
    # Whose transformation sprites already have the aura painted in (the
    # form they are in meanwhile): no second one around them
    PAINTED = {("goku", "base"), ("goku", "ssj3")}
    FRAME_TICKS = 5
    FADE_TICKS = 24
    layer = CHARACTER_LAYER
    _frames = {}

    @classmethod
    def frames(cls, style="gold"):
        """The flames of a style, or [] when its sheet is missing."""
        if style not in cls._frames:
            from animation import load_sheet
            info = cls.STYLES[style]
            try:
                sheet = load_sheet(info["sheet"])
            except (pygame.error, FileNotFoundError, OSError):
                cls._frames[style] = []
                return cls._frames[style]
            frames = []
            for x, y, width, height in info["boxes"]:
                frame = pygame.Surface((width, height))
                frame.blit(sheet, (0, 0), (x, y, width, height))
                if info.get("swap_red_blue"):
                    background = tuple(info["background"])
                    for px in range(width):
                        for py in range(height):
                            r, g, b = frame.get_at((px, py))[:3]
                            if (r, g, b) != background:
                                frame.set_at((px, py), (b, g, r))
                frame.set_colorkey(info["background"])
                frames.append(frame)
            cls._frames[style] = frames
        return cls._frames[style]

    def __init__(self, fighter, action="transform", at_least=50):
        """Around fighter while its action is action (and at_least ticks)."""
        super().__init__()
        self.fighter = fighter
        self.action = action
        self.at_least = at_least
        self.fading = 0.0
        self._offset = (0, 0)
        self.style = (self.FORM_STYLES.get(fighter.form) or self.CHARACTER_STYLES.get(fighter.character_name)
                      or "gold")
        if not self.frames(self.style):
            self.style = "gold"
        if not self.frames(self.style):
            self.done = True
            return
        self.update_effect(())

    @property
    def active(self):
        action = self.fighter.action
        doing = self.action is not None and action is not None and action["name"] == self.action
        return self.fighter.hp > 0 and (doing or self.ticks < self.at_least)

    def update_effect(self, targets):
        self.tick()
        if not self.active:
            self.fading += timing.ticks()
            if self.fading >= self.FADE_TICKS:
                self.done = True
                return
        frames = self.frames(self.style)
        frame = frames[self.frame_number() % len(frames)]
        body = drawn_rect(self.fighter)
        # Taller than the fighter, a little wider than tall: flames all round
        height = max(30, round(body.height * self.STYLES[self.style]["height"]))
        width = max(26, round(max(body.width * 1.3, height * frame.get_width() / frame.get_height() * 0.85)))
        self.image = pygame.transform.scale(frame, (width, height))
        self.image.set_colorkey(self.STYLES[self.style]["background"])
        if self.fading:
            self.image.set_alpha(round(255 * (1 - self.fading / self.FADE_TICKS)))
        drawn = self.image.get_rect(midbottom=(body.centerx, body.bottom + 3))
        # The map draws the lower sprite in front: the aura's own rect stands
        # a pixel above the fighter's feet (behind it), and image_offset puts
        # the picture back where it belongs
        self.rect = drawn.copy()
        self.rect.bottom = min(drawn.bottom, self.fighter.rect.bottom - 1)
        self._offset = (0, drawn.bottom - self.rect.bottom)

    def image_offset(self):
        return self._offset


class ExplosionCharge(Aura):
    """Majin Vegeta gathering everything he has for his Final Explosion:
    the golden flames around him, swelling as the charge grows (level, 0 to
    1), flickering faster, with white sparks crackling in them."""

    FADE_TICKS = 10

    def __init__(self, fighter):
        self.level = 0.0
        super().__init__(fighter, action="charging", at_least=0)

    def update_effect(self, targets):
        self.FRAME_TICKS = max(2, round(5 - 3 * self.level))
        super().update_effect(targets)
        if self.done:
            return
        # Bigger as it charges (up to twice the usual flames), from the feet
        grow = 1 + self.level
        base = self.image
        width, height = base.get_width(), base.get_height()
        image = pygame.transform.scale(base, (round(width * grow), round(height * grow)))
        image.set_colorkey(base.get_colorkey())
        if base.get_alpha() is not None:
            image.set_alpha(base.get_alpha())
        # Sparks: a few white pixels, more as it charges
        crackle = int(self.ticks) * 7919
        for index in range(2 + round(6 * self.level)):
            x = (crackle + index * 104729) % max(1, image.get_width())
            y = (crackle // 3 + index * 15485863) % max(1, image.get_height())
            if image.get_at((x, y))[:3] != tuple(image.get_colorkey()[:3]):
                pygame.draw.rect(image, (255, 255, 255), (x, y, 2, 1))
        bottom = self.rect.bottom + self._offset[1]
        drawn = image.get_rect(midbottom=(self.rect.centerx, bottom))
        self.image = image
        self.rect = drawn.copy()
        self.rect.bottom = min(drawn.bottom, self.fighter.rect.bottom - 1)
        self._offset = (0, drawn.bottom - self.rect.bottom)


class FinalExplosion(Effect):
    """Majin Vegeta blowing up everything he has around himself: a dome of
    light swelling out from him to radius (white at the heart, golden, an
    orange rim), blasts going off in it, then fading. It hits everyone the
    dome reaches, once each, with a big push; the caster is left standing
    (see CombatSystem._release_by: on 1 HP)."""

    GROW_TICKS = 28
    HOLD_TICKS = 14
    FADE_TICKS = 20
    BLAST_EVERY = 3
    PUSH = 7.0

    def __init__(self, center, radius, damage, on_hit, spawn=None):
        super().__init__()
        self.center = center
        self.radius = radius
        self.damage = damage
        self.on_hit = on_hit
        self.spawn = spawn
        self.struck = []
        self.reach = 0.0
        self._next_blast = 0
        self._blasts = 0
        self.update_effect(())

    def _size(self):
        t = min(1.0, self.ticks / self.GROW_TICKS)
        return self.radius * (0.15 + 0.85 * (1 - (1 - t) ** 3))  # fast, then slower

    def update_effect(self, targets):
        self.tick()
        total = self.GROW_TICKS + self.HOLD_TICKS + self.FADE_TICKS
        if self.ticks >= total:
            self.done = True
            return
        self.reach = self._size()
        fading = max(0.0, (self.ticks - self.GROW_TICKS - self.HOLD_TICKS) / self.FADE_TICKS)
        self._draw(fading)
        # Blasts going off inside it while it swells
        if self.spawn is not None and self.ticks < self.GROW_TICKS + self.HOLD_TICKS and \
                self.ticks >= self._next_blast:
            self._next_blast = self.ticks + self.BLAST_EVERY
            self._blasts += 1
            angle = self._blasts * 2.39996  # the golden angle: spread all round
            distance = self.reach * (0.5 + 0.45 * ((self._blasts * 0.618) % 1))  # not over him
            where = (self.center[0] + math.cos(angle) * distance, self.center[1] + math.sin(angle) * distance * 0.8)
            self.spawn(Explosion(where, size=round(28 + 0.4 * self.reach)))
        if fading or self.on_hit is None:
            return
        for target in self._alive(targets):
            if target in self.struck:
                continue
            body = drawn_rect(target)
            near_x = min(max(self.center[0], body.left), body.right)
            near_y = min(max(self.center[1], body.top), body.bottom)
            if math.hypot(near_x - self.center[0], near_y - self.center[1]) <= self.reach:
                self.struck.append(target)
                self.on_hit(target, self.damage, self.center, self.PUSH)

    def _draw(self, fading):
        reach = max(2, round(self.reach))
        side = reach * 2 + 2
        image = pygame.Surface((side, side), pygame.SRCALPHA)
        middle = (side // 2, side // 2)
        flicker = 1 if int(self.ticks // 2) % 2 else 0
        alpha = 1 - fading
        # Rings from the rim in: orange, gold, pale yellow, a white heart
        # (light enough to see him in it, arms flung out)
        for share, colour, opacity in ((1.0, (255, 140, 30), 150), (0.88, (255, 200, 60), 170),
                                       (0.7, (255, 240, 150), 150), (0.45 + 0.05 * flicker, (255, 255, 225), 135)):
            pygame.draw.circle(image, (*colour, round(opacity * alpha)), middle, max(1, round(reach * share)))
        # A bright rim that wobbles
        pygame.draw.circle(image, (255, 255, 220, round(220 * alpha)), middle, reach, max(1, reach // 14 + flicker))
        self.image = image
        self.rect = image.get_rect(center=(round(self.center[0]), round(self.center[1])))


class HeatDome(FinalExplosion):
    """Trunks' Heat Dome Attack landing: the same dome of light, golden,
    smaller and quicker, pushing only a little (the beam is still on them)."""

    GROW_TICKS = 18
    HOLD_TICKS = 10
    FADE_TICKS = 16
    BLAST_EVERY = 4
    PUSH = 1.0


def above_head(caster, size=0):
    """Where a ball held up over the head is (a Spirit Bomb): its centre,
    for a ball of that size."""
    return caster.rect.centerx, caster.rect.top - size / 2 + 4


def forehead(caster):
    """Where the fingers touch the forehead (the Makankosappo)."""
    dx, _ = DIRECTION_VECTORS[caster.facing]
    return caster.rect.centerx + dx * 6, caster.rect.top + 9


class ChargeGlow(Effect):
    """The ki ball growing in the hands while a technique charges (above the
    head for one raised high: a Spirit Bomb)."""

    def __init__(self, frames, caster, scale=1.0, above=False, at_head=False):
        super().__init__()
        self.frames = frames
        self.caster = caster
        self.scale = scale
        self.above = above
        self.at_head = at_head
        if at_head:
            self.scale = 1.0  # sparks on the forehead, not over all of him
        self.level = 0.0
        self.update_effect(())

    def update_effect(self, targets):
        self.tick()
        index = min(len(self.frames) - 1, int(self.level * len(self.frames)))
        # A slight pulse so the charge looks alive
        pulse = 1 + 0.08 * (self.frame_number(3) % 2)
        self.image = scale_frame(self.frames[index], (0.8 + 0.4 * self.level) * pulse * self.scale)
        if self.above:
            self.rect = self.image.get_rect(center=above_head(self.caster, self.image.get_height()))
        elif self.at_head:
            self.rect = self.image.get_rect(center=forehead(self.caster))
        else:
            self.rect = self.image.get_rect(center=chest_origin(self.caster, self.caster.facing))


class Projectile(Effect):
    """An energy blast or ki ball flying straight until it hits.

    A ki blast explodes on the first fighter it touches. A ki ball (burn=True:
    a Big Bang Attack, a Spirit Bomb) does not: it lodges against the
    fighter (drifting slowly after it when pushed away) and swells, burns every fighter it
    touches (PULSES hits of PULSE_SHARE of its damage, one every PULSE_TICKS)
    and then blows up, hitting everyone in the blast for the rest
    (LAST_SHARE) with a big push."""

    PULSES = 4
    PULSE_TICKS = 8
    PULSE_SHARE = 0.15
    LAST_SHARE = 1.0 - PULSES * PULSE_SHARE
    PULSE_PUSH = 0.3
    LAST_PUSH = 2.5
    DRIFT = 0.25      # share of its speed it keeps while burning
    SWELL = 0.6       # how much bigger it is when it blows up

    def __init__(self, frames, hit_frames, origin, direction, speed, max_range, damage, on_hit,
                 grow_frames=(), spawn=None, burn=False):
        super().__init__()
        self.frames = frames
        self.hit_frames = hit_frames
        self.grow_frames = list(grow_frames)
        self.center = list(origin)
        self.direction = DIRECTION_VECTORS[direction]
        self.speed = speed
        self.max_range = max_range
        self.travelled = 0
        self.damage = damage
        self.on_hit = on_hit
        self.spawn = spawn  # called with new effects (the spark)
        self.burn = burn
        self.stopped = False          # a ball lodged against a fighter
        self.burn_ticks = 0
        self.caught = {}              # fighter -> [hits taken, tick of the next one]
        self._set_image(self.grow_frames[0] if self.grow_frames else frames[0])

    def _set_image(self, image):
        self.image = image
        self.rect = image.get_rect(center=(round(self.center[0]), round(self.center[1])))

    def _move(self, share=1.0):
        step = self.speed * share * timing.ticks()
        self.center[0] += self.direction[0] * step
        self.center[1] += self.direction[1] * step
        self.travelled += step

    def _sized(self, image, factor):
        if abs(factor - 1.0) < 0.02:
            return image
        return scale_frame(image, factor)

    def update_effect(self, targets):
        self.tick()
        growing = self.frame_number()
        if growing < len(self.grow_frames):
            # A ki ball grows in the hands before it flies
            self._set_image(self.grow_frames[growing])
            return
        if self.stopped:
            self._burn(targets)
            return
        self._move()
        frame = self.frames[self.frame_number() % len(self.frames)]
        if self.burn:
            # It shimmers as it flies
            frame = self._sized(frame, 1.0 + 0.08 * math.sin(self.ticks * 0.6))
        self._set_image(frame)
        for target in self._alive(targets):
            if effect_touches(self, target):
                if self.burn:
                    self.stopped = True
                    self._burn(targets)
                    return
                if self.on_hit is not None:
                    self.on_hit(target, self.damage, tuple(self.center), 1.5)
                self._explode(target.rect.center)
                return
        if self.travelled >= self.max_range:
            if self.burn:
                self._blow_up(targets)
            else:
                self._explode(tuple(self.center))

    def _burn(self, targets):
        """Lodged against a fighter: drift on, swell, burn, then blow up."""
        self.burn_ticks += timing.ticks()
        span = self.PULSES * self.PULSE_TICKS
        if not any(effect_touches(self, target) for target in self._alive(targets)):
            # Following the fighter it pushes back
            self._move(self.DRIFT)
        share = min(1.0, self.burn_ticks / span)
        frame = self.frames[self.frame_number() % len(self.frames)]
        self._set_image(self._sized(frame, 1.0 + self.SWELL * share + 0.06 * math.sin(self.ticks * 1.2)))
        for target in self._alive(targets):
            if not effect_touches(self, target):
                continue
            state = self.caught.setdefault(target, [0, self.burn_ticks])
            while state[0] < self.PULSES and self.burn_ticks >= state[1]:
                state[0] += 1
                state[1] += self.PULSE_TICKS
                if self.on_hit is not None:
                    self.on_hit(target, self.damage * self.PULSE_SHARE, tuple(self.center), self.PULSE_PUSH)
        if self.burn_ticks >= span:
            self._blow_up(targets)

    def _blow_up(self, targets):
        """The ball's end: a big blast hitting everyone in it."""
        size = max(self.rect.width, self.rect.height)
        blast = self.rect.inflate(size // 2, size // 2)
        if self.on_hit is not None:
            for target in self._alive(targets):
                if target in self.caught or blast.colliderect(target.rect):
                    self.on_hit(target, self.damage * self.LAST_SHARE, tuple(self.center), self.LAST_PUSH)
        self.done = True
        if self.spawn is not None:
            center = (round(self.center[0]), round(self.center[1]))
            if self.hit_frames:
                self.spawn(Spark([self._sized(f, 1.5) for f in self.hit_frames], center))
            self.spawn(Explosion(center, size=max(64, size * 2)))

    def _explode(self, center):
        self.done = True
        if self.spawn is not None and self.hit_frames:
            self.spawn(Spark(self.hit_frames, center))


class Beam(Effect):
    """A Kamehameha-style beam growing from the hands to its full reach. It
    goes through the fighters in its way: each one it crosses takes its
    damage a little at a time (PULSES hits, one every PULSE_TICKS) for as
    long as it stays in the beam, so stepping out of it in time spares the
    rest. The beam lasts until everyone it caught has taken every pulse.

    Against another beam (clash_with): both stop where they met, head
    against head, and push on until each one's time is over; neither goes
    through. The one left goes on growing, for what is left of its time."""

    PULSES = 5
    PULSE_TICKS = 8
    # Each pulse pushes the fighter back along the beam a little, the last
    # one hard (they are thrown out of it)
    PULSE_PUSH = 0.35
    LAST_PUSH = 2.0

    def __init__(self, pieces, origin, direction, speed, max_range, damage, on_hit, hold_ticks, orient):
        super().__init__()
        self.pieces = pieces  # {"start", "bodies", "heads", "impacts"}, facing right
        self.origin = origin
        self.direction_name = direction
        self.direction = DIRECTION_VECTORS[direction]
        self.speed = speed
        self.max_range = max_range
        self.damage = damage
        self.on_hit = on_hit
        self.hold_ticks = hold_ticks
        self.orient = orient
        self.length = 0
        # Whether it caught anyone; whether its head is on someone now (the
        # impact frames are drawn); whether it reached its full length
        self.hit = False
        self.head_on_target = False
        self.stopped = False
        # Who it caught: {fighter: [pulses dealt, ticks until the next]}
        self.caught = {}
        # (radius, damage, spawn) of the dome it bursts into where it lands
        # (see build_effect), or None; and whether it burst yet
        self.dome = None
        self.dome_burst = False
        # The beam it is locked against (a beam struggle), or None; and
        # whether it was ever (its time then runs on, even growing again)
        self.clashing = None
        self.struggled = False
        self._composed = None
        self._compose()

    def _compose(self):
        """Build the beam's picture; only when what it shows changed (it
        grows a few pixels a frame, and its head animates every few ticks):
        drawing, scaling and turning it is the costly part."""
        frame = self.frame_number()
        impact = self.head_on_target and bool(self.pieces.get("impacts"))
        state = (int(self.length), impact, frame)
        if state == self._composed:
            return
        self._composed = state
        starts = self.pieces.get("starts")
        start = starts[frame % len(starts)] if starts else self.pieces.get("start")
        heads = self.pieces["impacts"] if impact else self.pieces["heads"]
        head = heads[frame % len(heads)]
        bodies = self.pieces["bodies"]
        body = bodies[frame % len(bodies)]
        start_width = start.get_width() if start is not None else 0
        height = max(head.get_height(), body.get_height(), start.get_height() if start else 0)
        length = max(int(self.length), head.get_width() + start_width + 1)
        body_width = max(1, length - head.get_width() - start_width)
        image = pygame.Surface((length, height), pygame.SRCALPHA)
        x = 0
        if start is not None:
            image.blit(start, (0, (height - start.get_height()) // 2))
            x = start_width
        body_y = (height - body.get_height()) // 2
        if self.pieces.get("tile"):
            # A body drawn with its own detail (bolts of energy): repeated
            # along the beam, not stretched into streaks
            image.set_clip(pygame.Rect(x, 0, body_width, height))
            for tile_x in range(x, x + body_width, max(1, body.get_width())):
                image.blit(body, (tile_x, body_y))
            image.set_clip(None)
        else:
            image.blit(pygame.transform.scale(body, (body_width, body.get_height())), (x, body_y))
        image.blit(head, (x + body_width, (height - head.get_height()) // 2))
        self.image = self.orient(image, self.direction_name)
        # Anchor the beam's tail on the hands
        ox, oy = self.origin
        dx, dy = self.direction
        if dx > 0:
            self.rect = self.image.get_rect(midleft=(ox, oy))
        elif dx < 0:
            self.rect = self.image.get_rect(midright=(ox, oy))
        elif dy > 0:
            self.rect = self.image.get_rect(midtop=(ox, oy))
        else:
            self.rect = self.image.get_rect(midbottom=(ox, oy))

    def _head_width(self):
        return self.pieces["heads"][0].get_width()

    def _along(self, target):
        """How far along the beam target's middle is."""
        cx, cy = target.rect.center
        return (cx - self.origin[0]) * self.direction[0] + (cy - self.origin[1]) * self.direction[1]

    def clash_with(self, other):
        """Locked against another beam where they met: no further. It
        lasts as long as it would have: the time it had left to grow on to
        its full reach, then its hold."""
        if not self.struggled and self.speed > 0:
            self.hold_ticks += max(0.0, self.max_range - self.length) / self.speed
        self.clashing = other
        self.struggled = True

    def update_effect(self, targets):
        ticks = timing.ticks()
        self.tick()
        if self.clashing is not None and self.clashing.done:
            # The other one is over: on it goes
            self.clashing = None
            self.stopped = self.length >= self.max_range
        if not self.stopped and self.clashing is None:
            self.length = min(self.max_range, self.length + self.speed * ticks)
            self.stopped = self.length >= self.max_range
        self._compose()
        inside = [target for target in self._alive(targets) if effect_touches(self, target)]
        # (head against head in a struggle: its impact frames)
        self.head_on_target = self.clashing is not None or \
            any(self._along(target) >= self.length - self._head_width() for target in inside)
        for target in inside:
            state = self.caught.get(target)
            if state is None:
                # Just caught: the first pulse lands at once
                state = self.caught[target] = [0, 0]
                self.hit = True
            if state[0] >= self.PULSES:
                continue
            state[1] -= ticks
            if state[1] <= 0:
                state[0] += 1
                state[1] += self.PULSE_TICKS
                if self.on_hit is not None:
                    last = state[0] >= self.PULSES
                    self.on_hit(target, self.damage / self.PULSES, self.origin,
                                self.LAST_PUSH if last else self.PULSE_PUSH)
        self._compose()  # the impact head, if it just reached someone
        self._burst_dome(inside)
        if not self.stopped and not self.struggled:
            return
        self.hold_ticks -= ticks
        # It stays until its hold is over and everyone still in it has taken
        # every pulse
        burning = any(self.caught[target][0] < self.PULSES for target in inside)
        if self.hold_ticks <= 0 and not burning:
            self.done = True


    def _burst_dome(self, inside):
        """The dome bursting out where the beam lands: on the first one it
        caught, else at its head once it is fully out (not in a struggle)."""
        if self.dome is None or self.dome_burst or self.clashing is not None:
            return
        if inside:
            where = tuple(inside[0].rect.center)
        elif self.stopped and not self.struggled:
            where = (self.origin[0] + self.direction[0] * self.length,
                     self.origin[1] + self.direction[1] * self.length)
        else:
            return
        radius, damage, spawn = self.dome
        if spawn is None:
            return
        self.dome_burst = True
        spawn(HeatDome(where, radius, damage, self.on_hit, spawn=spawn))


class Burst(Effect):
    """A shockwave growing around the caster, hitting (once each) everyone
    close whom its drawn pixels touch as it grows. Vegito's sword has empty
    rings (it is drawn in his pose): there the pose must touch."""

    def __init__(self, frames, center, radius, damage, on_hit, caster):
        super().__init__()
        self.frames = frames
        self.center = center
        self.radius = radius
        self.damage = damage
        self.on_hit = on_hit
        self.caster = caster
        # Drawn as wide as it reaches: what it touches is what it hits
        widest = max(frame.get_bounding_rect().width for frame in frames)
        self.scale = 2 * radius / widest if widest else 1
        self.drawn_in_pose = not any(frame.get_bounding_rect().width for frame in frames)
        self.struck = []
        self.image = frames[0]
        self.rect = self.image.get_rect(center=center)

    def update_effect(self, targets):
        self.tick()
        index = self.frame_number()
        if index >= len(self.frames):
            self.done = True
            return
        frame = self.frames[index]
        self.image = pygame.transform.scale(
            frame, (max(1, round(frame.get_width() * self.scale)), max(1, round(frame.get_height() * self.scale))))
        self.rect = self.image.get_rect(center=self.center)
        for target in self._alive(targets):
            if target not in self.struck and self._reaches(target):
                self.struck.append(target)
                if self.on_hit is not None:
                    self.on_hit(target, self.damage, self.center, 4.0)

    def _reaches(self, target):
        if not self.drawn_in_pose:
            return effect_touches(self, target)
        action = self.caster.action
        return action is not None and action["name"] == "special" and \
            touches(self.caster.image, drawn_rect(self.caster), target.image, drawn_rect(target))



def _rotate(image, direction):
    if direction == "Right":
        return image
    if direction == "Left":
        return pygame.transform.flip(image, True, False)
    return pygame.transform.rotate(image, 90 if direction == "Up" else -90)


def _region(image, x, width):
    """A vertical slice of a colour-keyed frame, still colour-keyed."""
    key = image.get_colorkey()
    piece = pygame.Surface((width, image.get_height()))
    if key is not None:
        piece.fill(key)
    piece.blit(image, (0, 0), (x, 0, width, image.get_height()))
    if key is not None:
        piece.set_colorkey(key)
    return piece


def beam_pieces(sprites):
    """Start, body, head (and impact head) of a beam, facing right."""
    cached = getattr(sprites, "_beam_pieces", None)
    if cached is not None:
        return cached
    data = sprites.data["beam"]
    if "full" in data:
        # Whole beams on the sheet: cut them into tail, body and head
        tail, head = data["tail"], data["head"]
        starts, bodies, heads = [], [], []
        for frame in [sprites.cut(box) for box in data["full"]]:
            width = frame.get_width()
            starts.append(_region(frame, 0, tail))
            bodies.append(_region(frame, tail, max(1, width - tail - head)))
            heads.append(_region(frame, width - head, head))
        pieces = {"start": starts[0], "bodies": bodies, "heads": heads, "impacts": None}
    else:
        flip = data.get("points_left", False)
        pieces = {
            "start": sprites.cut(data["start"], flip) if "start" in data else None,
            # One start or body, or several (animated)
            "starts": [sprites.cut(box, flip) for box in data.get("starts", [])] or None,
            "bodies": [sprites.cut(box, flip) for box in data.get("bodies", [data.get("body")])],
            "heads": [sprites.cut(box, flip) for box in data["head"]],
            "impacts": [sprites.cut(box, flip) for box in data.get("impact", [])] or None,
            # Bodies repeated along the beam instead of stretched
            "tile": data.get("tile", False),
        }
    sprites._beam_pieces = pieces
    return pieces


def build_effect(technique, sprites, caster, direction, damage, on_hit, spawn, origin=None, power=None):
    """The effect of a technique leaving caster's hands towards direction.

    power (0 to 1): how much a chargeable technique was charged; it sets
    the size (and a beam's reach). None: not charged.
    """
    if sprites is None:
        return None
    stats = technique.stats
    kind = technique.kind
    scale = 1.0 if power is None else charge_scale(power)
    scale *= sprites.data.get("scale", 1.0)  # e.g. a bigger SSJ3 Kamehameha
    scale *= getattr(technique, "effect_scale", 1.0)  # a signature technique
    if origin is None:
        if getattr(technique, "above", False):
            # Held up over the head (a Spirit Bomb): it leaves from there
            frames = sprites.cuts("projectile")
            size = frames[0].get_height() * scale if frames else 0
            origin = above_head(caster, size)
        else:
            origin = tuple(caster.rect.center) if kind in ("burst", "explode") else chest_origin(caster, direction)
    origin = (float(origin[0]), float(origin[1]))
    if kind in ("projectile", "ball"):
        frames = [scale_frame(sprites.oriented(image, direction), scale) for image in sprites.cuts("projectile")]
        if not frames:
            return None
        # A charged ball already grew in the hands
        grow = [scale_frame(f, scale) for f in sprites.cuts("grow")] if power is None else ()
        effect = Projectile(frames, [scale_frame(f, scale) for f in sprites.cuts("hit")], origin,
                            direction, stats["speed"], stats["range"], damage, on_hit,
                            grow_frames=grow, spawn=spawn, burn=kind == "ball")
    elif kind == "beam":
        pieces = beam_pieces(sprites)
        if scale != 1.0:
            pieces = {
                "start": scale_frame(pieces["start"], scale) if pieces["start"] is not None else None,
                "starts": [scale_frame(piece, scale) for piece in pieces["starts"]] if pieces.get("starts") else None,
                "bodies": [scale_frame(piece, scale) for piece in pieces["bodies"]],
                "heads": [scale_frame(piece, scale) for piece in pieces["heads"]],
                "impacts": [scale_frame(piece, scale) for piece in pieces["impacts"]] if pieces["impacts"] else None,
                "tile": pieces.get("tile", False),
            }
        reach = stats["range"] * (1.0 if power is None else 0.6 + 0.4 * power)
        effect = Beam(pieces, origin, direction, stats["speed"], reach,
                      damage, on_hit, stats["hold_ticks"], _rotate)
        dome = getattr(technique, "dome", None)
        if dome:
            # (wider the more it was charged, like its reach)
            effect.dome = (dome["radius"] * (1.0 if power is None else 0.6 + 0.4 * power),
                           damage * dome.get("damage", 0.5), spawn)
    elif kind == "burst":
        frames = sprites.cuts("rings")
        if not frames:
            return None
        effect = Burst(frames, origin, stats["radius"], damage, on_hit, caster)
    elif kind == "explode":
        # A self-destruction: the more charged, the wider (and see
        # CombatSystem._release_by: the caster is left on 1 HP)
        radius = stats["radius"] * (1.0 if power is None else 0.55 + 0.45 * power)
        effect = FinalExplosion(origin, radius, damage, on_hit, spawn=spawn)
    else:
        return None
    effect.origin_point = origin
    # What it is when it meets another one (see CombatSystem._clash)
    effect.kind = kind
    return effect


def effect_origin(effect, caster, direction):
    return [round(value, 2) for value in effect.origin_point]
