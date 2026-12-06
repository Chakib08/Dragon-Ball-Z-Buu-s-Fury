"""What the story mode shows over the world: the dialogs with the portrait
of whoever speaks, the arc's title card, the objective, short messages, the
pocket, and the menu (quests, map, pocket, status), which is also the shops' counter."""

import pygame

import arenas
import portraits
import story
import story_world
from story_folk import icon
from taps import tap_position
from utils import timing

GOLD = (255, 205, 60)
INK = (16, 20, 38)
CONFIRM_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_t, pygame.K_a, pygame.K_j)
BACK_KEYS = (pygame.K_ESCAPE, pygame.K_AC_BACK)
MENU_KEYS = (pygame.K_TAB, pygame.K_i)


def wrap(text, font, width):
    rows, row = [], ""
    for word in text.split():
        candidate = f"{row} {word}".strip()
        if row and font.size(candidate)[0] > width:
            rows.append(row)
            row = word
        else:
            row = candidate
    return [*rows, row] if row else rows


def face(who):
    """The portrait of a person or a fighter (64 x 64), or None."""
    entry = story.data()["people"]["folk"].get(who)
    if entry is None:
        return portraits.portrait(who)
    key, x, y = entry["face"]
    sheet = portraits.sheet(key)
    if sheet is None:
        return None
    image = pygame.Surface((64, 64))
    image.blit(sheet, (0, 0), (x, y, 64, 64))
    if key == "bf":
        image.set_colorkey(sheet.get_at((0, 0))[:3])
    return image


def panel(screen, rect, border=GOLD, alpha=238, radius=12):
    shade = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(shade, (*INK, alpha), shade.get_rect(), border_radius=radius)
    screen.blit(shade, rect.topleft)
    pygame.draw.rect(screen, border, rect, 3, border_radius=radius)


