"""Whether two things really touch on screen: their drawn pixels overlap
(transparent pixels do not count). Hits only land on contact: a punch or a
kick when its extended frame reaches the target's body, a blast or a beam
when it reaches it (not just their rectangles, which have empty margins).
"""

import pygame

# Pixels of slack: a fist one or two pixels short of a body still lands
SLACK = 2

_masks = {}


def mask_of(image):
    """The image's mask (cached: frames are shared surfaces)."""
    key = id(image)
    cached = _masks.get(key)
    if cached is None or cached[0] is not image:
        if len(_masks) > 4096:
            _masks.clear()
        cached = _masks[key] = (image, pygame.mask.from_surface(image))
    return cached[1]


def drawn_rect(character, image=None):
    """Where character draws image (its current frame by default): frames
    of every size stand centred on the same feet (see image_offset)."""
    image = image or character.image
    rect = character.rect
    animator = getattr(character, "animator", None)
    dx, dy = animator.anchor_shift(image) if animator is not None else (0, 0)
    return pygame.Rect(rect.x + (rect.width - image.get_width()) // 2 + dx, rect.bottom - image.get_height() + dy,
                       image.get_width(), image.get_height())


def touches(image_a, rect_a, image_b, rect_b, slack=SLACK):
    """Whether image_a drawn at rect_a and image_b at rect_b overlap (or
    come within slack pixels)."""
    if not rect_a.inflate(slack * 2, slack * 2).colliderect(rect_b):
        return False
    mask_a, mask_b = mask_of(image_a), mask_of(image_b)
    for dx, dy in ((0, 0), (slack, 0), (-slack, 0), (0, slack), (0, -slack)):
        if mask_a.overlap(mask_b, (rect_b.x - rect_a.x + dx, rect_b.y - rect_a.y + dy)) is not None:
            return True
    return False


def character_touches(attacker, target, image=None, bodies=True, lunge=0):
    """Whether attacker, showing image (its current frame by default),
    touches target as drawn. With bodies, bodies pressed against each other
    count too (fighters cannot overlap, and a short punch must still land).
    Without, only the drawn pixels count. lunge: pixels the attacker may be
    short of (the target drifted a little while the fist was on its way)."""
    if bodies and attacker.body.inflate(4, 4).colliderect(target.body):
        return True
    image = image or attacker.image
    start, theirs = drawn_rect(attacker, image), drawn_rect(target)
    dx, dy = {"Right": (1, 0), "Left": (-1, 0), "Up": (0, -1), "Down": (0, 1)}.get(attacker.facing, (0, 0))
    return any(touches(image, start.move(dx * step, dy * step), target.image, theirs)
               for step in range(0, lunge + 1, 2))


_reaches = {}


def reach_of(image, facing):
    """How far what is drawn on image sticks out towards facing, from the
    image's middle (its feet, seen from above or below)."""
    key = id(image)
    cached = _reaches.get(key)
    if cached is None or cached[0] is not image:
        if len(_reaches) > 4096:
            _reaches.clear()
        cached = _reaches[key] = (image, image.get_bounding_rect())
    drawn = cached[1]
    if facing == "Right":
        return drawn.right - image.get_width() / 2
    if facing == "Left":
        return image.get_width() / 2 - drawn.left
    return image.get_height() - drawn.top if facing == "Up" else drawn.bottom


def most_reaching(frames, facing):
    """The frame of a move that reaches out the most towards facing. By what
    is drawn: most sheets' frames are all the same size."""
    return max(frames, key=lambda frame: reach_of(frame, facing))


def reaching_frame(character):
    """The frame of its next punch that reaches out the most (to tell if a
    strike from here would land)."""
    moves = character.attack_moves(character.facing)
    if not moves:
        return character.image
    return most_reaching(moves[character.attack_move_index % len(moves)], character.facing)


def effect_touches(effect, target):
    """Whether a technique's effect (a sprite with image and rect) touches
    target as drawn."""
    return touches(effect.image, effect.rect, target.image, drawn_rect(target))
