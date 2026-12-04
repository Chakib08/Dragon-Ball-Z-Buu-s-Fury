"""The story mode for 2 players, through the lobby server (a "story" room).

The room's host plays the story as always (its save, its quests, the
enemies' brains, the scenes); the other player, the guest, plays its hero's
partner: Vegeta beside Gohan on Namek, Gohan beside Trunks... (an arc's
"partners", or a fight's first ally, whom the guest then plays instead of
the computer).

As in an online match, each game is the authority on its own fighter (see
online.py): the guest sends its partner's state; the host's enemies hit the
partner by sending a "hit" to the guest's game, the guest's punches and
techniques hit an enemy by sending a "hit" to the host's game. The host
sends the guest its story as it sees it ("world", 20 times a second): the
map, the hero, the enemies, the people, what is said, the screen fading;
the guest's game draws it.
"""

import itertools
from types import SimpleNamespace

import pygame

import epic
import story
from npc import HEROES
from online import RemoteFighter, _number
from story_folk import Folk
from story_screens import ArcCard, StoryDialog, Tracker
from story_world import StoryWorld
from utils import timing

# Who the guest plays when the arc says nothing (an arc's "partners")
DEFAULT_PARTNERS = ("goku_log2", "vegeta_log2")


def partner_for(progress, hero_name, fight_step=None):
    """(character, form) the guest plays now: a fight's first ally, else
    the arc's first partner who is not the hero."""
    allies = (fight_step or {}).get("allies") or []
    if allies and allies[0][0] != hero_name:
        return allies[0][0], allies[0][1]
    for entry in progress.arc_data.get("partners", DEFAULT_PARTNERS):
        name, form = (entry, None) if isinstance(entry, str) else (entry[0], entry[1])
        if name != hero_name:
            return name, form
    return DEFAULT_PARTNERS[0], None


def _point(value):
    try:
        point = (_number(value[0]), _number(value[1]))
    except (TypeError, IndexError, KeyError):
        return None
    return None if None in point else point


# ---- The host ---------------------------------------------------------------------------
class Partner(RemoteFighter):
    """The guest's fighter in the host's game: on the heroes' side; the
    enemies' hits on it go to the guest's game."""

    def __init__(self, character_name, player_name, send):
        super().__init__(character_name, player_name, send)
        self.team = HEROES
        self.bar_label = f"{story.person_name(character_name)} ({player_name})"

    def _label(self):
        self.bar_label = f"{story.person_name(self.character_name)} ({self.player_name})"


