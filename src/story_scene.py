"""The story mode as it is played (see story.py for the script, and
story_world.py for the maps): Adventure runs the quests, the fights, the
hero's growth and the saving; StoryScene puts it on the screen."""

import math

import pygame

import epic
import sfx
import story
import story_world
from npc import HEROES
from pathmanager import PathManager
from result_screen import ResultScreen
from saiyan import Saiyan
from story_cutscene import Cutscene
from story_folk import Pickup
from story_screens import GOLD, MENU_KEYS, ArcCard, Pocket, StartChoice, StoryDialog, StoryMenu, Toasts, Tracker
from story_world import StoryWorld
from taps import tap_position
from utils import timing


class StoryHero(Saiyan):
    """The player's character in the story: as strong as its level, and with
    the transformations it has learned so far only. No fusion nor absorption
    on its own: the story decides who one plays."""

    allowed_forms = None
    level_hp = 1.0
    level_power = 1.0

    def __init__(self, name, progress, forms):
        self.level_hp, self.level_power = progress.hp_factor, progress.power_factor
        super().__init__(0, 0, False, name)
        self.allowed_forms = forms
        self.techniques = [technique for technique in self.techniques if technique.kind != "evolve"]

    @property
    def super_levels(self):
        levels = super().super_levels
        return levels if self.allowed_forms is None else [form for form in levels if form in self.allowed_forms]

    def _apply_stats(self):
        super()._apply_stats()
        self.max_hp = round(self.max_hp * self.level_hp)
        self.power *= self.level_power
        self.special_power *= self.level_power

    def grow(self, progress):
        """A new level: stronger, and healed."""
        self.level_hp, self.level_power = progress.hp_factor, progress.power_factor
        self._apply_stats()
        self.hp = self.max_hp
        self.ki = self.max_ki


class Fight:
    """A quest's fight going on."""

    def __init__(self, quest, step, foes, allies):
        self.quest, self.step = quest, step
        self.foes, self.allies = foes, allies
        self.elapsed = 0.0

    @property
    def over(self):
        if self.step.get("survive") and self.elapsed >= self.step["survive"]:
            return True
        until = self.step.get("until")
        boss = self.foes[0]
        if until and boss.hp <= boss.max_hp * until:
            return True
        return all(foe.hp <= 0 and (foe.faint_finished or getattr(foe, "vanished", False)) for foe in self.foes)