class StoryDialog:
    """Lines said one after the other: the speaker's portrait, its name, and
    the line typed letter by letter. A key, a button or a tap shows the rest
    of the line, then the next one; Escape skips to the end."""

    LETTERS_PER_TICK = 1.1
    # A key still held from the fight must not skip the first line
    MIN_MS = 250

    def __init__(self, screen_size, lines, on_done=None):
        self.lines = [(str(who), str(text)) for who, text in lines]
        self.on_done = on_done
        self.index = 0
        self.letters = 0.0
        self.opened_ms = pygame.time.get_ticks()
        self._faces = {}
        self.resize(screen_size)

    def resize(self, screen_size):
        self.screen_size = screen_size
        width, height = screen_size
        box_height = max(130, min(230, round(height * 0.27)))
        box_width = min(width - 24, 1080)
        self.rect = pygame.Rect((width - box_width) // 2, height - box_height - 12, box_width, box_height)
        self.name_font = pygame.font.Font(None, max(24, round(box_height * 0.19)))
        self.text_font = pygame.font.Font(None, max(22, round(box_height * 0.18)))
        self.hint_font = pygame.font.Font(None, max(16, round(box_height * 0.11)))
        self.portrait_size = box_height - 28
        self._faces.clear()
        self._paged = None

    def _face(self, who):
        if who not in self._faces:
            image = face(who)
            size = self.portrait_size
            self._faces[who] = pygame.transform.scale(image, (size, size)) if image is not None else None
        return self._faces[who]

    @property
    def done(self):
        return self.index >= len(self.lines)

    def _pages(self):
        """The current line cut in boxfuls: a long one takes several."""
        if self._paged is None or self._paged[0] != self.index:
            width = self.rect.width - self.portrait_size - 64
            room = self.rect.height - self.name_font.get_height() - 34
            fits = max(1, room // (self.text_font.get_height() + 4))
            rows = wrap(self.lines[self.index][1], self.text_font, width) or [""]
            self._paged = (self.index, [rows[i:i + fits] for i in range(0, len(rows), fits)], 0)
        return self._paged

    def next(self):
        index, pages, page = self._pages()
        if self.letters < sum(len(row) for row in pages[page]):
            self.letters = 10 ** 6  # the whole page at once
            return
        self.letters = 0.0
        if page + 1 < len(pages):
            self._paged = (index, pages, page + 1)
        else:
            self.index += 1

    def process(self, events):
        for event in events:
            if self.done:
                return
            if pygame.time.get_ticks() - self.opened_ms < self.MIN_MS:
                continue
            if event.type == pygame.KEYDOWN and event.key in CONFIRM_KEYS:
                self.next()
            elif event.type == pygame.KEYDOWN and event.key in BACK_KEYS:
                self.index = len(self.lines)
            elif tap_position(event, self.screen_size) is not None:
                self.next()

    def draw(self, screen):
        if self.done:
            return
        who, _ = self.lines[self.index]
        _, pages, page = self._pages()
        self.letters += self.LETTERS_PER_TICK * timing.ticks()
        panel(screen, self.rect)
        image = self._face(who)
        left = self.rect.left + 16
        if image is not None:
            spot = pygame.Rect(left, self.rect.top + 14, self.portrait_size, self.portrait_size)
            screen.blit(image, spot)
            pygame.draw.rect(screen, GOLD, spot, 2)
        left += self.portrait_size + 18
        name = self.name_font.render(story.person_name(who), True, GOLD)
        top = self.rect.top + 12
        screen.blit(name, (left, top))
        top += name.get_height() + 6
        shown = int(self.letters)
        for row in pages[page]:
            if shown <= 0:
                break
            screen.blit(self.text_font.render(row[:shown], True, (245, 245, 250)), (left, top))
            shown -= len(row)
            top += self.text_font.get_height() + 4
        if self.letters >= sum(len(row) for row in pages[page]) and pygame.time.get_ticks() // 350 % 2:
            tip = (self.rect.right - 26, self.rect.bottom - 16)
            pygame.draw.polygon(screen, GOLD, [tip, (tip[0] - 8, tip[1] - 11), (tip[0] + 8, tip[1] - 11)])


class ArcCard:
    """"Arc 3 - ...": the title of an arc, over a dark screen, its hero's
    portrait; goes away by itself or with a key."""

    MS = 3600
    MIN_MS = 500

    def __init__(self, screen_size, heading, title, text, who=None):
        self.heading, self.title, self.text, self.who = heading, title, text, who
        self.start = pygame.time.get_ticks()
        self.closed = False
        self.screen_size = screen_size

    def resize(self, screen_size):
        self.screen_size = screen_size

    @property
    def done(self):
        return self.closed or pygame.time.get_ticks() - self.start > self.MS

    def process(self, events):
        if pygame.time.get_ticks() - self.start < self.MIN_MS:
            return
        for event in events:
            if (event.type == pygame.KEYDOWN and event.key in (*CONFIRM_KEYS, *BACK_KEYS)) \
                    or tap_position(event, self.screen_size) is not None:
                self.closed = True

    def draw(self, screen):
        width, height = self.screen_size
        elapsed = pygame.time.get_ticks() - self.start
        fade = max(0.0, min(1.0, elapsed / 400, (self.MS - elapsed) / 400))
        layer = pygame.Surface((width, height), pygame.SRCALPHA)
        layer.fill((4, 6, 14, 245))
        big = pygame.font.Font(None, max(44, round(height * 0.13)))
        small = pygame.font.Font(None, max(24, round(height * 0.05)))
        top = round(height * 0.18)
        image = face(self.who) if self.who else None
        if image is not None:
            size = max(96, round(height * 0.24))
            image = pygame.transform.scale(image, (size, size))
            spot = image.get_rect(midtop=(width // 2, top))
            layer.blit(image, spot)
            pygame.draw.rect(layer, GOLD, spot, 3)
            top = spot.bottom + 16
        for font, text, colour in ((small, self.heading, (190, 200, 225)), (big, self.title, GOLD)):
            while font.size(text)[0] > width - 40 and font is big and big.get_height() > 26:
                font = big = pygame.font.Font(None, round(big.get_height() * 0.85))
            label = font.render(text, True, colour)
            layer.blit(label, label.get_rect(midtop=(width // 2, top)))
            top += label.get_height() + 8
        for row in wrap(self.text, small, min(width - 60, 900)):
            label = small.render(row, True, (235, 235, 245))
            layer.blit(label, label.get_rect(midtop=(width // 2, top + 8)))
            top += label.get_height() + 4
        layer.set_alpha(round(255 * fade))
        screen.blit(layer, (0, 0))


class Toasts:
    """Short messages one under the other (an item found, a level gained)."""

    MS = 2600

    def __init__(self):
        self.messages = []

    def add(self, text, colour=(240, 240, 245), item=None):
        self.messages = [m for m in self.messages if m[0] != text][-4:]
        self.messages.append((text, colour, item, pygame.time.get_ticks()))

    def draw(self, screen, top):
        now = pygame.time.get_ticks()
        self.messages = [message for message in self.messages if now - message[3] < self.MS]
        font = pygame.font.Font(None, max(22, round(screen.get_height() * 0.036)))
        for text, colour, item, since in self.messages:
            label = font.render(text, True, colour)
            width = label.get_width() + 24 + (font.get_height() + 6 if item else 0)
            plate = pygame.Surface((width, label.get_height() + 10), pygame.SRCALPHA)
            pygame.draw.rect(plate, (*INK, 205), plate.get_rect(), border_radius=8)
            x = 12
            if item:
                size = font.get_height()
                plate.blit(icon(item, size), (x, 5))
                x += size + 6
            plate.blit(label, (x, 5))
            plate.set_alpha(round(255 * min(1, (self.MS - (now - since)) / 500)))
            screen.blit(plate, plate.get_rect(midtop=(screen.get_width() // 2, top)))
            top += plate.get_height() + 4


class Tracker:
    """The objective, at the top of the screen (a tap on it opens the menu)."""

    def __init__(self):
        self.rect = pygame.Rect(0, 0, 0, 0)

    def draw(self, screen, lines, hint):
        width, height = screen.get_size()
        font = pygame.font.Font(None, max(20, round(height * 0.034)))
        small = pygame.font.Font(None, max(17, round(height * 0.027)))
        # Between the HP and KI bars and the quit button
        left, right = 20 + 42 + min(260, width // 3) + 14, width - 70
        room = min(560, right - left - 28)
        rows = []
        for index, line in enumerate(lines):
            for row in wrap(line, font if index == 0 else small, room):
                rows.append((font if index == 0 else small).render(row, True,
                                                                  (250, 250, 250) if index == 0 else (190, 220, 190)))
        if hint:
            rows.append(small.render(hint, True, (255, 220, 120)))
        if not rows:
            self.rect = pygame.Rect(0, 0, 0, 0)
            return
        plate = pygame.Rect(0, 0, max(row.get_width() for row in rows) + 28,
                            sum(row.get_height() + 2 for row in rows) + 12)
        plate.midtop = (width // 2, 8)
        plate.left = max(left, min(plate.left, right - plate.width))
        panel(screen, plate, (150, 130, 60), 190, 9)
        top = plate.top + 6
        for row in rows:
            screen.blit(row, row.get_rect(midtop=(plate.centerx, top)))
            top += row.get_height() + 2
        self.rect = plate


class Pocket:
    """The hero's pocket, always on the screen under his bars: a bag (a tap
    or B opens it, for everything in it), then what heals, with how many
    there are: a tap, or its number, uses it, even in a fight. What is
    picked up flies into it."""

    SLOTS = ("herb", "energy", "senzu")
    SIZE = 40
    FLY_MS = 550
    KEYS = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2}

    def __init__(self):
        self.bag_rect = pygame.Rect(0, 0, 0, 0)
        self.slot_rects = {}
        # What flies in: (item, where from on the screen, since when)
        self.flying = []
        self.font = self.small = None

    def catch(self, item, spot):
        self.flying.append((item, spot, pygame.time.get_ticks()))

    def draw(self, screen, progress, top):
        if self.font is None:
            self.font, self.small = pygame.font.Font(None, 22), pygame.font.Font(None, 17)
        size, gap = self.SIZE, 6
        now = pygame.time.get_ticks()
        self.flying = [flight for flight in self.flying if now - flight[2] < self.FLY_MS]
        # It swells as something lands in it
        landing = any(now - since > self.FLY_MS * 0.8 for _, _, since in self.flying)
        self.bag_rect = pygame.Rect(16, top, size, size)
        bag = self.bag_rect.inflate(6, 6) if landing else self.bag_rect
        panel(screen, bag, GOLD, 215, 9)
        self._draw_bag(screen, bag)
        total = sum(progress.bag.values())
        self._badge(screen, bag, str(total), (255, 220, 120))
        self._key(screen, bag, "B")
        self.slot_rects = {}
        left = self.bag_rect.right + gap
        for index, item in enumerate(self.SLOTS):
            rect = pygame.Rect(left, top, size, size)
            count = progress.has(item)
            panel(screen, rect, (150, 130, 60) if count else (70, 72, 90), 190, 9)
            image = icon(item, size - 14)
            if not count:
                image = image.copy()
                image.set_alpha(70)
            screen.blit(image, image.get_rect(center=rect.center))
            if count:
                self._badge(screen, rect, str(count), (255, 255, 255))
            self._key(screen, rect, str(index + 1))
            self.slot_rects[item] = rect
            left = rect.right + gap
        for item, spot, since in self.flying:
            share = (now - since) / self.FLY_MS
            goal = self.slot_rects[item].center if item in self.slot_rects else self.bag_rect.center
            x = spot[0] + (goal[0] - spot[0]) * share
            y = spot[1] + (goal[1] - spot[1]) * share - 60 * share * (1 - share) * 2
            image = icon(item, 30)
            screen.blit(image, image.get_rect(center=(round(x), round(y))))

    @staticmethod
    def _draw_bag(screen, rect):
        cx, cy, unit = rect.centerx, rect.centery + 2, rect.width / 40
        body = pygame.Rect(0, 0, round(24 * unit), round(20 * unit))
        body.center = (cx, cy + round(3 * unit))
        pygame.draw.arc(screen, (205, 150, 80), (cx - 7 * unit, cy - 14 * unit, 14 * unit, 16 * unit), 0, 3.15, 3)
        pygame.draw.rect(screen, (165, 105, 50), body, border_radius=5)
        pygame.draw.rect(screen, (205, 150, 80), (body.x, body.y, body.width, round(8 * unit)), border_radius=5)
        pygame.draw.circle(screen, GOLD, (cx, body.y + round(8 * unit)), max(2, round(2.5 * unit)))

    def _badge(self, screen, rect, text, colour):
        label = self.font.render(text, True, colour)
        back = self.font.render(text, True, (10, 10, 20))
        place = label.get_rect(bottomright=(rect.right - 3, rect.bottom - 1))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            screen.blit(back, place.move(dx, dy))
        screen.blit(label, place)

    def _key(self, screen, rect, text):
        screen.blit(self.small.render(text, True, (175, 180, 205)), (rect.left + 4, rect.top + 2))


class StoryMenu:
    """Quests, Map (flying to a place), Pocket, Status; or a shop.

    Left / Right: the tabs; Up / Down and Enter: the list; Tab or Escape
    closes it. Everything can be tapped; a long list (the places to fly to)
    scrolls with a finger dragged up or down, or the mouse wheel; a row is
    chosen when the finger lifts without having moved. A swipe left or right
    turns the page."""

    # A press that moves farther than this is a drag, not a tap
    DRAG_PIXELS = 12
    # ...and a horizontal one this long turns the page
    SWIPE_PIXELS = 90

    TABS = ("Quests", "Map", "Pocket", "Status")

    def __init__(self, screen_size, adventure, shop=None, tab="Quests"):
        self.adventure = adventure
        self.shop = shop
        self.tab = 0 if shop else self.TABS.index(tab)
        self.focus = 0
        self.closed = False
        self.message = ""
        self.rows = []
        self.tab_rects = []
        self.row_rects = []
        self.close_rect = pygame.Rect(0, 0, 0, 0)
        # The list: its first row shown (fractions while dragging), the area
        # it is drawn in, a row's height, and the press being dragged
        self.scroll = 0.0
        self.list_rect = pygame.Rect(0, 0, 0, 0)
        self.row_height = 1
        self.fits = 1
        self.press = None
        # The side bar of a long list: its arrows, its track and its handle
        self.up_rect = self.down_rect = self.track_rect = self.thumb_rect = pygame.Rect(0, 0, 0, 0)
        self.resize(screen_size)

    def resize(self, screen_size):
        self.screen_size = screen_size
        width, height = screen_size
        self.rect = pygame.Rect(0, 0, min(width - 24, 980), min(height - 110, round(height * 0.86)))
        self.rect.center = (width // 2, height // 2)
        self.title_font = pygame.font.Font(None, max(26, round(height * 0.055)))
        self.font = pygame.font.Font(None, max(20, round(height * 0.037)))
        self.small = pygame.font.Font(None, max(17, round(height * 0.029)))

    @property
    def tabs(self):
        return ("Shop",) if self.shop else self.TABS

    # ---- What each tab lists: (title, details, icon, action or None) --------------------
    def list_rows(self):
        name = self.tabs[self.tab]
        return {"Quests": self._quests, "Map": self._map, "Pocket": self._pocket, "Status": self._status,
                "Shop": self._shop}[name]()

    def _quests(self):
        progress = self.adventure.progress
        rows = []
        for quest, step, count in progress.steps():
            title = quest["title"] if quest else f"{progress.arc_data['title']} (story)"
            where = story_world.map_name(step["map"]) if step.get("map") else ""
            rows.append((title, story.step_text(step, count) + (f"  -  {where}" if where else ""), None, None))
        if progress.finished:
            rows.append(("The story is over", "The world is yours: side quests and secret bosses remain.", None, None))
        for quest_id in progress.done:
            quest = story.side_quest(quest_id)
            if quest:
                rows.append((quest["title"], "Done", None, None))
        return rows

    def _map(self):
        rows = []
        for region, info, reason in self.adventure.destinations():
            detail = reason or info.get("text", "")
            rows.append((info["name"], detail, info["hub"],
                         None if reason else (lambda r=region: self._fly(r))))
        return rows

    def _fly(self, region):
        self.closed = True
        self.adventure.fly(region)

    def _pocket(self):
        progress = self.adventure.progress
        rows = []
        for item, (name, effect, _, _) in story.ITEMS.items():
            if progress.has(item):
                rows.append((f"{name} x{progress.has(item)}", effect, item, lambda i=item: self._use(i)))
        for item in story.QUEST_ITEMS:
            if progress.has(item):
                rows.append((f"{story.item_name(item)} x{progress.has(item)}", "Quest item", item, None))
        return rows

    def _use(self, item):
        self.message = self.adventure.use(item)

    def _status(self):
        adventure = self.adventure
        progress, hero = adventure.progress, adventure.hero
        left = "MAX" if progress.level >= story.MAX_LEVEL else f"{progress.xp} / {story.xp_for(progress.level)} XP"
        return [
            (story.person_name(hero.character_name), f"Level {progress.level}   {left}", ("face", hero.character_name),
             None),
            (f"HP  {hero.shown_hp(hero.hp)} / {hero.shown_hp(hero.max_hp)}", f"KI  {round(hero.ki)} / {hero.max_ki}", None, None),
            ("Strength", f"x{progress.power_factor:.2f} from the level", None, None),
            ("Zeni", str(progress.zeni), "zeni", None),
            ("Story", f"Arc {progress.arc + 1} of {len(story.arcs())}: {progress.arc_data['title']}", None, None),
            ("Side quests", f"{len(progress.done)} of {len(story.side_quests())} done", None, None),
            ("Places seen", f"{len(progress.regions)} of {len(story_world.world()['regions'])}", None, None),
            ("Save", "The game saves by itself; this saves it now", None, self._save),
        ]

    def _save(self):
        self.adventure.save()
        self.message = "Saved."

    def _shop(self):
        progress = self.adventure.progress
        rows = []
        for item in self.shop:
            name, effect, price, _ = story.ITEMS[item]
            rows.append((f"{name}  -  {price} zeni", f"{effect}  (you have {progress.has(item)})", item,
                         (lambda i=item: self._buy(i)) if progress.zeni >= price and progress.has(item) < 99
                         else None))
        return rows

    def _buy(self, item):
        progress = self.adventure.progress
        price = story.ITEMS[item][2]
        if progress.zeni >= price and progress.has(item) < 99:
            progress.zeni -= price
            progress.add(item)
            self.message = f"{story.ITEMS[item][0]} bought."

    # ---- Input ------------------------------------------------------------------------------
    def process(self, events):
        for event in events:
            if self.closed:
                return
            rows = self.list_rows()
            if event.type == pygame.KEYDOWN:
                if event.key in (*BACK_KEYS, *MENU_KEYS):
                    self.closed = True
                elif event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                    self._show_tab(self.tab + (1 if event.key == pygame.K_RIGHT else -1))
                elif event.key in (pygame.K_UP, pygame.K_DOWN) and rows:
                    self.focus = (self.focus + (1 if event.key == pygame.K_DOWN else -1)) % len(rows)
                    self._show_focus(len(rows))
                elif event.key in CONFIRM_KEYS:
                    self._activate(self.focus, rows)
                continue
            if event.type == pygame.MOUSEWHEEL:
                self._scroll_to(self.scroll - event.y, len(rows))
                continue
            moved = self._motion_position(event)
            if moved is not None:
                self._drag(moved, len(rows))
                continue
            lifted = self._release_position(event)
            if lifted is not None:
                self._release(lifted, rows)
                continue
            position = tap_position(event, self.screen_size)
            if position is None:
                continue
            if self.close_rect.collidepoint(position) or not self.rect.collidepoint(position):
                self.closed = True
                return
            for index, rect in enumerate(self.tab_rects):
                if rect.collidepoint(position):
                    self._show_tab(index)
                    break
            else:
                if self._press_bar(position, len(rows)):
                    continue
                # The list (or anywhere on the panel): a tap or a drag, told
                # apart when the finger lifts
                self.press = {"start": position, "scroll": self.scroll, "moved": False}

    # ---- Scrolling -----------------------------------------------------------------------------
    def _motion_position(self, event):
        if event.type == pygame.FINGERMOTION:
            return event.x * self.screen_size[0], event.y * self.screen_size[1]
        if event.type == pygame.MOUSEMOTION and event.buttons and event.buttons[0] \
                and not getattr(event, "touch", False):
            return event.pos
        return None

    def _release_position(self, event):
        if event.type == pygame.FINGERUP:
            return event.x * self.screen_size[0], event.y * self.screen_size[1]
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and not getattr(event, "touch", False):
            return event.pos
        return None

    def _press_bar(self, position, count):
        """A press on the side bar: an arrow (a row), the track (a page) or
        the handle (dragged). Whether it was on the bar."""
        if count <= self.fits or not self.track_rect.union(self.up_rect).union(self.down_rect).collidepoint(position):
            return False
        if self.up_rect.collidepoint(position):
            self._scroll_to(round(self.scroll) - 1, count)
        elif self.down_rect.collidepoint(position):
            self._scroll_to(round(self.scroll) + 1, count)
        elif self.thumb_rect.collidepoint(position):
            self.press = {"start": position, "scroll": self.scroll, "moved": True, "thumb": True}
        else:
            page = max(1, self.fits - 1)
            self._scroll_to(self.scroll + (page if position[1] > self.thumb_rect.centery else -page), count)
        return True

    def _drag(self, position, count):
        press = self.press
        if press is None:
            return
        dx, dy = position[0] - press["start"][0], position[1] - press["start"][1]
        if press.get("thumb"):
            # The handle follows the finger along the track
            room = max(1, self.track_rect.height - self.thumb_rect.height)
            self._scroll_to(press["scroll"] + dy * (count - self.fits) / room, count)
            return
        if abs(dx) > self.DRAG_PIXELS or abs(dy) > self.DRAG_PIXELS:
            press["moved"] = True
        if press["moved"] and abs(dy) >= abs(dx):
            self._scroll_to(press["scroll"] - dy / self.row_height, count)

    def _release(self, position, rows):
        press, self.press = self.press, None
        if press is None:
            return
        dx, dy = position[0] - press["start"][0], position[1] - press["start"][1]
        if press["moved"]:
            if abs(dx) > self.SWIPE_PIXELS and abs(dx) > abs(dy) * 2:
                self._show_tab(self.tab + (-1 if dx > 0 else 1))  # a swipe: the next page
            return
        for index, rect in self.row_rects:
            if rect.collidepoint(press["start"]):
                self.focus = index
                self._activate(index, rows)
                return

    def _scroll_to(self, first, count):
        self.scroll = max(0.0, min(float(first), float(max(0, count - self.fits))))

    def _show_focus(self, count):
        """The keyboard's row is in view."""
        if self.focus < self.scroll:
            self._scroll_to(self.focus, count)
        elif self.focus >= self.scroll + self.fits:
            self._scroll_to(self.focus - self.fits + 1, count)

    def _show_tab(self, index):
        self.tab = index % len(self.tabs)
        self.focus = 0
        self.scroll = 0.0
        self.press = None
        self.message = ""
        self.row_rects = []

    def _activate(self, index, rows):
        if 0 <= index < len(rows) and rows[index][3] is not None:
            rows[index][3]()
            self.focus = min(self.focus, max(0, len(self.list_rows()) - 1))

    # ---- Drawing -------------------------------------------------------------------------------
    def draw(self, screen):
        shade = pygame.Surface(self.screen_size, pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        screen.blit(shade, (0, 0))
        panel(screen, self.rect)
        self.tab_rects = []
        x = self.rect.left + 18
        for index, name in enumerate(self.tabs):
            label = self.title_font.render(name, True, GOLD if index == self.tab else (150, 155, 175))
            spot = label.get_rect(topleft=(x, self.rect.top + 14))
            screen.blit(label, spot)
            if index == self.tab:
                pygame.draw.line(screen, GOLD, spot.bottomleft, spot.bottomright, 3)
            self.tab_rects.append(spot.inflate(16, 12))
            x = spot.right + 30
        close = self.title_font.render("x", True, (220, 220, 230))
        self.close_rect = close.get_rect(topright=(self.rect.right - 20, self.rect.top + 12)).inflate(20, 14)
        screen.blit(close, close.get_rect(center=self.close_rect.center))
        zeni = self.small.render(f"{self.adventure.progress.zeni} zeni", True, (250, 210, 60))
        screen.blit(zeni, zeni.get_rect(midright=(self.close_rect.left - 14, self.close_rect.centery)))

        rows = self.list_rows()
        self.focus = max(0, min(self.focus, len(rows) - 1))
        row_height = self.font.get_height() + self.small.get_height() + 18
        top = self.rect.top + 24 + self.title_font.get_height() + 12
        bottom = self.rect.bottom - 14 - self.small.get_height()
        fits = max(1, (bottom - top) // row_height)
        self.row_height, self.fits = row_height, fits
        self.list_rect = pygame.Rect(self.rect.left + 10, top, self.rect.width - 20, bottom - top)
        self._scroll_to(self.scroll, len(rows))
        first = int(self.scroll)
        top -= round((self.scroll - first) * row_height)  # (half a row, while dragging)
        self.row_rects = []
        screen.set_clip(self.list_rect)
        for index in range(first, min(len(rows), first + fits + 1)):
            title, detail, picture, action = rows[index]
            rect = pygame.Rect(self.rect.left + 14, top,
                               self.rect.width - 28 - (self._bar_width() + 8 if len(rows) > fits else 0),
                               row_height - 6)
            if index == self.focus:
                glow = pygame.Surface(rect.size, pygame.SRCALPHA)
                glow.fill((255, 205, 60, 38))
                screen.blit(glow, rect.topleft)
                pygame.draw.rect(screen, (150, 130, 60), rect, 1, border_radius=6)
            x = rect.left + 12
            image = self._picture(picture, rect.height - 8)
            if image is not None:
                screen.blit(image, image.get_rect(midleft=(x, rect.centery)))
                x += max(image.get_width(), rect.height - 8) + 12
            usable = action is not None or self.tabs[self.tab] not in ("Map", "Shop")
            screen.blit(self.font.render(title, True, (245, 245, 250) if usable else (135, 135, 150)),
                        (x, rect.top + 4))
            text = detail
            while text and self.small.size(text)[0] > rect.right - x - 10:
                text = text[:-2]
            screen.blit(self.small.render(text if text == detail else text + "...", True, (170, 180, 200)),
                        (x, rect.top + 8 + self.font.get_height()))
            shown = rect.clip(self.list_rect)
            if shown.height > row_height // 3:
                self.row_rects.append((index, shown))
            top += row_height
        screen.set_clip(None)
        if len(rows) > fits:
            self._draw_bar(screen, len(rows))
        else:
            self.up_rect = self.down_rect = self.track_rect = self.thumb_rect = pygame.Rect(0, 0, 0, 0)
        if not rows:
            text = "Your pocket is empty." if self.tabs[self.tab] == "Pocket" else "Nothing here yet."
            empty = self.font.render(text, True, (160, 165, 185))
            screen.blit(empty, (self.rect.left + 30, top + 10))
        more = len(rows) > fits
        hint = self.message or ((("Drag up or down for more   " if more else "")
                                 + "Enter: choose   Left/Right: pages   Tab: close") if not self.shop
                                else "Enter: buy   Tab: close")
        label = self.small.render(hint, True, (255, 220, 120) if self.message else (140, 145, 165))
        screen.blit(label, label.get_rect(midbottom=(self.rect.centerx, self.rect.bottom - 10)))

    def _bar_width(self):
        """Wide enough for a finger."""
        return max(22, round(self.screen_size[1] * 0.045))

    def _draw_bar(self, screen, count):
        """The side bar: where in the list one is. ▲ and ▼ move a row, the
        track a page; the handle can be dragged (the list too)."""
        width = self._bar_width()
        area = self.list_rect
        left = area.right - width
        self.up_rect = pygame.Rect(left, area.top, width, width)
        self.down_rect = pygame.Rect(left, area.bottom - width, width, width)
        self.track_rect = pygame.Rect(left, self.up_rect.bottom + 4, width,
                                      max(1, self.down_rect.top - self.up_rect.bottom - 8))
        track = self.track_rect
        pygame.draw.rect(screen, (34, 38, 58), track, border_radius=width // 2)
        pygame.draw.rect(screen, (90, 96, 126), track, 1, border_radius=width // 2)
        length = max(width, round(track.height * self.fits / count))
        top = track.top + round((track.height - length) * self.scroll / max(1, count - self.fits))
        self.thumb_rect = pygame.Rect(left, top, width, length)
        held = self.press is not None and self.press.get("moved")
        pygame.draw.rect(screen, (255, 225, 120) if held else GOLD, self.thumb_rect.inflate(-4, 0),
                         border_radius=width // 2)
        at_top, at_bottom = self.scroll <= 0, self.scroll >= count - self.fits
        for rect, up, dim in ((self.up_rect, True, at_top), (self.down_rect, False, at_bottom)):
            pygame.draw.rect(screen, (46, 52, 78), rect, border_radius=6)
            pygame.draw.rect(screen, (120, 126, 156) if dim else GOLD, rect, 2, border_radius=6)
            third = width // 3
            cx, cy = rect.center
            points = [(cx - third, cy + third // 2), (cx + third, cy + third // 2), (cx, cy - third // 2)] if up \
                else [(cx - third, cy - third // 2), (cx + third, cy - third // 2), (cx, cy + third // 2)]
            pygame.draw.polygon(screen, (120, 126, 156) if dim else GOLD, points)

    def _picture(self, picture, size):
        if picture is None:
            return None
        if isinstance(picture, tuple):
            image = face(picture[1])
            return pygame.transform.scale(image, (size, size)) if image is not None else None
        if picture == "zeni" or picture in story.ITEMS or picture in story.QUEST_ITEMS:
            return icon(picture, size)
        image = arenas.thumbnail(picture)
        if image is None:
            return None
        ratio = min(size * 1.5 / image.get_width(), size / image.get_height())
        return pygame.transform.scale(image, (max(1, round(image.get_width() * ratio)),
                                              max(1, round(image.get_height() * ratio))))


class StartChoice:
    """Story Mode with a saved game: go on, or start over (asked twice)."""

    def __init__(self, screen_size, progress):
        self.progress = progress
        self.focus = 0
        self.sure = False
        self.choice = None
        self.rects = []
        self.resize(screen_size)

    def resize(self, screen_size):
        self.screen_size = screen_size

    @property
    def options(self):
        if self.sure:
            return (("no", "Keep my game"), ("new", "Erase it and start over"))
        arc = self.progress.arc_data["title"]
        return (("continue", f"Continue: {arc} (level {self.progress.level})"), ("ask", "New game"),
                ("back", "Back"))

    def _choose(self, index):
        what = self.options[index][0]
        if what in ("ask", "no"):
            self.sure = what == "ask"
            self.focus = 0
        else:
            self.choice = what

    def process(self, events):
        for event in events:
            if self.choice:
                return
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_w, pygame.K_s):
                    step = -1 if event.key in (pygame.K_UP, pygame.K_w) else 1
                    self.focus = (self.focus + step) % len(self.options)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    self._choose(self.focus)
                elif event.key in BACK_KEYS:
                    if self.sure:
                        self.sure = False
                        self.focus = 0
                    else:
                        self.choice = "back"
                continue
            position = tap_position(event, self.screen_size)
            for index, rect in enumerate(self.rects):
                if position is not None and rect.collidepoint(position):
                    self._choose(index)
                    break

    def draw(self, screen):
        width, height = self.screen_size
        title_font = pygame.font.Font(None, max(34, round(height * 0.08)))
        font = pygame.font.Font(None, max(24, round(height * 0.05)))
        heading = "Erase the saved game?" if self.sure else "Story Mode"
        box = pygame.Rect(0, 0, min(width - 30, 760), round(height * 0.56))
        box.center = (width // 2, height // 2)
        panel(screen, box)
        title = title_font.render(heading, True, GOLD)
        screen.blit(title, title.get_rect(midtop=(box.centerx, box.top + 20)))
        self.rects = []
        top = box.top + 40 + title.get_height()
        for index, (_, label) in enumerate(self.options):
            rect = pygame.Rect(box.left + 30, top, box.width - 60, font.get_height() + 22)
            pygame.draw.rect(screen, (48, 54, 84) if index == self.focus else (28, 32, 54), rect, border_radius=9)
            pygame.draw.rect(screen, GOLD if index == self.focus else (80, 85, 110), rect, 2, border_radius=9)
            text = font.render(label, True, (245, 245, 250))
            if text.get_width() > rect.width - 20:
                text = pygame.transform.smoothscale(text, (rect.width - 20, text.get_height()))
            screen.blit(text, text.get_rect(center=rect.center))
            self.rects.append(rect)
            top += rect.height + 14