class CoopHost:
    role = "host"
    WORLD_MS = 50
    # The guest's hits: no more than its strongest move could (with room)
    MAX_HIT = 4000

    def __init__(self, game, net, start):
        self.game = game
        self.net = net
        opponent = start.get("opponent") or {}
        self.guest_name = str(opponent.get("name") or "Player 2")[:24]
        self.partner = None
        self.choice = None
        self.revives = 0
        self.guest_map = None
        self.guest_hidden = True
        self.left = False
        self.ids = itertools.count(1)
        self.seq = 0
        self.last_sent = -self.WORLD_MS
        udp = start.get("udp")
        if isinstance(udp, dict) and udp.get("token"):
            net.start_udp(udp["token"], udp.get("port"))

    @property
    def adventure(self):
        return self.game.scenes["adventure"].play.adventure

    # ---- The partner ---------------------------------------------------------------
    def attach(self, adventure):
        """A new world (a map, a new step): the partner is part of it."""
        world = adventure.world
        world.partners = []
        world.combat.on_technique = self._send_technique
        world.combat.share_techniques = True
        self.choice = None  # (made again for this world)
        self.sync_partner(adventure)

    def replaced_ally(self, step):
        """The fight's ally the guest plays (the host's game does not)."""
        if self.left:
            return None
        name, _ = partner_for(self.adventure.progress, self.adventure.hero.character_name, step)
        allies = step.get("allies") or []
        return 0 if allies and allies[0][0] == name else None

    def revive(self):
        """The partner is up again, healed (a fight begins or ends)."""
        self.revives += 1

    def sync_partner(self, adventure):
        world = adventure.world
        if self.left or world is None:
            return
        fight_step = adventure.fight.step if adventure.fight is not None else None
        choice = partner_for(adventure.progress, adventure.hero.character_name, fight_step)
        if choice != self.choice or self.partner is None:
            old = self.partner
            self.choice = choice
            self.partner = Partner(choice[0], self.guest_name, self.net.send)
            if choice[1]:
                epic.start_in_form(self.partner, choice[1])
            feet = old.rect.midbottom if old is not None else (adventure.hero.rect.midbottom[0] + 30,
                                                               adventure.hero.rect.midbottom[1])
            self.partner.place(feet[0] - self.partner.rect.width / 2, feet[1] - self.partner.rect.height, "Down")
            for game_map in world.maps.values():
                if old is not None:
                    game_map.group.remove(old)
            world.partners = []
        game_map = world.get_map()
        shown = self.guest_map == world.current_map and not self.guest_hidden and adventure.cutscene is None
        if shown and self.partner not in world.partners:
            world.partners = [self.partner]
            game_map.group.add(self.partner)
        elif not shown and self.partner in world.partners:
            world.partners = []
            game_map.group.remove(self.partner)

    # ---- Messages --------------------------------------------------------------------
    def handle_messages(self, messages):
        adventure = self.adventure
        for message in messages:
            kind = message.get("t")
            if kind == "state" and self.partner is not None:
                self.guest_map = message.get("map")
                self.guest_hidden = bool(message.get("hidden"))
                if message.get("character") == self.partner.character_name:
                    self.partner.apply_snapshot(message)
            elif kind == "hit" and adventure is not None and adventure.world is not None:
                self._hit(adventure, message)
            elif kind == "tech" and adventure is not None and self.partner in getattr(adventure.world, "partners", ()):
                origin = _point(message.get("origin"))
                if origin is not None:
                    power = message.get("power")
                    power = None if power is None else max(0.0, min(1.0, _number(power, 1.0)))
                    adventure.world.combat.show_opponent_technique(
                        self.partner, str(message.get("id")), str(message.get("dir")), origin, power)
            elif kind == "opponent_left":
                self.partner_left(adventure)
        if self.net.status == "error":
            self.partner_left(adventure)

    def partner_left(self, adventure):
        if self.left:
            return
        self.left = True
        if adventure is not None and adventure.world is not None:
            for game_map in adventure.world.maps.values():
                game_map.group.remove(self.partner)
            adventure.world.partners = []
            adventure.toasts.add(f"{self.guest_name} left: you go on alone", (255, 180, 120))

    def _hit(self, adventure, message):
        target_id = message.get("target")
        game_map = adventure.world.get_map()
        npc = next((npc for npc in game_map.npcs if getattr(npc, "net_id", None) == target_id), None)
        if npc is None or npc.hp <= 0 or npc.team == HEROES:
            return
        damage = min(self.MAX_HIT, max(0.0, _number(message.get("damage"), 0.0)))
        source = _point(message.get("source")) if message.get("source") else None
        push = min(5.0, max(0.0, _number(message.get("push"), 1.0)))
        technique = message.get("tech") if isinstance(message.get("tech"), str) else None
        adventure.world.combat._hit_target(npc, damage, source, push, technique)

    def _send_technique(self, user, technique_id, direction, origin, power=None):
        adventure = self.adventure
        if adventure is None or self.left:
            return
        by = "hero" if user is adventure.hero else getattr(user, "net_id", None)
        if by is None:
            return
        message = {"t": "tech", "id": technique_id, "dir": direction, "origin": origin, "by": by}
        if power is not None:
            message["power"] = round(power, 3)
        self.net.send(message)

    # ---- The world, for the guest ------------------------------------------------------
    def after_frame(self):
        adventure = self.adventure
        if adventure is None or adventure.world is None or self.left:
            return
        self.sync_partner(adventure)
        now = pygame.time.get_ticks()
        if now - self.last_sent < self.WORLD_MS:
            return
        self.last_sent = now
        self.seq += 1
        self.net.send(self.world_message(adventure))

    def world_message(self, adventure):
        world, hero = adventure.world, adventure.hero
        game_map = world.get_map()
        npcs = []
        for npc in game_map.npcs:
            if not hasattr(npc, "net_id"):
                npc.net_id = next(self.ids)
            npcs.append({"id": npc.net_id, "team": "h" if npc.team == HEROES else "e",
                         "label": getattr(npc, "bar_label", None), **npc.snapshot()})
        progress = adventure.progress
        lines, hint = adventure.hud_lines()
        ui = {"lines": lines, "hint": hint, "busy": adventure.busy, "scene": adventure.cutscene is not None,
              "result": adventure.result is not None}
        if adventure.card is not None:
            card = adventure.card
            ui["card"] = [card.heading, card.title, card.text, card.who, id(card)]
        if adventure.dialogs and not adventure.dialogs[0].done:
            dialog = adventure.dialogs[0]
            who, text = dialog.lines[dialog.index]
            ui["say"] = [who, text, f"{id(dialog)}:{dialog.index}"]
        if adventure.fade is not None:
            ui["fade"] = [*adventure.fade["colour"], round(adventure.fade["alpha"])]
        name, form = self.choice or (None, None)
        return {
            "t": "world", "seq": self.seq, "map": world.current_map, "transitioning": world.transitioning,
            "hero": {**hero.snapshot(), "hidden": hero not in game_map.group},
            "npcs": npcs,
            "folk": [person.snapshot() for person in game_map.folk],
            "partner": [name, form], "levels": [progress.hp_factor, progress.power_factor],
            "revive": self.revives, "music": self.game.music, "ui": ui,
        }