class Adventure:
    REGEN_PER_SECOND = 0.02
    AUTOSAVE_SECONDS = 15
    # Time a beaten enemy stays on the ground
    BODY_SECONDS = 1.2

    def __init__(self, game, progress):
        self.game = game
        self.progress = progress
        self.hero = None
        self.world = None
        self.fight = None
        self.dialogs = []
        self.card = None
        self.menu = None
        self.result = None
        self.toasts = Toasts()
        self.tracker = Tracker()
        self.pocket = Pocket()
        self.talk_rect = None
        self.since_save = 0.0
        # The step whose beginning was played, so that it is played once
        self.begun = None
        # A scene played on the map (story_cutscene.py), or None
        self.cutscene = None
        # The screen turning black or white (a scene's "fade"): {colour,
        # alpha, to, speed}, or None; it stays across steps until unfaded
        self.fade = None

    # ---- The screen fading (scenes) ------------------------------------------------------
    def fade_to(self, colour, seconds):
        """Towards colour (None: back to the world) in that many seconds."""
        alpha = self.fade["alpha"] if self.fade else 0.0
        if colour is None:
            if self.fade is None:
                return
            colour, to = self.fade["colour"], 0.0
        else:
            to = 255.0
        self.fade = {"colour": colour, "alpha": alpha, "to": to, "speed": 255.0 / max(0.05, seconds)}

    def fade_done(self):
        return self.fade is None or self.fade["alpha"] == self.fade["to"]

    def draw_fade(self, screen):
        """One frame of it, over the world."""
        fade = self.fade
        if fade is None:
            return
        step = fade["speed"] * timing.ticks() / timing.REFERENCE_FPS
        if fade["alpha"] < fade["to"]:
            fade["alpha"] = min(fade["to"], fade["alpha"] + step)
        else:
            fade["alpha"] = max(fade["to"], fade["alpha"] - step)
        if fade["alpha"] <= 0 and fade["to"] == 0:
            self.fade = None
            return
        cover = pygame.Surface(screen.get_size())
        cover.fill(fade["colour"])
        cover.set_alpha(round(fade["alpha"]))
        screen.blit(cover, (0, 0))

    @property
    def size(self):
        return self.game.resolution

    @property
    def locked_in(self):
        """During a quest's fight (or a scene) one does not leave."""
        return self.fight is not None or self.cutscene is not None

    @property
    def peaceful(self):
        """Whether the hero cannot fight here: a town (story_world.zone), and
        no quest's fight going on."""
        return self.fight is None and self.world is not None and \
            story_world.zone(self.world.current_map, self.progress) == story_world.PEACEFUL

    def tried_to_fight(self):
        """A fighting button pressed in a town: say why nothing happens
        (not more than once every few seconds)."""
        now = pygame.time.get_ticks()
        if now - getattr(self, "_told_peaceful", -10 ** 6) > 4000:
            self._told_peaceful = now
            self.toasts.add("No fighting in town", (200, 200, 210))

    @property
    def busy(self):
        """The world waits (someone speaks, a menu is open)."""
        return bool(self.dialogs or self.card or self.menu or self.result)

    # ---- Starting ----------------------------------------------------------------------
    def start(self):
        progress = self.progress
        fresh = progress.map is None
        place = progress.map if not fresh and story_world.map_built(progress.map) else progress.arc_data["start"]
        self.build(place, progress.position if place == progress.map else None)
        if progress.hp:
            self.hero.hp = min(self.hero.max_hp, progress.hp)
        if fresh:
            self.show_arc()
        self.begin_step()

    def build(self, place, position=None):
        """The world around the hero the story gives, on that map."""
        name, form, forms = self.progress.hero_now()
        self.hero = StoryHero(name, self.progress, forms)
        self.game.character = self.hero
        self.fight = None
        self.cutscene = None
        self.world = self.game.map_manager = StoryWorld(self.game.screen, self.hero, self, place)
        if form:
            epic.start_in_form(self.hero, form)
        game_map = self.world.get_map()
        self.world._place(game_map.spot(position) if position else game_map.start)
        self.world.populate(game_map)
        self.entered(game_map)
        self.game.play_music(self.world.current_music)
        if self.coop is not None:
            self.coop.attach(self)  # the other player's fighter is there too

    @property
    def coop(self):
        """The story mode for 2 players, played as its host (coop.CoopHost),
        or None."""
        coop = getattr(self.game, "coop", None)
        return coop if getattr(coop, "role", None) == "host" else None

    def show_arc(self):
        arc = self.progress.arc_data
        self.card = ArcCard(self.size, f"Arc {self.progress.arc + 1}", arc["title"], arc.get("text", ""),
                            self.progress.hero_now()[0])

    # ---- What is said -------------------------------------------------------------------
    def say(self, lines, then=None):
        if lines:
            self.dialogs.append(StoryDialog(self.size, lines, then))
        elif then:
            if self.dialogs:  # after what is being said
                self.dialogs.append(StoryDialog(self.size, [], then))
            else:
                then()

    def advance_dialogs(self):
        """Drop what was said, and do what comes after it."""
        while self.dialogs and self.dialogs[0].done:
            dialog = self.dialogs.pop(0)
            if dialog.on_done:
                dialog.on_done()

    # ---- Quests -------------------------------------------------------------------------
    def begin_step(self):
        """The main quest's current step starts."""
        progress = self.progress
        step = progress.step_data
        if step is None:
            return
        key = (progress.arc, progress.step)
        if self.begun == key:
            return
        self.begun = key
        if step.get("become"):
            become = step["become"]
            progress.hero = become.get("hero", progress.hero_now()[0])
            progress.form = become.get("form")
            progress.forms = become.get("forms")
        warp = step.get("warp")
        if step.get("become") or warp:
            place = warp if warp and story_world.map_built(warp) else self.world.current_map
            here = list(self.hero.feet.midbottom) if place == self.world.current_map else None
            self.build(place, here)
        else:
            # Whoever and whatever the step needs is there now
            self.world.populate(self.world.get_map())
        self.save()
        if step["do"] == "scene" and step.get("acts"):
            self.say(step.get("say"), lambda: self.start_cutscene(step))
        elif step["do"] == "scene":
            self.say(step.get("say"), lambda: self.complete(None))
        elif step["do"] in ("go", "kill", "collect"):
            self.say(step.get("say"), self.check_place)
        else:
            self.check_place()

    def start_cutscene(self, step):
        def done():
            self.cutscene = None
            self.complete(None)
        self.game.release_input()
        self.cutscene = Cutscene(self, step["acts"], done)

    def check_place(self):
        """Steps that are done, or start, just by being somewhere."""
        if self.fight or self.dialogs or self.result or self.cutscene:
            return
        here = self.world.current_map
        for quest, step, count in list(self.progress.steps()):
            if step["do"] == "go" and step["map"] == here:
                self.complete(quest)
                return
            if step["do"] == "fight" and step["map"] == here:
                self.say(step.get("say"), lambda q=quest, s=step: self.start_fight(q, s))
                return
            if step["do"] in ("kill", "collect") and count >= step["n"]:
                self.complete(quest)
                return

    def count(self, do, what, where, amount=1):
        """Something a step counts happened (an enemy beaten, a thing found)."""
        progress = self.progress
        for quest, step, _ in list(progress.steps()):
            wanted = step.get("kind") if do == "kill" else step.get("item")
            if step["do"] != do or wanted != what or (step.get("map") and step["map"] != where):
                continue
            if quest is None:
                progress.count += amount
                value = progress.count
            else:
                progress.quests[quest["id"]]["count"] += amount
                value = progress.quests[quest["id"]]["count"]
            if value >= step["n"]:
                self.complete(quest)

    def complete(self, quest):
        """A step is done: what is said, what is given, and the next one."""
        step = self.progress.step_data if quest is None else \
            quest["steps"][self.progress.quests[quest["id"]]["step"]]
        for item, amount in (step.get("take") or {}).items():
            self.progress.add(item, -amount)
        # The step moves on at once (it cannot be done twice), the rest
        # follows what is said
        progress = self.progress
        if quest is None:
            progress.count = 0
            last = progress.step + 1 >= len(progress.arc_data["steps"])
            if not last:
                progress.step += 1
            self.say(step.get("after"), lambda: self._after(quest, step, last))
        else:
            state = progress.quests[quest["id"]]
            state["count"] = 0
            last = state["step"] + 1 >= len(quest["steps"])
            if last:
                del progress.quests[quest["id"]]
                progress.done.append(quest["id"])
            else:
                state["step"] += 1
            self.say(step.get("after"), lambda: self._after(quest, step, last))

    def _after(self, quest, step, last):
        self.give(step.get("give"))
        if quest is not None:
            if last:
                self.toasts.add(f"Quest done: {quest['title']}", GOLD)
                sfx.play("victory", 0.5)
                self.give(quest.get("reward"))
            self.begin_side_step(quest)
            return
        if last:
            self.next_arc()
        else:
            self.begin_step()

    def next_arc(self):
        progress = self.progress
        if progress.finished:
            return
        if progress.arc + 1 >= len(story.arcs()):
            progress.finished = True
            self.card = ArcCard(self.size, "The End", "Thank you for playing!",
                                "The world is yours: side quests and secret bosses remain.", progress.hero_now()[0])
            self.world.populate(self.world.get_map())
            self.save()
            return
        progress.arc += 1
        self.fade = None  # (a new story: the screen comes back)
        progress.step = progress.count = 0
        progress.hero = progress.form = progress.forms = None
        progress.hp = None
        self.build(progress.arc_data["start"])
        self.show_arc()
        self.begin_step()

    def give(self, what):
        if not what:
            return
        for item, amount in what.items():
            if item == "xp":
                self.gain_xp(amount)
            elif item == "zeni":
                self.progress.zeni += amount
                self.toasts.add(f"+{amount} zeni", (250, 210, 60), "zeni")
            else:
                self.progress.add(item, amount)
                self.toasts.add(f"{story.item_name(item)} x{amount}: in your pocket (B)", item=item)
                self.pocket.catch(item, (self.size[0] // 2, self.size[1] // 2))

    def gain_xp(self, amount):
        gained = self.progress.gain_xp(amount)
        self.toasts.add(f"+{amount} XP", (170, 215, 255))
        if gained:
            self.hero.grow(self.progress)
            self.toasts.add(f"Level {self.progress.level}! HP and strength up", GOLD)
            sfx.play("victory", 0.6)

    # ---- People -------------------------------------------------------------------------
    def offer_of(self, person):
        """The side quest someone has to give now, or None."""
        progress = self.progress
        for quest in story.side_quests():
            if quest["giver"] == person.who and quest["map"] == self.world.current_map \
                    and quest["id"] not in progress.done and quest["id"] not in progress.quests \
                    and quest.get("from", 0) <= progress.arc <= quest.get("to", 999) \
                    and (not quest.get("finished") or progress.finished):
                return quest
        return None

    def awaited(self, person):
        """(quest, step) of the step that asks to talk to this person."""
        for quest, step, _ in self.progress.steps():
            if step["do"] == "talk" and step["who"] == person.who and step["map"] == self.world.current_map:
                return quest, step
        return None

    def can_talk(self):
        """Who the attack button talks to now, or None: nobody near, or an
        enemy fighting the hero (then it attacks)."""
        if self.busy or self.fight or self.cutscene or self.world.transitioning or self.hero.hp <= 0:
            return None
        if any(npc.combat_engaged and npc.hp > 0 and npc.team != HEROES for npc in self.world.get_map().npcs):
            return None
        return self.world.person_near()

    def talk(self):
        if self.busy or self.fight or self.cutscene or self.world.transitioning or self.hero.hp <= 0:
            return
        person = self.world.person_near()
        if person is None:
            return
        person.face(self.hero.feet.center)
        self.hero.facing = story_world_direction(self.hero, person)
        self.hero.face_idle()
        awaited = self.awaited(person)
        if awaited:
            quest, step = awaited
            self.say(step.get("say"), lambda: self.complete(quest))
            return
        offer = self.offer_of(person)
        if offer:
            self.say(offer["say"], lambda: self.accept(offer))
            return
        lines = [(entry if isinstance(entry, list) else [person.who, entry]) for entry in person.lines]
        if person.info.get("rest"):
            self.say(lines or [[person.who, "You look tired. Rest a little."]], self.rest)
        elif person.info.get("shop"):
            self.say(lines or [[person.who, "Welcome! Take a look."]],
                     lambda: setattr(self, "menu", StoryMenu(self.size, self, person.info["shop"])))
        else:
            self.say(lines or [[person.who, "..."]])

    def accept(self, quest):
        self.progress.quests[quest["id"]] = {"step": 0, "count": 0}
        self.toasts.add(f"New quest: {quest['title']}", (150, 230, 150))
        self.begin_side_step(quest)

    def begin_side_step(self, quest):
        """A side quest's current step starts (or the quest is over)."""
        state = self.progress.quests.get(quest["id"])
        warp = quest["steps"][state["step"]].get("warp") if state else None
        if warp and story_world.map_built(warp) and warp != self.world.current_map:
            self.world.go(warp)
        else:
            self.world.populate(self.world.get_map())
        self.save()
        if not self.world.transitioning:
            self.check_place()

    def rest(self):
        self.hero.hp, self.hero.ki = self.hero.max_hp, self.hero.max_ki
        self.toasts.add("HP and KI restored", (150, 230, 150))
        self.save()

    def picked_up(self, pickup):
        if pickup.key and pickup.key in self.progress.taken:
            return
        if pickup.key:
            self.progress.taken.append(pickup.key)
        if pickup.item == "zeni":
            self.progress.zeni += pickup.count
            self.toasts.add(f"+{pickup.count} zeni", (250, 210, 60), "zeni")
        else:
            self.progress.add(pickup.item, pickup.count)
            self.toasts.add(f"{story.item_name(pickup.item)}: in your pocket (B)", item=pickup.item)
            to_screen = self.world.get_group()._map_layer.translate_rect
            self.pocket.catch(pickup.item, pygame.Rect(to_screen(pickup.rect)).center)
        sfx.play("confirm")
        self.count("collect", pickup.item, self.world.current_map)

    def use(self, item):
        """Use something of the bag; returns what to tell."""
        hero = self.hero
        if not self.progress.has(item) or item not in story.ITEMS or hero.hp <= 0:
            return ""
        if item in ("senzu", "herb") and hero.hp >= hero.max_hp and (item == "herb" or hero.ki >= hero.max_ki):
            return "You are in full health."
        if item == "energy" and hero.ki >= hero.max_ki:
            return "Your KI is full."
        self.progress.add(item, -1)
        if item == "senzu":
            hero.hp, hero.ki = hero.max_hp, hero.max_ki
        elif item == "herb":
            hero.hp = min(hero.max_hp, hero.hp + hero.max_hp / 2)
        else:
            hero.ki = hero.max_ki
        sfx.play("powerup", 0.5)
        return f"{story.ITEMS[item][0]} used."

    def use_now(self, item):
        """From the pocket on the screen, in the middle of the action."""
        if not self.progress.has(item):
            self.toasts.add(f"No {story.item_name(item)} in your pocket", (200, 170, 170), item)
            return
        told = self.use(item)
        if told:
            self.toasts.add(told, item=item)

    def quick_heal(self):
        self.use_now("herb" if self.progress.has("herb") or not self.progress.has("senzu") else "senzu")

    # ---- Places --------------------------------------------------------------------------
    def entered(self, game_map):
        region = story_world.region_of(game_map.id)
        if region not in self.progress.regions:
            self.progress.regions.append(region)
        self.toasts.add(story_world.map_name(game_map.id), (200, 215, 255))

    def destinations(self):
        """[(region, its entry, why one cannot fly there or None)]"""
        here = story_world.map_info(self.world.current_map)
        regions = story_world.world()["regions"]
        found = []
        # Where one has been, and wherever a quest sends the player
        known = {*self.progress.regions, *(story_world.region_of(step["map"])
                                           for _, step, _ in self.progress.steps() if step.get("map"))}
        for region, info in regions.items():
            if not story_world.map_built(info["hub"]):
                continue
            if info.get("arc", 0) > self.progress.arc and region not in known:
                continue
            away = info["planet"] != regions[here["region"]]["planet"]
            # Other worlds are only known once seen (or the story is over)
            if away and region not in known and not self.progress.finished:
                continue
            reason = None
            if region == here["region"] and self.world.current_map == info["hub"]:
                reason = "You are here"
            elif self.locked_in:
                reason = "Not during a fight"
            elif away and not self.progress.finished:
                reason = "Too far to fly"
            elif here.get("inside"):
                reason = "Go outside to fly"
            found.append((region, info, reason))
        return found

    def fly(self, region):
        if self.locked_in or self.world.transitioning:
            return
        sfx.play("teleport")
        self.world.go(story_world.world()["regions"][region]["hub"])

    def target(self):
        """(map, person or None) the main quest, or else a side one, sends
        the player to."""
        for _, step, _ in self.progress.steps():
            if step.get("map"):
                return step["map"], step.get("who") if step["do"] == "talk" else None
        return None, None

    # ---- Fights ----------------------------------------------------------------------------
    def fight_here(self, name):
        """Whether a quest's fight takes place on this map now."""
        return any(step["do"] == "fight" and step["map"] == name for _, step, _ in self.progress.steps())

    def start_fight(self, quest, step):
        world = self.world
        game_map = world.get_map()
        for fighter in list(game_map.npcs):
            world.remove(game_map, fighter)
        if step.get("at"):
            # Where the fight happens on the map (away from who watches)
            world._place(game_map.spot(game_map.local_point(step["at"]), [], 4))
        for who, point in step.get("watchers", ()):
            # Who watches the fight from there (Frieza and King Cold, while
            # their soldiers fight)
            watcher = world._add_folk(game_map, who, game_map.local_point(point), {"who": who}, [])
            if watcher is not None:
                watcher.face(self.hero.feet.center)
        spots = game_map.around(self.hero.feet.midbottom, 110, len(step["foes"]), [self.hero.body])
        foes = []
        for (name, options), spot in zip(step["foes"], spots):
            foe = world.add_enemy(game_map, name, spot, options=options)
            # As the story calls it (each of Frieza's forms is "Frieza")
            foe.bar_label = story.person_name(name)
            if options.get("form"):
                epic.start_in_form(foe, options["form"])
            if options.get("stronger"):
                self.as_strong_as_hero(foe, float(options["stronger"]))
            foes.append(foe)
        if step.get("finisher"):
            foes[0].finisher = step["finisher"]
            # "one_shot": that technique beats it in one hit
            foes[0].finisher_kills = bool(step.get("one_shot"))
        allies_wanted = list(step.get("allies", ()))
        if self.coop is not None:
            # The other player plays that one
            replaced = self.coop.replaced_ally(step)
            if replaced is not None:
                del allies_wanted[replaced]
            self.coop.revive()
        allies = [world.add_ally(game_map, name, form) for name, form in allies_wanted]
        for ally in allies:
            # As in an Epic Fight: a little weaker, so they cannot win it alone
            epic.strengthen(ally, epic.ALLY_STRENGTH, health=False)
            epic.lock_form(ally)
        self.fight = Fight(quest, step, foes, allies)
        self.hero.hp, self.hero.ki = self.hero.max_hp, self.hero.max_ki
        become = step.get("become") or {}
        if become.get("keep_form") and become.get("form"):
            # The whole fight in that form (no going back, no ki burnt)
            if self.hero.form != become["form"]:
                epic.start_in_form(self.hero, become["form"])
            self.hero.stays_super = True
        track = step.get("music")
        if track:
            self.game.play_music(PathManager.soundtrack(track))

    def as_strong_as_hero(self, foe, times):
        """A boss times as strong as the hero ("stronger" in a fight's foe):
        times the hero's health, and times the hits the hero would land as an
        NPC (a fighter of the same kind, at the hero's level)."""
        from npc import SaiyanNPC
        twin = SaiyanNPC(0, 0, False, self.hero.character_name, 0, [], team=HEROES)
        level = self.progress.power_factor
        foe.power = twin.power
        foe.special_power = twin.special_power
        foe.attack_damage = times * twin.attack_damage * level
        foe.technique_damage = times * getattr(twin, "technique_damage", 1.0) * level
        foe.max_hp = round(times * self.hero.max_hp)
        foe.hp = foe.max_hp
        foe.damage_taken = twin.damage_taken

    def end_fight(self):
        fight, self.fight = self.fight, None
        game_map = self.world.get_map()
        self.world.combat.clear_effects()
        for fighter in (*fight.foes, *fight.allies):
            self.world.remove(game_map, fighter)
        self.hero.hp, self.hero.ki = self.hero.max_hp, self.hero.max_ki
        self.gain_xp(round(sum(40 + foe.max_hp / 8 for foe in fight.foes)))
        if fight.step.get("music"):
            self.game.play_music(self.world.current_music)
        if self.coop is not None:
            self.coop.revive()
        self.complete(fight.quest)

    def retry(self):
        """Knocked out: the hero gets up where the map starts (a quest's
        fight starts again)."""
        self.result = None
        self.build(self.world.current_map)
        if self.coop is not None:
            self.coop.revive()
        self.game.release_input()
        self.check_place()

    # ---- Each frame -----------------------------------------------------------------------
    def tick(self):
        """After the world moved one frame."""
        seconds = timing.ticks() / timing.REFERENCE_FPS
        hero, world = self.hero, self.world
        game_map = world.get_map()
        if hero.hp <= 0:
            if hero.faint_finished and self.result is None:
                self.result = ResultScreen(self.size, victory=False)
                sfx.play("ko")
            return
        if self.cutscene is not None:
            self.cutscene.update()
            return
        if self.fight is not None:
            self.fight.elapsed += seconds
            if self.fight.over:
                self.end_fight()
                return
        else:
            fighting = any(npc.combat_engaged and npc.hp > 0 for npc in game_map.npcs)
            if not fighting:
                hero.hp = min(hero.max_hp, hero.hp + hero.max_hp * self.REGEN_PER_SECOND * seconds)
            if not world.transitioning:
                self.check_place()
        self._beaten(game_map, seconds)
        self.since_save += seconds
        if self.since_save > self.AUTOSAVE_SECONDS and self.fight is None:
            self.save()

    def _beaten(self, game_map, seconds):
        """Wild enemies knocked out: what they leave, then they go."""
        for npc in list(game_map.npcs):
            if npc.hp > 0 or not getattr(npc, "wild", False):
                continue
            if getattr(npc, "down_for", None) is None:
                npc.down_for = 0.0
                kind = npc.character_name
                self.gain_xp(round(6 + npc.max_hp / 10))
                self._drop(game_map, npc)
                self.count("kill", kind, game_map.id)
                if self.world.get_map() is not game_map or npc not in game_map.npcs:
                    return  # that was the last one: the story moved on
            npc.down_for += seconds
            if npc.down_for > self.BODY_SECONDS and npc.faint_finished:
                self.world.remove(game_map, npc)

    def _drop(self, game_map, npc):
        # From what it is, not from luck alone: the same for everyone who plays
        roll = (npc.rect.x * 7 + npc.rect.y * 13 + npc.max_hp) % 100
        if roll < 14:
            pickup = Pickup("herb", npc.rect.midbottom)
        elif roll < 24:
            pickup = Pickup("energy", npc.rect.midbottom)
        elif roll < 80:
            pickup = Pickup("zeni", npc.rect.midbottom, count=5 + npc.max_hp // 12)
        else:
            return
        pickup.life = 60 * 20
        self.world.add_pickup(game_map, pickup)

    def save(self):
        self.since_save = 0.0
        progress = self.progress
        if self.world is not None and self.hero is not None:
            progress.map = self.world.current_map
            progress.position = list(self.hero.feet.midbottom)
            progress.hp = self.hero.hp if self.hero.hp > 0 else None
        progress.save()

    # ---- Over the world ---------------------------------------------------------------------
    def draw_markers(self, screen, to_screen):
        """Who has something to say, where the exits lead, the way to go."""
        game_map = self.world.get_map()
        now = pygame.time.get_ticks()
        bob = round(3 * math.sin(now / 160))
        mark_font = cached_font(34)
        for person in game_map.folk:
            mark = None
            if self.awaited(person):
                mark, colour = "!", GOLD
            elif self.offer_of(person):
                mark, colour = "?", (150, 230, 150)
            if mark:
                spot = pygame.Rect(to_screen(person.rect))
                label = mark_font.render(mark, True, colour)
                back = mark_font.render(mark, True, (20, 20, 30))
                place = label.get_rect(midbottom=(spot.centerx, spot.top - 2 + bob))
                for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                    screen.blit(back, place.move(dx, dy))
                screen.blit(label, place)
        if self.busy:
            return
        small = cached_font(24)
        feet = self.hero.feet.center
        for rect, target, _ in game_map.exits:
            if math.dist(rect.center, feet) < 70 + max(rect.width, rect.height) / 2:
                spot = pygame.Rect(to_screen(rect))
                label = small.render(story_world.map_name(target), True, (255, 255, 255))
                place = label.get_rect(midbottom=(spot.centerx, spot.top - 4))
                place.clamp_ip(screen.get_rect().inflate(-20, -20))
                plate = pygame.Surface(place.inflate(12, 6).size, pygame.SRCALPHA)
                plate.fill((10, 14, 30, 180))
                screen.blit(plate, place.inflate(12, 6))
                screen.blit(label, place)
        self._draw_arrow(screen, to_screen)

    def _draw_arrow(self, screen, to_screen):
        goal, who = self.target()
        if goal is None or self.fight or self.cutscene:
            return
        game_map = self.world.get_map()
        point = self.world.way_to(goal)
        if goal == self.world.current_map:
            person = next((p for p in game_map.folk if p.who == who), None)
            point = person.feet.center if person else None
            if point is None:
                # The thing to pick up, or the enemy to beat, closest
                step = next(step for _, step, _ in self.progress.steps() if step.get("map") == goal)
                near = [p.rect.center for p in game_map.pickups if p.item == step.get("item")]
                near += [n.feet.center for n in game_map.npcs if n.hp > 0 and n.character_name == step.get("kind")]
                point = min(near, key=lambda p: math.dist(p, self.hero.feet.center), default=None)
        if point is None:
            return
        feet = self.hero.feet.center
        if math.dist(point, feet) < 45:
            return
        angle = math.atan2(point[1] - feet[1], point[0] - feet[0])
        center = pygame.Rect(to_screen(self.hero.rect)).center
        radius = 78 + 4 * math.sin(pygame.time.get_ticks() / 180)
        tip = (center[0] + math.cos(angle) * radius, center[1] + math.sin(angle) * radius)
        wing = [(tip[0] + math.cos(angle + turn) * 18, tip[1] + math.sin(angle + turn) * 18) for turn in (2.5, -2.5)]
        pygame.draw.polygon(screen, GOLD, [tip, *wing])
        pygame.draw.polygon(screen, (60, 40, 0), [tip, *wing], 2)

    def hud_lines(self):
        """(The objectives shown at the top, a hint under them.)"""
        lines = [story.step_text(step, count) for _, step, count in self.progress.steps()]
        hint = None
        if self.fight is not None:
            lines = [self.fight.step.get("text", "Fight!")]
            if self.fight.step.get("survive"):
                left = max(0, math.ceil(self.fight.step["survive"] - self.fight.elapsed))
                hint = f"{left} s left"
        else:
            goal, _ = self.target()
            if goal and goal != self.world.current_map:
                place = story_world.map_name(goal)
                far = story_world.route(self.world.current_map, goal) is None
                hint = f"Fly to {self.region_name(goal)} (Tab: map)" if far else f"Go to: {place}"
        return lines, hint

    def draw_hud(self, screen):
        lines, hint = self.hud_lines()
        self.tracker.draw(screen, lines[:3], hint)
        hud = self.world.combat.hud
        self.pocket.draw(screen, self.progress, hud.ally_panel_top() + 24 * len(self.world.combat.allies) + 4)
        self.toasts.draw(screen, self.tracker.rect.bottom + 8)
        self.talk_rect = None
        person = self.can_talk()
        if person is not None:
            font = cached_font(max(24, round(screen.get_height() * 0.042)))
            button = "A" if self.game.gamepad.active else "/".join(self.game.controls.key_names("attack")) or "T"
            label = font.render(f"[{button}]  Talk to {person.name}", True, (255, 255, 255))
            rect = label.get_rect(midbottom=(screen.get_width() // 2, screen.get_height() - 26)).inflate(34, 18)
            plate = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(plate, (16, 20, 38, 215), plate.get_rect(), border_radius=10)
            screen.blit(plate, rect)
            pygame.draw.rect(screen, GOLD, rect, 2, border_radius=10)
            screen.blit(label, label.get_rect(center=rect.center))
            self.talk_rect = rect

    @staticmethod
    def region_name(place):
        return story_world.world()["regions"][story_world.region_of(place)]["name"]

    def resize(self, size):
        for part in (*self.dialogs, self.card, self.menu, self.result):
            if part is not None:
                part.resize(size)


_fonts = {}


def cached_font(size):
    """Fonts are slow to make (each frame was too slow on a phone). Kept
    until pygame quits (a font of before would crash it once started again)."""
    if not _fonts:
        pygame.register_quit(_fonts.clear)
    if size not in _fonts:
        _fonts[size] = pygame.font.Font(None, size)
    return _fonts[size]


def story_world_direction(hero, person):
    from npc_ai import direction_to
    return direction_to(hero.feet.center, person.feet.center)


class StoryPlay:
    """The story mode's screen logic, shared with scenes.AdventureScene."""

    def __init__(self, game):
        self.game = game
        self.adventure = None
        self.choice = None

    def open(self):
        """From the main menu: go on with the saved game, or a new one."""
        saved = story.load()
        self.adventure = None
        self.choice = StartChoice(self.game.resolution, saved) if saved is not None else None
        if saved is None:
            self.begin(story.Progress())

    def begin(self, progress):
        self.choice = None
        self.adventure = Adventure(self.game, progress)
        self.adventure.start()

    def leave(self):
        if self.adventure is not None:
            self.adventure.save()
        self.adventure = None
        self.choice = None

    def frame(self, events, paused):
        """Returns "menu" to go back to the main menu."""
        game = self.game
        if self.choice is not None:
            screen = game.screen
            screen.blit(game.menu.menu_image, (0, 0))
            if not paused:
                self.choice.process(events)
            self.choice.draw(screen)
            choice, progress = self.choice.choice, self.choice.progress
            if choice == "continue":
                self.begin(progress)
            elif choice == "new":
                self.begin(story.Progress())
            elif choice == "back":
                return "menu"
            return None
        adventure = self.adventure
        if adventure.result is not None:
            game.play_frame([], True)
            answer = None if paused else adventure.result.process(events)
            adventure.result.draw(game.screen)
            if answer == "retry":
                adventure.retry()
            elif answer == "menu":
                return "menu"
            return None
        if adventure.busy:
            self._overlay(events, paused)
            return None
        if adventure.cutscene is not None:
            game.play_frame([], paused)  # (no input: see Game.input_locked)
            if not paused and not adventure.busy:
                adventure.tick()
            adventure.draw_hud(game.screen)
            return None
        if not paused:
            events = self._taps(events)
        if adventure.busy:
            self._overlay([], paused)
            return None
        game.play_frame(events, paused)
        if not paused and not adventure.busy:
            adventure.tick()
        adventure.draw_hud(game.screen)
        return None

    def _overlay(self, events, paused):
        """Someone speaks, a card or the menu: the world waits behind."""
        game, adventure = self.game, self.adventure
        game.play_frame([], True)
        adventure.draw_hud(game.screen)
        events = [] if paused else events
        if adventure.card is not None:
            adventure.card.draw(game.screen)
            adventure.card.process(events)
            if adventure.card.done:
                adventure.card = None
                game.release_input()
        elif adventure.dialogs:
            adventure.dialogs[0].process(events)
            adventure.dialogs[0].draw(game.screen)
            if adventure.dialogs[0].done:
                adventure.advance_dialogs()
                game.release_input()
        elif adventure.menu is not None:
            adventure.menu.process(events)
            if adventure.menu.closed:
                adventure.menu = None
                game.release_input()
            else:
                adventure.menu.draw(game.screen)

    def _taps(self, events):
        """The keys and taps that are the story's own; returns the others."""
        game, adventure = self.game, self.adventure
        if adventure.world.transitioning or adventure.hero.hp <= 0:
            return events
        kept = []
        for event in events:
            if event.type == pygame.KEYDOWN and event.key in MENU_KEYS:
                adventure.menu = StoryMenu(game.resolution, adventure)
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                adventure.quick_heal()
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_b:
                adventure.menu = StoryMenu(game.resolution, adventure, tab="Pocket")
                continue
            if event.type == pygame.KEYDOWN and event.key in adventure.pocket.KEYS:
                adventure.use_now(adventure.pocket.SLOTS[adventure.pocket.KEYS[event.key]])
                continue
            position = tap_position(event, game.resolution)
            if position is not None and adventure.pocket.bag_rect.collidepoint(position):
                adventure.menu = StoryMenu(game.resolution, adventure, tab="Pocket")
                continue
            slot = next((item for item, rect in adventure.pocket.slot_rects.items()
                         if position is not None and rect.collidepoint(position)), None)
            if slot is not None:
                adventure.use_now(slot)
                continue
            if position is not None and adventure.tracker.rect.collidepoint(position):
                adventure.menu = StoryMenu(game.resolution, adventure)
                continue
            if position is not None and adventure.talk_rect is not None \
                    and adventure.talk_rect.collidepoint(position):
                adventure.talk()
                continue
            kept.append(event)
        return kept

    def resize(self, size):
        if self.choice is not None:
            self.choice.resize(size)
        if self.adventure is not None:
            self.adventure.resize(size)
