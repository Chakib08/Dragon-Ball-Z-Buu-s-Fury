"""What stands on a map's ground (trees, houses, rocks) drawn over whoever
stands behind it.

tools/png_to_map.py cuts those things out of a map's picture into
<map>_over.png, with an "overhead" object (a rectangle) for each piece in
the .tmx. Each piece becomes a sprite of the map's group: like the
characters, it is drawn in the order of its bottom (CharacterGroup), so it
covers a character whose feet are higher than its base, and a character in
front of it covers it.
"""

import os

import pygame


class Overhead(pygame.sprite.Sprite):
    """A piece of the map drawn among the characters."""

    def __init__(self, image, rect):
        super().__init__()
        self.image = image
        self.rect = pygame.Rect(rect)


def overlay_path(tmx_data):
    """<map>_over.png next to the .tmx, or None."""
    filename = getattr(tmx_data, "filename", None)
    if not filename:
        return None
    path = os.path.splitext(filename)[0] + "_over.png"
    return path if os.path.exists(path) else None


def pieces(tmx_data):
    """The map's overhead sprites ([] for a map without any)."""
    rects = [pygame.Rect(obj.x, obj.y, obj.width, obj.height)
             for obj in tmx_data.objects if obj.type == "overhead"]
    path = overlay_path(tmx_data) if rects else None
    if path is None:
        return []
    try:
        overlay = pygame.image.load(path)
        if pygame.display.get_surface() is not None:
            overlay = overlay.convert_alpha()
    except (pygame.error, OSError):
        return []
    bounds = overlay.get_rect()
    sprites = []
    for rect in rects:
        rect = rect.clip(bounds)
        if rect.width and rect.height:
            sprites.append(Overhead(overlay.subsurface(rect), rect))
    return sprites
