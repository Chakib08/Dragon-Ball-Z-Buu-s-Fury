"""Training Mode: the player against a sparring partner that never goes
down. The partner stands still and takes the hits until the "Fight back"
button (or B) is pressed; pressed again, it goes back to standing still.

Nobody is knocked out: a hit that would beat a fighter fills its health
up again instead (character.Character.take_damage, undying), so the
fight never ends; Esc leaves it.
"""

import pygame

import sfx

TOGGLE_KEY = pygame.K_b


def prepare(player, partners):
    """Set the fighters up for training: nobody can be beaten, and the
    partners start standing still."""
    player.undying = True
    for partner in partners:
        partner.undying = True
        set_passive(partner, True)


def set_passive(npc, passive):
    """passive: it stands still and takes the hits (npc_ai skips it)."""
    npc.passive = passive
    if passive:
        npc.target = None
        npc.combat_engaged = False
        if getattr(npc, "blocking", False):
            npc.stop_block()


class TrainingPanel:
    """The button at the top of the screen that makes the partners fight
    back or stand still."""

    def __init__(self, resolution, partners):
        self.partners = list(partners)
        self.fighting = False
        self.rect = None
        self.resize(resolution)

    def resize(self, resolution):
        self.resolution = resolution
        width, height = resolution
        self.font = pygame.font.Font(None, max(22, int(height * 0.045)))
        self.hint_font = pygame.font.Font(None, max(18, int(height * 0.032)))
        self.rect = pygame.Rect(0, 0, max(200, int(width * 0.2)), self.font.get_linesize() + 16)
        self.rect.midtop = (width / 2, max(8, int(height * 0.1)))

    def toggle(self):
        self.fighting = not self.fighting
        for partner in self.partners:
            set_passive(partner, not self.fighting)
        sfx.play("powerup" if self.fighting else "block")

    def process(self, events):
        """Toggle on a tap or click on the button, or on B. Returns the
        events left for the fight (a tap on the button is not a punch)."""
        left = []
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == TOGGLE_KEY:
                self.toggle()
                continue
            if event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.FINGERDOWN, pygame.FINGERUP):
                position = self._position(event)
                if position is not None and self.rect.collidepoint(position):
                    if event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
                        self.toggle()
                    continue
            left.append(event)
        return left

    def _position(self, event):
        if event.type in (pygame.FINGERDOWN, pygame.FINGERUP):
            return event.x * self.resolution[0], event.y * self.resolution[1]
        if getattr(event, "touch", False):
            return None  # the mouse copy of a touch
        return getattr(event, "pos", None)

    def draw(self, screen):
        label = "Fight back: ON" if self.fighting else "Fight back: OFF"
        fill = (150, 45, 40) if self.fighting else (40, 70, 120)
        pygame.draw.rect(screen, fill, self.rect, border_radius=10)
        pygame.draw.rect(screen, (245, 245, 245), self.rect, 2, border_radius=10)
        text = self.font.render(label, True, (255, 255, 255))
        screen.blit(text, text.get_rect(center=self.rect.center))
        hint = self.hint_font.render("Training  -  B: fight back   Esc: leave", True, (255, 240, 180))
        where = hint.get_rect(midtop=(self.rect.centerx, self.rect.bottom + 6))
        backing = pygame.Surface(where.inflate(16, 6).size, pygame.SRCALPHA)
        backing.fill((10, 12, 25, 170))
        screen.blit(backing, where.inflate(16, 6))
        screen.blit(hint, where)
