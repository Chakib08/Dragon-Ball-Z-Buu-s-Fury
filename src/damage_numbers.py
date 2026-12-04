"""Small red damage digits that rise quickly over an enemy the player hit
(only the player's own hits: never an ally's)."""
import pygame

from utils import timing


class DamageNumbers:
    COLOR = (255, 45, 45)
    OUTLINE_COLOR = (40, 0, 0)
    FONT_SIZE = 26
    # In 60 FPS frames: under half a second
    LIFE_TICKS = 24

    def __init__(self):
        self.font = pygame.font.Font(None, self.FONT_SIZE)
        # [damage, rect of the sprite that was hit (map pixels), age]
        self.numbers = []
        self._images = {}

    def add(self, target, damage):
        """The player's hit took damage health from target."""
        if damage > 0:
            self.numbers.append([max(1, round(damage)), pygame.Rect(target.rect), 0.0])

    def tick(self):
        """One frame: the numbers age, and the old ones go."""
        for number in self.numbers:
            number[2] += timing.ticks()
        self.numbers = [number for number in self.numbers if number[2] < self.LIFE_TICKS]

    def clear(self):
        self.numbers.clear()

    def _image(self, damage):
        image = self._images.get(damage)
        if image is None:
            text = str(damage)
            outline = self.font.render(text, False, self.OUTLINE_COLOR)
            image = pygame.Surface((outline.get_width() + 2, outline.get_height() + 2), pygame.SRCALPHA)
            for offset in ((0, 1), (2, 1), (1, 0), (1, 2)):
                image.blit(outline, offset)
            image.blit(self.font.render(text, False, self.COLOR), (1, 1))
            self._images[damage] = image
        return image

    def draw(self, screen, to_screen_rect):
        """Each number climbs from the bottom of its sprite to the top."""
        for damage, rect, age in self.numbers:
            on_screen = pygame.Rect(to_screen_rect(rect))
            y = on_screen.bottom - on_screen.height * age / self.LIFE_TICKS
            image = self._image(damage)
            screen.blit(image, image.get_rect(center=(on_screen.centerx, round(y))))
