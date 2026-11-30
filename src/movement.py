import math

import pygame


def _feet_at(character, position):
    """The character's feet if it stood at position."""
    rect = character.rect.copy()
    rect.topleft = position  # rounded like Character.update rounds it
    feet = character.feet.copy()
    feet.midbottom = rect.midbottom
    return feet


def _body_at(character, position):
    """The character's body (see Character.body) if it stood at position."""
    rect = character.rect.copy()
    rect.topleft = position  # rounded like Character.update rounds it
    body = pygame.Rect(0, 0, character.body_width, character.body_depth)
    body.midbottom = rect.midbottom
    return body


def solid_bodies(characters, moving=None):
    """Bodies the moving character bumps into: the others still standing
    (a knocked-out character lies on the ground and can be walked over)."""
    return [c.body for c in characters if c is not moving and c.hp > 0]


def _body_overlap(body, bodies):
    """How far body is inside the others. Measured from the centres, so it
    keeps growing as two bodies get closer, even once a narrow body is all
    inside a wide one (an area would stop growing, and let it slip through)."""
    total = 0
    for other in bodies:
        overlap_x = (body.width + other.width) / 2 - abs(body.centerx - other.centerx)
        overlap_y = (body.height + other.height) / 2 - abs(body.centery - other.centery)
        if overlap_x > 0 and overlap_y > 0:
            total += overlap_x * overlap_y
    return total


def _overlap_area(rect, obstacles):
    """Total area of rect covered by the obstacles.

    collidelistall finds the few touching obstacles in C, instead of
    measuring every wall of the map in Python.
    """
    total = 0
    for index in rect.collidelistall(obstacles):
        overlap = rect.clip(obstacles[index])
        total += overlap.width * overlap.height
    return total


# A longer move is checked in steps this long (a slow device, a strong push):
# it cannot jump over a thin wall
MAX_STEP = 4


def resolve_movement_collisions(character, obstacles, bodies=()):
    """Undo the part of the last move (along x, then y) that pushed the
    character's feet into obstacles (walls) or its body into other bodies
    (characters). Moving out of an overlap is always allowed, so nobody
    gets stuck in a wall or in someone else. Walls come first: squeezed
    between fighters, nobody is let into a wall to make room."""
    def overlap(position):
        walls = _overlap_area(_feet_at(character, position), obstacles)
        return walls, _body_overlap(_body_at(character, position), bodies) if bodies else 0

    x, y = character.old_position
    target_x, target_y = character.position
    steps = max(1, math.ceil(max(abs(target_x - x), abs(target_y - y)) / MAX_STEP))
    step_x, step_y = (target_x - x) / steps, (target_y - y) / steps
    current = overlap((x, y))
    for step in range(steps):
        # (the last one lands exactly where it was going)
        to_x = target_x if steps == 1 else x + step_x
        to_y = target_y if steps == 1 else y + step_y
        there = overlap((to_x, y))
        if there <= current:
            x, current = to_x, there
        there = overlap((x, to_y))
        if there <= current:
            y, current = to_y, there

    character.position = [x, y]
    character.update()
    character.save_location()


# How far a character found in a wall looks for free ground
RESCUE_DISTANCE = 64
_RESCUE_OFFSETS = sorted(((dx, dy) for dx in range(-RESCUE_DISTANCE, RESCUE_DISTANCE + 1, 4)
                          for dy in range(-RESCUE_DISTANCE, RESCUE_DISTANCE + 1, 4)),
                         key=lambda offset: offset[0] ** 2 + offset[1] ** 2)


def free_from_walls(character, obstacles, bodies=()):
    """Put a character standing in a wall (placed there, or grown bigger by a
    fusion) on the nearest free ground, with nobody on it if possible.
    Returns True if it was moved."""
    if character.feet.collidelist(obstacles) == -1:
        return False
    x, y = character.position
    crowded = None
    for dx, dy in _RESCUE_OFFSETS:
        spot = [x + dx, y + dy]
        if _feet_at(character, spot).collidelist(obstacles) != -1:
            continue
        if _body_at(character, spot).collidelist(list(bodies)) == -1:
            break
        crowded = crowded or spot
    else:
        spot = crowded
    if spot is None:
        return False  # walls all around: where it is
    character.position = spot
    character.update()
    character.save_location()
    return True