# ---- The guest ----------------------------------------------------------------------------
class Puppet(RemoteFighter):
    """Someone of the host's story drawn in the guest's game; an enemy's
    hits go to the host's game (its id there)."""

    # (its health changes in the host's game: the red digits show the hit sent)
    remote_damage = True

    def __init__(self, character_name, label, send, net_id, team):
        super().__init__(character_name, label, send, index=net_id)
        self.team = HEROES if team == "h" else "enemies"
        self.bar_label = label or story.person_name(character_name)

    def _label(self):
        self.bar_label = story.person_name(self.character_name)

    def take_damage(self, amount, source=None, push=1.0):
        """The guest's hit: the host's game applies it to its enemy."""
        if self.team == HEROES:
            return 0
        self._send({"t": "hit", "target": self.index, "damage": round(float(amount), 2),
                    "source": [round(source[0], 2), round(source[1], 2)] if source else None,
                    "push": round(float(push), 2), "tech": getattr(self, "hit_by", None)})
        return amount


class GuestView:
    """What the guest's world asks of "its adventure": nothing happens there
    but what the host says."""

    locked_in = True  # (no exit: the guest goes where the host goes)
    fade = None

    def __init__(self, guest):
        self.guest = guest

    def entered(self, game_map):
        pass

    def fight_here(self, name):
        return False

    def picked_up(self, pickup):
        pass

    def talk(self):
        pass

    def draw_markers(self, screen, to_screen):
        pass

    def draw_fade(self, screen):
        fade = self.guest.ui.get("fade")
        if not fade:
            return
        cover = pygame.Surface(screen.get_size())
        cover.fill(tuple(int(v) for v in fade[:3]))
        cover.set_alpha(int(fade[3]))
        screen.blit(cover, (0, 0))


class GuestWorld(StoryWorld):
    """The host's map in the guest's game: no one of its own lives there."""

    def populate(self, game_map):
        pass

    def update(self, player_attacking=False):
        # (the map manager's frame only: no strolling people, no pickups)
        super(StoryWorld, self).update(player_attacking)

    def draw(self):
        group = self.get_group()
        group.draw(self.screen)
        to_screen = group._map_layer.translate_rect
        self.combat.draw_npc_bars(self.screen, self.opponents, to_screen)
        self.combat.draw_charge(self.screen, to_screen)
        self.combat.draw_damage_numbers(self.screen, to_screen)
        self.adventure.draw_fade(self.screen)
        group.center(self.character.rect.center)


