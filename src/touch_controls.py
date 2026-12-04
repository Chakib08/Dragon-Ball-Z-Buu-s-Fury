import math
import os

import pygame

from utils.config import Config


def grayscale(surface):
    """A gray copy of surface (its alpha kept). pygame.transform.grayscale
    only came with pygame 2.1.4: the Android app runs pygame 2.1.0."""
    if hasattr(pygame.transform, "grayscale"):
        return pygame.transform.grayscale(surface)
    gray = surface.copy()
    gray.lock()
    try:
        for y in range(gray.get_height()):
            for x in range(gray.get_width()):
                r, g, b, a = gray.get_at((x, y))
                if a:
                    level = (r * 299 + g * 587 + b * 114) // 1000
                    gray.set_at((x, y), (level, level, level, a))
    finally:
        gray.unlock()
    return gray


class TouchControls:
    """On-screen controls: an analog stick (bottom left) and same-size action
    buttons arranged around the bottom-right corner."""

    # Buttons that fire once per press (block is held instead)
    ACTIONS = ("attack", "special", "super", "tech_prev", "tech_next", "form_prev", "form_next")
    # Small arrows on top of the ki button: choose the technique it uses
    ARROWS = ("tech_prev", "tech_next", "form_prev", "form_next")
    # Which button each pair of arrows sits on
    ARROW_BUTTONS = {"tech": "special", "form": "super"}
    ARROW_RADIUS = 0.27
    # Text labels; attack and block show a sword and a shield instead
    LABELS = {"special": "KI", "super": "SSJ"}
    ICONS = ("attack", "block")
    # Artwork for some buttons (Graphics/buttons); the others are drawn
    IMAGES = {
        "attack": "dbz_auto.png",
        "block": "dbz_gard.png",
        "super": "dbz_transform.png",
        "special": "dbz_blast.png",
    }
    # Every button has this radius, as a share of the button size
    BUTTON_RADIUS = 0.62

    # Stick travel (0 to 1) below which it does nothing, and above which the
    # character runs instead of walking
    DEAD_ZONE = 0.2
    RUN_THRESHOLD = 0.85

    def __init__(self, screen_size):
        self.pointers = {}
        self.pressed_actions = set()
        self.stick_pointer = None
        self.resize(screen_size)

    def resize(self, screen_size):
        """Place and draw the controls for this screen size. Touches in
        progress are dropped: their fingers are no longer on the same
        controls."""
        self.screen_size = screen_size
        shortest = min(screen_size)
        self.button_size = max(60, min(150, int(shortest * 0.14)))
        self.buttons = self._make_buttons()
        self.arrows = self._make_arrows()

        size = self.button_size
        self.stick_radius = size * 1.25
        self.stick_center = (size * 2.0, screen_size[1] - size * 2.0)
        # A touch this close to the stick grabs it, so it is easy to find
        self.stick_grab_radius = self.stick_radius * 1.6
        self.clear()
        self.font = pygame.font.Font(None, max(30, int(size * 0.6)))
        self.small_font = pygame.font.Font(None, max(22, int(size * 0.4)))
        self._button_art = {}
        self.button_surfaces = {
            control: (
                self._make_button_surface(control, False),
                self._make_button_surface(control, True),
            )
            for control in self.buttons
        }
        self.arrow_surfaces = {
            name: (self._make_arrow_surface(name, False), self._make_arrow_surface(name, True))
            for name in self.ARROWS
        }
        self.label_font = pygame.font.Font(None, max(18, int(size * 0.3)))
        self._label_cache = {}
        self.stick_base = self._make_stick_base()
        self.stick_knob = self._make_stick_knob()

    def _make_buttons(self):
        width, height = self.screen_size
        size = self.button_size
        # A 2 x 2 grid in the corner, attack where the thumb rests:
        #     super    special
        #     block    attack
        radius = size * self.BUTTON_RADIUS
        pitch = radius * 2 + size * 0.2
        right = width - size * 0.3 - radius
        bottom = height - size * 0.3 - radius
        return {
            "super": (right - pitch, bottom - pitch),
            "special": (right, bottom - pitch),
            "block": (right - pitch, bottom),
            "attack": (right, bottom),
        }

    def _make_arrows(self):
        """Left / right of the top of the ki button (techniques) and of the
        transform button (Super Saiyan level)."""
        radius = self.button_size * self.BUTTON_RADIUS
        arrow = self.button_size * self.ARROW_RADIUS
        arrows = {}
        for prefix, button in self.ARROW_BUTTONS.items():
            x, y = self.buttons[button]
            top = y - radius - arrow * 0.9
            arrows[f"{prefix}_prev"] = (x - radius * 0.6, top)
            arrows[f"{prefix}_next"] = (x + radius * 0.6, top)
        return arrows

    def radius(self, control):
        if control in self.ARROWS:
            return self.button_size * self.ARROW_RADIUS
        return self.button_size * self.BUTTON_RADIUS

    # ---- State ------------------------------------------------------------------
    @property
    def stick_vector(self):
        """Stick deflection, each axis from -1 to 1 (0, 0 inside the dead zone)."""
        if self.stick_pointer is None:
            return 0.0, 0.0
        dx = (self.stick_position[0] - self.stick_center[0]) / self.stick_radius
        dy = (self.stick_position[1] - self.stick_center[1]) / self.stick_radius
        if math.hypot(dx, dy) < self.DEAD_ZONE:
            return 0.0, 0.0
        return dx, dy

    @property
    def stick_strength(self):
        return min(1.0, math.hypot(*self.stick_vector))

    @property
    def running(self):
        return self.stick_strength >= self.RUN_THRESHOLD

    @property
    def attacking(self):
        return "attack" in self.pointers.values()

    @property
    def special_held(self):
        return "special" in self.pointers.values()

    @property
    def blocking(self):
        return "block" in self.pointers.values()

    # Set by the game while a controller is used (touching shows them again)
    hidden = False

    def clear(self):
        self.pointers.clear()
        self.pressed_actions.clear()
        self.stick_pointer = None
        self.stick_position = self.stick_center

    # ---- Drawing helpers ------------------------------------------------------------
    # The attack button is the talk button (set by the game, next to someone)
    talking = False
    # Buttons that do nothing now (a town of the story): grayed out
    disabled = frozenset()

    def _grayed(self, surface):
        """A button's look while it does nothing: gray and faded."""
        key = ("gray", id(surface))
        gray = self._label_cache.get(key)
        if gray is None:
            gray = grayscale(surface)
            gray.fill((150, 150, 150, 150), special_flags=pygame.BLEND_RGBA_MULT)
            self._label_cache[key] = (gray, surface)  # (the source kept alive: its id stays its own)
            return gray
        return gray[0]

    def _talk_surface(self, pressed):
        """The attack button while it talks: a speech bubble."""
        radius = int(self.radius("attack"))
        key = ("talk", radius, pressed)
        if key not in self._label_cache:
            side = radius * 2
            surface = pygame.Surface((side, side), pygame.SRCALPHA)
            pygame.draw.circle(surface, (170, 120, 20, 255) if pressed else (40, 110, 70, 235), (radius, radius), radius)
            pygame.draw.circle(surface, (255, 215, 90), (radius, radius), radius, max(2, radius // 14))
            bubble = pygame.Rect(0, 0, round(radius * 1.15), round(radius * 0.72))
            bubble.center = (radius, round(radius * 0.78))
            pygame.draw.polygon(surface, (250, 250, 250),
                                [(bubble.left + bubble.width * 0.22, bubble.bottom - 2),
                                 (bubble.left + bubble.width * 0.5, bubble.bottom - 2),
                                 (bubble.left + bubble.width * 0.2, bubble.bottom + radius * 0.26)])
            pygame.draw.rect(surface, (250, 250, 250), bubble, border_radius=round(radius * 0.25))
            for index in (-1, 0, 1):
                pygame.draw.circle(surface, (40, 60, 60), (bubble.centerx + index * round(radius * 0.3), bubble.centery),
                                   max(2, round(radius * 0.09)))
            text = self.label_font.render("TALK", True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=(radius, round(radius * 1.58))))
            self._label_cache[key] = surface
        return self._label_cache[key]

    def _make_button_surface(self, control, pressed):
        image = self._load_button_image(control, pressed)
        if image is not None:
            return image
        radius = int(self.radius(control))
        surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        color = (245, 180, 55, 200) if pressed else (25, 30, 45, 150)
        pygame.draw.circle(surface, color, (radius, radius), radius)
        pygame.draw.circle(surface, (245, 245, 245, 210), (radius, radius), radius, 3)

        if control == "attack":
            self._draw_sword(surface, radius)
        elif control == "block":
            self._draw_shield(surface, radius)
        else:
            label = self.LABELS[control]
            font = self.font if len(label) == 1 else self.small_font
            text = font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=(radius, radius)))
        return surface

    def _load_button_image(self, control, pressed):
        """The button's artwork cut to a circle, or None to draw it instead."""
        name = self.IMAGES.get(control)
        if name is None:
            return None
        path = os.path.join(Config.ROOT_DIR, "Graphics", "buttons", name)
        if not os.path.exists(path):
            return None
        diameter = int(self.radius(control)) * 2
        # Loaded and scaled once, shared by the normal and pressed looks
        art = self._button_art.get(control)
        if art is None:
            art = pygame.image.load(path)
            if pygame.display.get_surface() is not None:
                art = art.convert_alpha()
            art = self._button_art[control] = pygame.transform.smoothscale(art, (diameter, diameter))
        surface = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
        surface.blit(art, (0, 0))
        # Keep only the disc: some artwork has a square black background
        mask = pygame.Surface((diameter, diameter), pygame.SRCALPHA)
        pygame.draw.circle(mask, (255, 255, 255, 255), (diameter // 2, diameter // 2), diameter // 2)
        surface.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        if pressed:
            # Darker while held, so the press is visible
            surface.fill((170, 170, 170, 255), special_flags=pygame.BLEND_RGBA_MULT)
        return surface

    def _make_arrow_surface(self, name, pressed):
        radius = int(self.radius(name))
        surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        color = (245, 180, 55, 220) if pressed else (25, 30, 45, 190)
        pygame.draw.circle(surface, color, (radius, radius), radius)
        pygame.draw.circle(surface, (245, 245, 245, 220), (radius, radius), radius, 2)
        point = radius * 0.45
        side = -1 if name.endswith("_prev") else 1
        triangle = [(radius + side * point, radius), (radius - side * point * 0.7, radius - point),
                    (radius - side * point * 0.7, radius + point)]
        pygame.draw.polygon(surface, (255, 255, 255), triangle)
        return surface

    def _technique_label(self, text):
        label = self._label_cache.get(text)
        if label is None:
            rendered = self.label_font.render(text, True, (255, 230, 120))
            label = pygame.Surface((rendered.get_width() + 10, rendered.get_height() + 4), pygame.SRCALPHA)
            label.fill((15, 18, 30, 190))
            label.blit(rendered, (5, 2))
            self._label_cache[text] = label
        return label

    @staticmethod
    def _draw_sword(surface, radius):
        """A sword pointing up and to the right."""
        white, edge = (255, 255, 255), (40, 45, 60)
        unit = radius / 8.5

        def point(x, y):
            # x runs along the blade (towards the top right), y across it
            diagonal = 0.7071
            return (
                radius + (x + y) * diagonal * unit,
                radius + (-x + y) * diagonal * unit,
            )

        blade = [point(-2.5, -0.9), point(5.2, -0.9), point(6.6, 0), point(5.2, 0.9), point(-2.5, 0.9)]
        guard = [point(-2.5, -3), point(-1.6, -3), point(-1.6, 3), point(-2.5, 3)]
        grip = [point(-5.6, -0.6), point(-2.5, -0.6), point(-2.5, 0.6), point(-5.6, 0.6)]
        for shape in (blade, guard, grip):
            pygame.draw.polygon(surface, white, shape)
            pygame.draw.polygon(surface, edge, shape, max(1, int(unit / 2)))
        pygame.draw.circle(surface, white, point(-6.3, 0), max(2, int(unit * 1.1)))

    @staticmethod
    def _draw_shield(surface, radius):
        """A heater shield with a cross."""
        white, edge = (255, 255, 255), (40, 45, 60)
        unit = radius / 10
        cx = cy = radius

        def point(x, y):
            return (cx + x * unit, cy + y * unit)

        outline = [point(-5, -5.5), point(5, -5.5), point(5, 0), point(3.5, 3.6),
                   point(0, 6.2), point(-3.5, 3.6), point(-5, 0)]
        pygame.draw.polygon(surface, white, outline)
        pygame.draw.polygon(surface, edge, outline, max(1, int(unit / 2)))
        width = max(2, int(unit * 1.2))
        pygame.draw.line(surface, edge, point(0, -4.6), point(0, 4.8), width)
        pygame.draw.line(surface, edge, point(-4.1, -1.2), point(4.1, -1.2), width)

    def _make_stick_base(self):
        radius = int(self.stick_radius)
        surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(surface, (25, 30, 45, 110), (radius, radius), radius)
        pygame.draw.circle(surface, (245, 245, 245, 160), (radius, radius), radius, 3)
        # Inner ring: past it the character runs
        pygame.draw.circle(
            surface, (245, 245, 245, 70), (radius, radius), int(radius * self.RUN_THRESHOLD), 2
        )
        return surface

    def _make_stick_knob(self):
        radius = int(self.stick_radius * 0.45)
        surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(surface, (235, 235, 235, 190), (radius, radius), radius)
        pygame.draw.circle(surface, (255, 255, 255, 230), (radius, radius), radius, 3)
        return surface

    # ---- Input ------------------------------------------------------------------
    def _control_at(self, position):
        hidden = getattr(self, "_hidden_arrows", ())
        arrows = [(name, center) for name, center in self.arrows.items() if name not in hidden]
        for control, center in (*self.buttons.items(), *arrows):
            # Slightly larger than drawn: easier to hit with a thumb
            reach = self.radius(control) * 1.1
            if (position[0] - center[0]) ** 2 + (position[1] - center[1]) ** 2 <= reach ** 2:
                return control
        return None

    def _on_stick(self, position):
        return math.dist(position, self.stick_center) <= self.stick_grab_radius

    def _move_stick(self, position):
        # The knob follows the finger but stays inside the base
        dx = position[0] - self.stick_center[0]
        dy = position[1] - self.stick_center[1]
        distance = math.hypot(dx, dy)
        if distance > self.stick_radius:
            dx, dy = dx / distance * self.stick_radius, dy / distance * self.stick_radius
        self.stick_position = (self.stick_center[0] + dx, self.stick_center[1] + dy)

    def handle_event(self, event):
        pointer = position = None
        is_down = is_up = False

        if event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
            pointer = ("finger", event.finger_id)
            position = (event.x * self.screen_size[0], event.y * self.screen_size[1])
            is_down = event.type == pygame.FINGERDOWN
            is_up = event.type == pygame.FINGERUP
        elif getattr(event, "touch", False):
            return  # the mouse copy of a touch: the FINGER event is the one used
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP) and event.button == 1:
            pointer = ("mouse", 0)
            position = event.pos
            is_down = event.type == pygame.MOUSEBUTTONDOWN
            is_up = event.type == pygame.MOUSEBUTTONUP
        elif event.type == pygame.MOUSEMOTION and event.buttons[0]:
            pointer = ("mouse", 0)
            position = event.pos
        elif event.type in self.RELEASE_ALL_EVENTS:
            # The finger-up events of that moment may never come
            self.clear()
            return

        if pointer is None:
            return

        if is_up:
            self.pointers.pop(pointer, None)
            if pointer == self.stick_pointer:
                self.stick_pointer = None
                self.stick_position = self.stick_center
            return

        # The finger holding the stick keeps it wherever it goes
        if pointer == self.stick_pointer:
            self._move_stick(position)
            return
        if is_down and self.stick_pointer is None and self._on_stick(position):
            self.stick_pointer = pointer
            self._move_stick(position)
            return

        control = self._control_at(position)
        previous = self.pointers.get(pointer)
        if control is None:
            self.pointers.pop(pointer, None)
        else:
            self.pointers[pointer] = control
            if control in self.ACTIONS and control != previous:
                self.pressed_actions.add(control)

    # The window lost the focus, or the app went to the background (Android)
    RELEASE_ALL_EVENTS = tuple(
        getattr(pygame, name) for name in ("WINDOWFOCUSLOST", "APP_WILLENTERBACKGROUND", "APP_DIDENTERBACKGROUND")
        if hasattr(pygame, name)
    )

    def consume_action(self, action):
        if action in self.pressed_actions:
            self.pressed_actions.remove(action)
            return True
        return False

    def draw(self, screen, technique_name=None, level_name=None):
        """technique_name: shown between the arrows on top of the ki button;
        level_name: between those on the transform button (None: no arrows,
        e.g. a character with a single Super Saiyan level). Nothing is drawn
        while hidden (a game controller is in use)."""
        if self.hidden:
            self._hidden_arrows = ()
            return
        base = self.stick_base
        screen.blit(base, (self.stick_center[0] - base.get_width() / 2,
                           self.stick_center[1] - base.get_height() / 2))
        knob = self.stick_knob
        screen.blit(knob, (self.stick_position[0] - knob.get_width() / 2,
                           self.stick_position[1] - knob.get_height() / 2))
        for control, center in self.buttons.items():
            is_pressed = control in self.pointers.values()
            if control == "attack" and self.talking:
                surface = self._talk_surface(is_pressed)
            elif control in self.disabled:
                surface = self._grayed(self.button_surfaces[control][0])
            else:
                surface = self.button_surfaces[control][int(is_pressed)]
            screen.blit(surface, (center[0] - surface.get_width() / 2, center[1] - surface.get_height() / 2))
        hidden = []
        placed = []  # label rectangles already drawn
        for prefix, name in (("form", level_name), ("tech", technique_name)):
            if name is None:
                hidden += [f"{prefix}_prev", f"{prefix}_next"]
                continue
            for arrow in (f"{prefix}_prev", f"{prefix}_next"):
                center = self.arrows[arrow]
                surface = self.arrow_surfaces[arrow][int(arrow in self.pointers.values())]
                if arrow in self.disabled:
                    surface = self._grayed(self.arrow_surfaces[arrow][0])
                screen.blit(surface, (center[0] - surface.get_width() / 2, center[1] - surface.get_height() / 2))
            label = self._technique_label(name)
            x, _ = self.buttons[self.ARROW_BUTTONS[prefix]]
            top = self.arrows[f"{prefix}_prev"][1] - self.radius(arrow) - label.get_height() - 2
            # Centred on the button, but never past the screen's edge, and
            # one row higher if it would cover the other label
            left = min(max(4, x - label.get_width() / 2), self.screen_size[0] - label.get_width() - 4)
            rect = pygame.Rect(left, top, label.get_width(), label.get_height())
            while any(rect.colliderect(other) for other in placed):
                rect.y -= label.get_height() + 2
            placed.append(rect)
            screen.blit(label, rect.topleft)
        # Hidden arrows cannot be pressed
        self._hidden_arrows = tuple(hidden)