class CoopGuest:
    role = "guest"
    STATE_MS = 33
    RESULT_MS = 3500

    def __init__(self, game, net, start):
        self.game = game
        self.net = net
        opponent = start.get("opponent") or {}
        self.host_name = str(opponent.get("name") or "Player 1")[:24]
        self.player = None
        self.world = None
        self.view = GuestView(self)
        self.choice = None
        self.levels = None
        self.revives = None
        self.host_hero = None
        self.puppets = {}
        self.folk = {}
        self.ui = {}
        self.dialog = None
        self.card = None
        self.tracker = Tracker()
        self.latest = None
        self.seq = 0
        self.last_sent = -self.STATE_MS
        self.ended = None  # why it is over ("left", "disconnected"), and since when
        self.ended_ms = None
        udp = start.get("udp")
        if isinstance(udp, dict) and udp.get("token"):
            net.start_udp(udp["token"], udp.get("port"))

    # ---- Messages --------------------------------------------------------------------
    def handle_messages(self, messages):
        for message in messages:
            kind = message.get("t")
            if kind == "world":
                if self.latest is None or message.get("seq", 0) >= self.latest.get("seq", 0):
                    self.latest = message
            elif kind == "hit" and self.player is not None and message.get("target") == 0:
                if self.player.hp > 0:
                    damage = max(0.0, min(4000.0, _number(message.get("damage"), 0.0)))
                    push = min(5.0, max(0.0, _number(message.get("push"), 1.0)))
                    self.player.take_damage(damage, _point(message.get("source")) if message.get("source")
                                            else None, push)
            elif kind == "tech" and self.world is not None:
                by = message.get("by")
                user = self.host_hero if by == "hero" else self.puppets.get(by)
                origin = _point(message.get("origin"))
                if user is not None and origin is not None:
                    power = message.get("power")
                    power = None if power is None else max(0.0, min(1.0, _number(power, 1.0)))
                    self.world.combat.show_opponent_technique(user, str(message.get("id")),
                                                              str(message.get("dir")), origin, power)
            elif kind == "opponent_left":
                self._end("left")
        if self.net.status == "error":
            self._end("disconnected")
        if self.latest is not None:
            self.apply_world(self.latest)
            self.latest = None

    def _end(self, why):
        if self.ended is None:
            self.ended, self.ended_ms = why, pygame.time.get_ticks()

    @property
    def finished(self):
        return self.ended is not None and pygame.time.get_ticks() - self.ended_ms >= self.RESULT_MS

    # ---- The host's world ------------------------------------------------------------
    def apply_world(self, message):
        partner = message.get("partner")
        levels = message.get("levels")
        if not (isinstance(partner, list) and len(partner) == 2 and isinstance(partner[0], str)):
            return
        choice = (partner[0], partner[1] if isinstance(partner[1], str) else None)
        levels = tuple(_number(v, 1.0) for v in levels) if isinstance(levels, list) and len(levels) == 2 \
            else (1.0, 1.0)
        rebuilt = False
        if choice != self.choice:
            self._make_player(choice, levels)
            rebuilt = True
        elif levels != self.levels:
            self.levels = levels
            self.player.grow(SimpleNamespace(hp_factor=levels[0], power_factor=levels[1]))
        name = message.get("map")
        if not isinstance(name, str):
            return
        hero_state = message.get("hero") if isinstance(message.get("hero"), dict) else {}
        if rebuilt or self.world is None or self.world.current_map != name:
            self._make_world(name, hero_state)
        if message.get("revive") != self.revives:
            self.revives = message.get("revive")
            self._revive()
        self._update_host_hero(hero_state)
        self._update_npcs(message.get("npcs") if isinstance(message.get("npcs"), list) else [])
        self._update_folk(message.get("folk") if isinstance(message.get("folk"), list) else [])
        ui = message.get("ui") if isinstance(message.get("ui"), dict) else {}
        self._update_ui(ui)
        music = message.get("music")
        if isinstance(music, str) and music != self.game.music:
            try:
                self.game.play_music(music)
            except pygame.error:
                pass

    def _make_player(self, choice, levels):
        from story_scene import StoryHero
        self.choice, self.levels = choice, levels
        name, form = choice
        progress = SimpleNamespace(hp_factor=levels[0], power_factor=levels[1])
        old = self.player
        self.player = StoryHero(name, progress, [form] if form else [])
        if form:
            epic.start_in_form(self.player, form)
        if old is not None:
            self.player.position = list(old.position)
            self.player.update()
        self.game.character = self.player
        self.world = None  # (made again around the new fighter)

    def _make_world(self, name, hero_state):
        if self.world is not None:
            self.world.combat.clear_effects()
        self.puppets, self.folk, self.host_hero = {}, {}, None
        self.world = GuestWorld(self.game.screen, self.player, self.view, name)
        self.world.partners = []
        self.world.combat.on_technique = self._send_technique
        self.game.map_manager = self.world
        x, y = _number(hero_state.get("x")), _number(hero_state.get("y"))
        if x is not None and y is not None:
            # Next to the host's hero, where it stands
            self.player.position = [x + 30, y]
            self.player.update()
            self.player.save_location()
        self.game.release_input()

    def _revive(self):
        player = self.player
        player.hp, player.ki = player.max_hp, player.max_ki
        player.faint_frames = None
        player.faint_index = player.faint_clock = 0
        player.faint_finished = False
        player.action = None
        player.face_idle()

    def _update_host_hero(self, state):
        character = state.get("character")
        if not isinstance(character, str):
            return
        group = self.world.get_map().group
        if self.host_hero is None or self.host_hero.character_name != character:
            if self.host_hero is not None:
                group.remove(self.host_hero)
                self.world.partners.remove(self.host_hero)
            try:
                self.host_hero = Puppet(character, self.host_name, self.net.send, "hero", "h")
            except (FileNotFoundError, OSError, KeyError):
                self.host_hero = None
                return
            self.host_hero.bar_label = f"{story.person_name(character)} ({self.host_name})"
            self.world.partners.append(self.host_hero)
        self.host_hero.apply_snapshot(state)
        if state.get("hidden"):
            group.remove(self.host_hero)
        elif self.host_hero not in group:
            group.add(self.host_hero)

    def _update_npcs(self, states):
        game_map = self.world.get_map()
        seen = set()
        for state in states:
            if not isinstance(state, dict) or not isinstance(state.get("character"), str):
                continue
            net_id = state.get("id")
            seen.add(net_id)
            puppet = self.puppets.get(net_id)
            if puppet is not None and puppet.character_name != state["character"]:
                self._drop_puppet(net_id)
                puppet = None
            if puppet is None:
                try:
                    puppet = Puppet(state["character"], state.get("label"), self.net.send, net_id, state.get("team"))
                except (FileNotFoundError, OSError, KeyError):
                    continue
                self.puppets[net_id] = puppet
                (self.world.partners if puppet.team == HEROES else self.world.opponents).append(puppet)
                game_map.group.add(puppet)
            puppet.apply_snapshot(state)
        for net_id in [key for key in self.puppets if key not in seen]:
            self._drop_puppet(net_id)

    def _drop_puppet(self, net_id):
        puppet = self.puppets.pop(net_id)
        for group in (self.world.partners, self.world.opponents):
            if puppet in group:
                group.remove(puppet)
        self.world.get_map().group.remove(puppet)

    def _update_folk(self, states):
        game_map = self.world.get_map()
        seen = set()
        for index, state in enumerate(states):
            if not isinstance(state, dict) or not isinstance(state.get("who"), str):
                continue
            key = (index, state["who"], state.get("form"))
            seen.add(key)
            feet = _point((state.get("x"), state.get("y")))
            if feet is None:
                continue
            person = self.folk.get(key)
            if person is None:
                try:
                    person = Folk(state["who"], feet, info={"form": state["form"]} if state.get("form") else None)
                except (FileNotFoundError, OSError):
                    continue
                self.folk[key] = person
                game_map.folk.append(person)
                game_map.group.add(person)
            person.rect.midbottom = (round(feet[0]), round(feet[1]))
            person.position = [float(person.rect.x), float(person.rect.y)]
            if state.get("facing") in ("Down", "Up", "Left", "Right"):
                person.facing = state["facing"]
            macro = state.get("macro")
            frames = person.pose_frames(macro) if isinstance(macro, str) else []
            if frames:
                person.playing = None
                person.image = frames[max(0, min(len(frames) - 1, int(_number(state.get("i"), 0))))]
                person.feet.midbottom = person.rect.midbottom
            else:
                person.playing = None
                person.update()
        for key in [key for key in self.folk if key not in seen]:
            person = self.folk.pop(key)
            if person in game_map.folk:
                game_map.folk.remove(person)
            game_map.group.remove(person)

    def _update_ui(self, ui):
        self.ui = ui
        size = self.game.resolution
        say = ui.get("say")
        if isinstance(say, list) and len(say) == 3:
            if self.dialog is None or self.dialog.key != say[2]:
                self.dialog = StoryDialog(size, [(say[0], say[1])])
                self.dialog.key = say[2]
                self.dialog.letters = 10 ** 6
        else:
            self.dialog = None
        card = ui.get("card")
        if isinstance(card, list) and len(card) == 5:
            if self.card is None or self.card.key != card[4]:
                self.card = ArcCard(size, str(card[0]), str(card[1]), str(card[2]), card[3])
                self.card.key = card[4]
        else:
            self.card = None
        group = self.world.get_map().group
        # During the host's scenes the guest only watches
        if ui.get("scene") and self.player in group:
            group.remove(self.player)
        elif not ui.get("scene") and self.player not in group:
            group.add(self.player)

    def _send_technique(self, user, technique_id, direction, origin, power=None):
        if user is not self.player:
            return
        message = {"t": "tech", "id": technique_id, "dir": direction, "origin": origin, "by": 0}
        if power is not None:
            message["power"] = round(power, 3)
        self.net.send(message)

    # ---- Each frame ---------------------------------------------------------------------
    @property
    def watching(self):
        """The host's story waits (someone speaks, a scene): the guest only
        watches."""
        ui = self.ui
        return bool(ui.get("busy") or ui.get("scene") or ui.get("result") or self.world is None
                    or self.world.transitioning)

    def frame(self, events):
        game = self.game
        screen = game.screen
        if self.world is None:
            screen.fill((12, 14, 24))
            self._centered(screen, f"Waiting for {self.host_name} to start the story...")
            return
        if self.watching:
            game.release_input()
            events = []
        game.play_frame(events, False)
        width, height = screen.get_size()
        self.tracker.draw(screen, (self.ui.get("lines") or [])[:3], self.ui.get("hint"))
        if self.player.hp <= 0:
            self._centered(screen, "Knocked out: up again after this fight", height * 0.35)
        if self.ui.get("result"):
            self._centered(screen, f"{self.host_name} was knocked out...", height * 0.35)
        if self.card is not None:
            self.card.draw(screen)
        elif self.dialog is not None:
            self.dialog.draw(screen)
        if self.ended is not None:
            self._centered(screen, f"{self.host_name} left" if self.ended == "left" else "Connection lost",
                           height / 2)

    def _centered(self, screen, text, y=None):
        width, height = screen.get_size()
        font = pygame.font.Font(None, max(28, height // 18))
        label = font.render(text, True, (255, 255, 255))
        rect = label.get_rect(center=(width / 2, y if y is not None else height / 2))
        plate = pygame.Surface(rect.inflate(30, 16).size, pygame.SRCALPHA)
        plate.fill((10, 12, 20, 190))
        screen.blit(plate, rect.inflate(30, 16))
        screen.blit(label, rect)

    def after_frame(self):
        if self.player is None or self.ended is not None:
            return
        now = pygame.time.get_ticks()
        if now - self.last_sent < self.STATE_MS:
            return
        self.last_sent = now
        self.seq += 1
        group = self.world.get_map().group if self.world is not None else ()
        self.net.send_state({"t": "state", "seq": self.seq, "map": self.world.current_map if self.world else None,
                             "hidden": self.player not in group, **self.player.snapshot()})
