"""The rules of a fight: who can hit whom, how hard, the player's punches
and special techniques (with charging), the effects flying around, ki.

Each frame, update() runs the fight: the player's attack, then every NPC's
turn, decided by its brain (npc_ai.py). What is drawn on top of the map
(bars, team panels) is the HUD's (hud.py).
"""

import math

import pygame

import roster
import sfx
from character import DIRECTION_VECTORS
from contact import character_touches
from damage_numbers import DamageNumbers
from contact import touches
from effects import Aura, Beam, ChargeGlow, Explosion, ExplosionCharge, Projectile, build_effect, effect_origin
from evolution import Defusion, Evolution
from hud import CombatHud
from movement import free_from_walls, solid_bodies
from npc import HEROES
from npc_ai import NpcBrain, direction_to, forward_lateral
from utils import timing


class CombatSystem:
    # Melee reach in map pixels between the two characters' feet, the same
    # for the player and the NPCs: bodies (15-25 px wide) nearly touch
    ATTACK_RANGE = 22
    ATTACK_LATERAL_TOLERANCE = 8
    # Sprites up to this wide count as ordinary bodies; a bigger one (Broly)
    # adds this share of the extra width to the reach, for hitting him and
    # for his own hits, so fighters touching him can hit and be hit
    STANDARD_BODY_WIDTH = 32
    BIG_BODY_REACH = 0.4
    # One punch or kick per button press, at most one every
    # Character.ATTACK_COOLDOWN_MS (the pace NPCs strike at too)
    PLAYER_ATTACK_DAMAGE = 15
    KI_REGEN_PER_SECOND = 12
    NPC_KI_REGEN_PER_SECOND = 6
    # Super Saiyan punches, kicks and techniques do twice the damage (SSJ3
    # even more); a powered-up NPC gets a smaller boost, so story fights
    # stay winnable
    SUPER_DAMAGE_MULTIPLIER = 2.0
    SUPER_3_DAMAGE_MULTIPLIER = 2.5
    NPC_SUPER_DAMAGE_MULTIPLIER = 1.5
    # Ki drained per second by each Super Saiyan level: very slow (a full
    # bar keeps SSJ going for about 100 s), a little more for SSJ3
    SUPER_KI_DRAIN_PER_SECOND = {"ssj": 1, "ssj2": 1.5, "ssj3": 2, "ssjb": 2}

    def __init__(self, player, screen_size):
        self.player = player
        # The aura around each fighter transforming (id -> effects.Aura),
        # and whether each was powered up last frame
        self.auras = {}
        self.was_powered = {}
        self.screen_size = screen_size
        self.last_update_ms = pygame.time.get_ticks()
        self.last_player_attack_ms = self.last_update_ms - player.ATTACK_COOLDOWN_MS
        # True when the last update() started a player attack
        self.player_swung = False
        # Special techniques: the selected one, when each was last used, the
        # effects on screen (and those added this frame, for the map to draw)
        self.selected_technique = 0
        self.last_technique_ms = {}
        self.effects = []
        self.new_effects = []
        # Called with (user, technique id, direction, origin, power) when the
        # player or one of his allies releases one (online play shows it to
        # the opponent)
        self.on_technique = None
        # The story mode for 2 players: everyone's techniques are told (the
        # enemies' too), not only the heroes'
        self.share_techniques = False
        # A technique being charged (button held), see start_special
        self.charge = None
        # The energy NPCs are gathering (see _start_npc_charge)
        self.npc_charges = []
        # As of the last update: who the player's side can hit (targets),
        # the player's side (heroes), everyone on the field and the walls
        self.targets = []
        self.heroes = [player]
        self.fighters = [player]
        self.collisions = []
        self.ai = NpcBrain(self)
        self.hud = CombatHud(self)
        self.damage_numbers = DamageNumbers()

    def update(self, npcs, collisions, player_attacking=False, opponents=(), partners=()):
        """One frame of combat. npcs are fought by their brains (npc_ai.py):
        enemies fight the player and his allies, allies (team HEROES) fight
        the enemies. opponents (online players) are only targets for the
        player's hits."""
        now = pygame.time.get_ticks()
        elapsed_seconds = max(0, now - self.last_update_ms) / 1000
        self.last_update_ms = now
        self._update_ki(npcs, elapsed_seconds)
        enemies = [npc for npc in npcs if npc.team != HEROES]
        allies = [npc for npc in npcs if npc.team == HEROES]
        # What the player, and his allies' and his techniques, can hit
        self.targets = [*enemies, *opponents]
        self.collisions = collisions
        # partners: the other player of the story mode for 2 players (its own
        # game moves it): on the heroes' side, the enemies go for it too
        self.heroes = [self.player, *allies, *partners]
        # Everyone on the field: their bodies block each other
        self.fighters = [self.player, *npcs, *opponents, *partners]
        self._update_charge()
        self._update_npc_charges(now)
        self._update_auras()
        self._update_effects()
        self._end_fusions([self.player, *npcs], now)

        self.player_swung = False
        self.player.update_knockback(collisions, solid_bodies(self.fighters, self.player))
        if self.player.hp <= 0:
            self.player.faint()
        elif player_attacking:
            self._player_attack(self.targets, now)

        for npc in tuple(npcs):
            self.ai.update(npc, now, collisions)
        self._explode_knocked_out(npcs)
        # Nobody stays in a wall, however it got there
        for fighter in (self.player, *npcs):
            if fighter.hp > 0 and not fighter.scripted:
                free_from_walls(fighter, collisions, solid_bodies(self.fighters, fighter))
        self.damage_numbers.tick()

    # Fighters that blow up when knocked out instead of falling (and vanish)
    EXPLODING = ("cell_jr",)

    def _explode_knocked_out(self, npcs):
        """A knocked-out Cell Jr. explodes and disappears (the map stops
        drawing a fighter once it has vanished); it still counts as beaten."""
        for npc in npcs:
            if npc.hp > 0 or getattr(npc, "vanished", False) or npc.character_name not in self.EXPLODING:
                continue
            npc.vanished = True
            npc.faint_finished = True
            npc.action = None
            self.add_effect(Explosion(npc.rect.center, size=max(40, npc.rect.height * 1.6)))
            sfx.play("explode")
    def _update_auras(self):
        """A fighter starting a Super Saiyan transformation (or powering up
        when it is always one, or entering the fight as one for good) gets
        the golden aura, with its sound."""
        auras, powered = self.auras, self.was_powered
        for fighter in self.fighters:
            key = id(fighter)
            aura = auras.get(key)
            if aura is not None and aura.done:
                del auras[key]
                aura = None
            action = fighter.action
            transforming = action is not None and action["name"] == "transform"
            # A Super Saiyan for good (Majin Vegeta) flares up as the fight starts
            first = (fighter.powered_up and not roster.stays_super(fighter.character_name), False)
            was_powered, was_transforming = powered.get(key, first)
            powered[key] = (fighter.powered_up, transforming)
            starting = transforming and not was_transforming
            # Not at the end of a transformation, which had its aura already
            powering = fighter.powered_up and not was_powered and not transforming and not was_transforming
            if fighter.hp <= 0 or not (starting or powering):
                continue
            has_aura = roster.has_aura(fighter.character_name)
            painted = starting and (fighter.character_name, fighter.form) in Aura.PAINTED
            if aura is None and has_aura and not painted:
                aura = Aura(fighter, "transform" if starting else None, 50 if starting else 70)
                if not aura.done:
                    auras[key] = aura
                    self.add_effect(aura)
            if has_aura and fighter is not self.player:  # the player's goes on, see _aura_sound
                sfx.play("aura")
            sfx.play("powerup", 0.8)
            sfx.shout(fighter.character_name)
        self._aura_sound()

    def _aura_sound(self):
        """The aura's sound goes on as long as the player is transformed
        (asked for every frame: it stops by itself when the fight does)."""
        player = self.player
        transforming = player.action is not None and player.action["name"] == "transform"
        if player.hp > 0 and roster.has_aura(player.character_name) and (transforming or player.powered_up):
            sfx.keep_looping("aura", 1.0 if transforming else 0.5)

    def _update_ki(self, npcs, elapsed_seconds):
        """Ki comes back over time; a Super Saiyan burns it instead."""
        player = self.player
        if player.can_revert and roster.drains_ki(player.character_name):
            drain = self.SUPER_KI_DRAIN_PER_SECOND.get(player.form, 1)
            player.ki = max(0, player.ki - drain * elapsed_seconds)
            if player.ki <= 0:
                player.revert()
        else:
            player.ki = min(player.max_ki, player.ki + self.KI_REGEN_PER_SECOND * elapsed_seconds)
        for npc in npcs:
            npc.ki = min(npc.max_ki, npc.ki + self.NPC_KI_REGEN_PER_SECOND * elapsed_seconds)

    @property
    def allies(self):
        return self.heroes[1:]

    @property
    def enemies(self):
        return list(self.targets)

    # ---- Reach --------------------------------------------------------------------
    # Pixels between two bodies pressed together that a punch still covers
    BODY_CONTACT_SLACK = 4

    @classmethod
    def body_reach(cls, character):
        """Extra melee reach for a body bigger than the ordinary ones."""
        return max(0, character.rect.width - cls.STANDARD_BODY_WIDTH) * cls.BIG_BODY_REACH

    def reach(self, a, b, base=None):
        """How far apart a's and b's feet can be for a punch to land: at
        least as far as when their bodies are pressed together (a wide body,
        Dabura in his cape, could not come any closer)."""
        reach = (self.ATTACK_RANGE if base is None else base) + self.body_reach(a) + self.body_reach(b)
        pressed = (getattr(a, "body_width", 0) + getattr(b, "body_width", 0)) / 2 + self.BODY_CONTACT_SLACK
        return max(reach, pressed)

    def _is_in_attack_range(self, npc):
        """Whether the player's punch reaches npc (in front of him)."""
        player = self.player
        forward, lateral = forward_lateral(player.facing, player.feet.center, npc.feet.center)
        lateral_tolerance = (player.feet.width + npc.feet.width) / 2 + self.ATTACK_LATERAL_TOLERANCE
        return 0 <= forward <= self.reach(player, npc) and abs(lateral) <= lateral_tolerance

    # ---- Punches and kicks --------------------------------------------------------
    def _player_attack(self, npcs, now):
        """Strike once, if the player is free to: plays one punch or kick
        and hits the closest enemy in front, if there is one."""
        player = self.player
        if (
            now - self.last_player_attack_ms < player.ATTACK_COOLDOWN_MS
            or player.action is not None
        ):
            return

        self.last_player_attack_ms = now
        self.player_swung = True
        player.strike()

        # Only one the punch or kick really reaches (contact.py)
        reach = player.strike_frame()
        targets = [npc for npc in npcs if npc.hp > 0 and self._is_in_attack_range(npc)
                   and character_touches(player, npc, reach, lunge=self.ai.LUNGE)]
        if not targets:
            return
        target = min(targets, key=lambda npc: math.dist(player.rect.center, npc.rect.center))
        self._hit_target(target, self.PLAYER_ATTACK_DAMAGE * self.damage_multiplier(player),
                         player.feet.center, attacker=player)

    def damage_multiplier(self, attacker, special=False):
        """The attacker's attack (its punches and kicks) or, special, its
        special attack (its techniques) from Config/stats.json, times its
        Super Saiyan bonus."""
        power = getattr(attacker, "special_power", 1.0) if special else getattr(attacker, "power", 1.0)
        return power * self._super_multiplier(attacker)

    def _super_multiplier(self, attacker):
        if not attacker.powered_up:
            return 1
        if attacker is self.player:
            if attacker.form == attacker.SUPER_3_FORM:
                return self.SUPER_3_DAMAGE_MULTIPLIER
            return self.SUPER_DAMAGE_MULTIPLIER
        return self.NPC_SUPER_DAMAGE_MULTIPLIER


    # ---- Techniques of anyone but the player (the NPCs' brains use them) --------
    def use_technique(self, user, technique, target=None):
        """An NPC (or any character but the player, who uses start_special)
        uses a technique towards target: its pose, then the effect. Charged
        techniques go off at three quarters of their power; a Spirit Bomb and
        a Makankosappo gather energy first."""
        if user.hp <= 0 or user.action is not None:
            return False
        if technique.kind == "evolve":
            return self.start_evolution(user, technique)
        direction = user.facing if target is None else direction_to(user.feet.center, target.feet.center)
        user.facing = direction
        sprites = technique.form_for(user)
        frames = user.frames(technique.pose_macro(direction))
        if sprites is None or not frames:
            return False
        if technique.kind == "teleport":
            user._play("teleport", frames, user.SPECIAL_CLOCK_SPEED,
                       on_done=lambda: self._teleport(technique, user, target))
        elif technique.above or technique.glow_at:
            self._start_npc_charge(user, technique, sprites, frames, target)
        else:
            power = 0.75 if technique.kind in self.CHARGEABLE else None
            user._play(
                "special", frames, user.SPECIAL_CLOCK_SPEED,
                hold_ticks=40 if technique.kind == "beam" else 8,
                on_frame=(min(sprites.fire_frame(direction), len(frames) - 1),
                          lambda: self._release_by(user, technique, direction, power)),
            )
        user.ki -= technique.cost
        return True

    NPC_POWER = 0.75

    def _start_npc_charge(self, user, technique, sprites, frames, target):
        """An NPC gathers energy (the ball growing over its head, the sparks
        at its forehead) until it is three quarters charged (a hit it
        flinches from loses it)."""
        fire_at = max(0, min(sprites.fire_frame(user.facing), len(frames) - 1))
        user._play("charging", frames[:fire_at] or frames[:1], user.SPECIAL_CLOCK_SPEED, hold_ticks=10 ** 9)
        sfx.play("beam-charge" if technique.kind == "beam" else "charge")
        glow_frames = sprites.cuts("charge") or sprites.cuts("grow")
        glow = ChargeGlow(glow_frames, user, technique.effect_scale, above=technique.above,
                          at_head=technique.glow_at == "head") if glow_frames else None
        if glow is not None:
            self.add_effect(glow)
        self.npc_charges.append({"user": user, "action": user.action, "technique": technique, "target": target,
                                 "start_ms": pygame.time.get_ticks(), "glow": glow})

    def _update_npc_charges(self, now):
        for charge in tuple(self.npc_charges):
            user, technique, glow = charge["user"], charge["technique"], charge["glow"]
            lost = user.hp <= 0 or user.action is not charge["action"]
            level = self.charge_level_of(charge)
            if glow is not None:
                glow.level = level
            if not lost and level < self.NPC_POWER:
                continue
            self.npc_charges.remove(charge)
            if glow is not None:
                glow.done = True
            if not lost:
                self._release_npc_charge(user, technique, charge["target"])

    def _release_npc_charge(self, user, technique, target):
        # Its target moved meanwhile: thrown towards where it is now
        if target is not None and target.hp > 0:
            user.facing = direction_to(user.feet.center, target.feet.center)
        direction = user.facing
        frames = user.frames(technique.pose_macro(direction))
        fire_at = max(0, min(technique.form_for(user).fire_frame(direction), len(frames) - 1))
        user._play("special", frames[fire_at:], user.SPECIAL_CLOCK_SPEED,
                   hold_ticks=40 if technique.kind == "beam" else 8,
                   on_frame=(0, lambda: self._release_by(user, technique, direction, self.NPC_POWER)))

    # ---- Special techniques (ki) ---------------------------------------------
    @property
    def techniques(self):
        return self.player.techniques

    @property
    def technique(self):
        """The technique the ki button uses."""
        techniques = self.techniques
        if not techniques:
            return None
        return techniques[self.selected_technique % len(techniques)]

    def cycle_technique(self, step):
        if self.techniques:
            self.selected_technique = (self.selected_technique + step) % len(self.techniques)

    def start_special(self):
        """Use the selected technique: the character's pose, then its effect.

        Returns True if it started (enough ki, not busy, off cooldown).
        """
        player = self.player
        technique = self.technique
        now = pygame.time.get_ticks()
        if technique is None or player.hp <= 0 or player.action is not None:
            return False
        if player.ki < technique.cost:
            return False
        if technique.kind == "evolve":
            return self.start_evolution(player, technique)
        last = self.last_technique_ms.get(technique.id)
        if last is not None and now - last < technique.stats["cooldown_ms"]:
            return False
        sprites = technique.form_for(player)
        facing = player.facing
        frames = player.frames(technique.pose_macro(facing))
        if sprites is None or not frames:
            return False

        if technique.kind in self.CHARGEABLE:
            self._start_charge(technique, sprites, facing, frames, now)
        elif technique.kind == "teleport":
            player._play("teleport", frames, player.SPECIAL_CLOCK_SPEED,
                         on_done=lambda: self._teleport(technique))
        else:
            hold = 40 if technique.kind == "beam" else 8
            player._play(
                "special", frames, player.SPECIAL_CLOCK_SPEED, hold_ticks=hold,
                on_frame=(min(sprites.fire_frame(facing), len(frames) - 1),
                          lambda: self._release(technique, facing)),
            )
        player.ki -= technique.cost
        self.last_technique_ms[technique.id] = now
        return True

    # ---- Becoming another character (fusion, absorption) ---------------------------
    def start_evolution(self, user, technique):
        """The cutscene of an "evolve" technique (evolution.py); at its end
        the user is someone else. Returns True if it started."""
        if user.hp <= 0 or user.action is not None or user.ki < technique.cost:
            return False
        if technique.style == "fusion" and self.fusion_cooldown_left(user) is not None:
            return False  # a fusion just ended: not again yet
        user.ki -= technique.cost
        self.charge = None if user is self.player else self.charge
        self.add_effect(Evolution(user, technique, on_done=self._evolved))
        return True

    def _end_fusions(self, fighters, now):
        """A fusion whose time is up splits (evolution.Defusion)."""
        for fighter in fighters:
            fusion = getattr(fighter, "fusion", None)
            if (fusion is None or fusion.get("ending") or now < fusion["ends_ms"]
                    or fighter.hp <= 0 or fighter.action is not None):
                continue
            fusion["ending"] = True
            self.add_effect(Defusion(fighter, on_done=self._evolved))

    def fusion_left(self, fighter):
        """Share of its fusion's time left (1 to 0), or None if not fused."""
        fusion = getattr(fighter, "fusion", None)
        if fusion is None:
            return None
        left = fusion["ends_ms"] - pygame.time.get_ticks()
        return max(0.0, min(1.0, left / fusion["total_ms"]))

    def fusion_cooldown_left(self, fighter):
        """Share of the wait before it can fuse again (1 to 0), or None if
        it can."""
        cooldown = getattr(fighter, "fusion_cooldown", None)
        if cooldown is None:
            return None
        left = cooldown["ends_ms"] - pygame.time.get_ticks()
        if left <= 0:
            fighter.fusion_cooldown = None
            return None
        return max(0.0, min(1.0, left / cooldown["total_ms"]))

    def fusion_cooldown_seconds(self, fighter):
        cooldown = getattr(fighter, "fusion_cooldown", None)
        if self.fusion_cooldown_left(fighter) is None:
            return 0
        return -(-(cooldown["ends_ms"] - pygame.time.get_ticks()) // 1000)

    def _evolved(self, user):
        if user is self.player:
            self.selected_technique = 0  # the new character's techniques
        if self.on_evolve is not None:
            self.on_evolve(user)

    on_evolve = None

    # ---- Charging (beams and ki balls) ------------------------------------------
    CHARGEABLE = ("beam", "ball", "explode")
    # Ticks the last frame of a released technique's pose is held: a beam
    # while it flies out, a Final Explosion while it blows up
    RELEASE_HOLD_TICKS = {"beam": 40, "explode": 50}
    # Time to charge fully (a technique's own "charge_ms" overrides it); the
    # technique is released by itself then
    CHARGE_MS = 1500

    @property
    def charging(self):
        return self.charge is not None

    @property
    def charge_level(self):
        """0 when the charge starts, 1 when full."""
        if self.charge is None:
            return 0.0
        return self.charge_level_of(self.charge)

    def _start_charge(self, technique, sprites, facing, frames, now):
        """The charging pose (frames before the firing one) is held while the
        button is held; the firing frames play on release."""
        player = self.player
        fire_at = max(0, min(sprites.fire_frame(facing), len(frames) - 1))
        charge_frames = frames[:fire_at] or frames[:1]
        fire_frames = frames[fire_at:] or frames[-1:]
        player._play("charging", charge_frames, player.SPECIAL_CLOCK_SPEED, hold_ticks=10 ** 9)
        if technique.kind == "explode":
            # Everything he has, gathering around him (no ball in the hands);
            # a hit hurts him but stops nothing (see Character.take_damage)
            player.action["steadfast"] = True
            sfx.play("aura")
            glow = ExplosionCharge(player)
            glow = None if glow.done else glow
        else:
            sfx.play("beam-charge" if technique.kind == "beam" else "charge")
            glow_frames = sprites.cuts("charge") or sprites.cuts("grow")
            glow = ChargeGlow(glow_frames, player, technique.effect_scale, above=technique.above,
                              at_head=technique.glow_at == "head") if glow_frames else None
        if glow is not None:
            self.add_effect(glow)
        self.charge = {"technique": technique, "direction": facing, "start_ms": now,
                       "fire_frames": fire_frames, "glow": glow}

    def release_charge(self):
        """Let the charged technique go, as strong as it got. One that must
        gather energy first ("min_charge_ms": a Spirit Bomb) keeps charging
        and goes off by itself once it has."""
        charge = self.charge
        if charge is None:
            return
        if pygame.time.get_ticks() - charge["start_ms"] < charge["technique"].min_charge_ms:
            charge["release"] = True
            return
        self.charge = None
        power = self.charge_level_of(charge)
        if charge["glow"] is not None:
            charge["glow"].done = True
        technique, direction = charge["technique"], charge["direction"]
        player = self.player
        player._play(
            "special", charge["fire_frames"], player.SPECIAL_CLOCK_SPEED,
            hold_ticks=self.RELEASE_HOLD_TICKS.get(technique.kind, 8),
            on_frame=(0, lambda: self._release(technique, direction, power)),
        )
        if technique.kind == "explode":
            player.action["steadfast"] = True  # blowing up, whatever hits him

    @staticmethod
    def charge_level_of(charge):
        elapsed = pygame.time.get_ticks() - charge["start_ms"]
        return max(0.0, min(1.0, elapsed / charge["technique"].charge_ms))

    def _update_charge(self):
        charge = self.charge
        if charge is None:
            return
        action = self.player.action
        if action is None or action["name"] != "charging":
            # Hit (or knocked out) while charging: the charge is lost
            self.charge = None
            if charge["glow"] is not None:
                charge["glow"].done = True
            return
        level = self.charge_level_of(charge)
        if charge["glow"] is not None:
            charge["glow"].level = level
        if level >= 1 or charge.get("release"):
            self.release_charge()  # fully charged (or let go): it goes by itself


    def draw_charge(self, screen, to_screen_rect):
        self.hud.draw_charge(screen, to_screen_rect)

    def _hit_target(self, target, damage, source, push=1.0, technique_id=None, attacker=None):
        # The technique that hit (an Epic Fight's boss may need a finisher)
        target.hit_by = technique_id
        before = target.hp
        try:
            dealt = target.take_damage(damage, source, push)
        finally:
            target.hit_by = None
        if attacker is self.player:
            # Red digits for the player's own hits only (never an ally's);
            # on another game's fighter (the story for 2 players), what was sent
            lost = (dealt or 0) if getattr(target, "remote_damage", False) else before - target.hp
            if lost < 0:
                lost = before  # training: it took the rest, then filled up again
            # As much as it took from the HP its stats show (3000 for an
            # average fighter), not the game's own units
            self.damage_numbers.add(target, lost * getattr(target, "hp_scale", 1.0))

    def _release(self, technique, direction, power=None):
        """The player's pose reached its firing frame (see _release_by)."""
        self._release_by(self.player, technique, direction, power)

    def _release_by(self, user, technique, direction, power=None):
        """The pose reached its firing frame: the effect leaves user's hands,
        towards the other side. power: how charged it was (0 to 1); a tap
        does half the damage. An NPC's technique does a share of it (see
        difficulty.py)."""
        if user.hp <= 0:
            return None
        damage = technique.damage * self.damage_multiplier(user, special=True)
        if user is not self.player:
            damage *= getattr(user, "technique_damage", 1.0)
        if power is not None:
            damage *= 0.5 + 0.5 * power
        effect = build_effect(technique, technique.form_for(user), user, direction,
                              damage, lambda target, amount, source, push, technique_id=technique.id:
                              self._hit_target(target, amount, source, push, technique_id, user),
                              self.add_effect, power=power)
        if effect is not None:
            effect.team = user.team
            if technique.kind == "explode":
                self._spent_by_explosion(user)
            self.technique_sound(user, technique)
            self.add_effect(effect)
            if self.on_technique is not None and (user.team == HEROES or self.share_techniques):
                self.on_technique(user, technique.id, direction, effect_origin(effect, user, direction), power)
        return effect

    @staticmethod
    def _spent_by_explosion(user):
        """A Final Explosion takes everything the user has: 1 HP left (as
        the HP bar shows it), however much it had."""
        user.hp = min(user.hp, 1 / max(1e-9, getattr(user, "hp_scale", 1.0)))

    @staticmethod
    def technique_sound(user, technique):
        """The sound of a technique leaving the hands; the signature ones
        (bigger than usual) and the balls with a shout."""
        big = technique.effect_scale > 1
        name = {"projectile": "blast", "ball": "ball", "burst": "burst", "explode": "kaboom",
                "beam": "super-beam" if big else "beam-fire"}.get(technique.kind)
        if technique.kind == "burst" and "sword" in technique.id:
            name = "sword"
        if name:
            sfx.play(name)
        if big or technique.kind in ("ball", "explode"):
            sfx.shout(user.character_name, 0.9)

    def show_opponent_technique(self, opponent, technique_id, direction, origin, power=None):
        """Draw a technique the online opponent (or one of its allies) used.
        It stops on the player's side but does no damage here: the
        opponent's game sends the hit."""
        technique = next((t for t in opponent.techniques if t.id == technique_id), None)
        if technique is None or technique.kind == "teleport" or direction not in DIRECTION_VECTORS:
            return
        effect = build_effect(technique, technique.form_for(opponent), opponent, direction,
                              0, None, self.add_effect, origin=origin, power=power)
        if effect is not None:
            effect.from_opponent = True
            self.add_effect(effect)
            self.technique_sound(opponent, technique)

    def add_effect(self, effect):
        self.effects.append(effect)
        self.new_effects.append(effect)

    def clear_effects(self):
        """End every effect at once (the player went to another map: a blast
        left behind must not fly on there, nor stay drawn on the old map)."""
        for effect in self.effects:
            if hasattr(effect, "finish") and not effect.done:
                effect.finish()  # a fusion is not left half done
            effect.done = True
        for charge in self.npc_charges:
            if charge["user"].action is charge["action"]:
                charge["user"].action = None  # not left with its arms up
        self.npc_charges.clear()
        self.effects.clear()
        self.new_effects.clear()
        self.damage_numbers.clear()

    def _update_effects(self):
        for effect in tuple(self.effects):
            if getattr(effect, "from_opponent", False):
                victims = self.heroes  # drawn for the online opponent
            elif getattr(effect, "team", HEROES) == HEROES:
                victims = self.targets
            else:
                victims = self.heroes
            effect.update_effect(victims)
            if effect.done:
                self.effects.remove(effect)
        self._clash()

    # ---- Techniques meeting each other ----------------------------------------
    @staticmethod
    def _side(effect):
        """Whose effect it is: a team, or the online opponent's."""
        return "opponent" if getattr(effect, "from_opponent", False) else getattr(effect, "team", HEROES)

    def _clash(self):
        """Techniques of the two sides that meet. Two ki blasts cancel each
        other out; two beams lock head against head where they met, sparks
        flying, each until its time is over (Beam.clash_with); a beam goes
        through a ki blast, and so does a ki ball (a Big Bang Attack, a
        Spirit Bomb); a ki ball and a beam, or two balls, cancel out."""
        shots = [effect for effect in self.effects if isinstance(effect, (Projectile, Beam)) and not effect.done]
        self._beam_struggles(shots)
        for index, first in enumerate(shots):
            for second in shots[index + 1:]:
                if first.done or second.done or self._side(first) == self._side(second):
                    continue
                if isinstance(first, Beam) and first.clashing is second:
                    continue  # already locked
                if not touches(first.image, first.rect, second.image, second.rect, slack=0):
                    continue
                self._resolve_clash(first, second)

    # Ticks between two bursts of sparks where two beams push on each other
    STRUGGLE_SPARK_TICKS = 6

    def _beam_struggles(self, shots):
        """Sparks where two locked beams meet, now and then."""
        for beam in shots:
            other = getattr(beam, "clashing", None)
            if not isinstance(beam, Beam) or other is None or other.done or id(beam) > id(other):
                continue  # (each pair once)
            beam.struggle_ticks = getattr(beam, "struggle_ticks", 0) - timing.ticks()
            if beam.struggle_ticks <= 0:
                beam.struggle_ticks = self.STRUGGLE_SPARK_TICKS
                where = beam.rect.clip(other.rect).center if beam.rect.colliderect(other.rect) else beam.rect.center
                size = max(20, round(min(beam.rect.height, beam.rect.width, other.rect.height, other.rect.width) * 1.2))
                self.add_effect(Explosion(where, size=size))
                sfx.play("impact")

    def _resolve_clash(self, first, second):
        where = first.rect.clip(second.rect).center
        if isinstance(first, Beam) and isinstance(second, Beam):
            # A beam struggle: both hold where they met, until each is over
            first.clash_with(second)
            second.clash_with(first)
            size = max(32, min(first.rect.height, first.rect.width, second.rect.height, second.rect.width) * 2)
            self.add_effect(Explosion(where, size=size))
            sfx.play("explode")
            return
        weak = {effect for effect in (first, second) if getattr(effect, "kind", None) == "projectile"}
        if len(weak) == 1:
            # A ki blast against something bigger: only the blast is gone
            losers = weak
        else:
            losers = {first, second}
        for effect in losers:
            if isinstance(effect, Projectile):
                effect._explode(tuple(effect.center))
            else:
                effect.done = True
        if losers == {first, second} and not weak:
            # A ki ball and something big: they blow up together where they met
            size = max(48, min(first.rect.height, first.rect.width, second.rect.height, second.rect.width) * 2)
            self.add_effect(Explosion(where, size=size))
            sfx.play("explode")
        else:
            sfx.play("impact")

    @staticmethod
    def _place_feet(character, feet):
        """Move character so its feet are centred on feet."""
        character.position = [
            feet[0] - character.rect.width / 2,
            feet[1] + character.feet.height / 2 - character.rect.height,
        ]
        character.update()

    def _teleport(self, technique, user=None, target=None):
        """Instant Transmission: reappear behind the closest foe (or target)
        and hit. user: the player unless an NPC uses it."""
        player = user or self.player
        reach = technique.stats["reach"]
        sfx.play("teleport")
        if target is None or target.hp <= 0:
            foes = self.targets if player is self.player else self.ai.foes_of(player)
            candidates = [t for t in foes if t.hp > 0
                          and math.dist(player.feet.center, t.feet.center) <= reach]
            target = min(candidates, key=lambda t: math.dist(player.feet.center, t.feet.center),
                         default=None)
        old_position = list(player.position)
        if target is not None:
            # Behind the target if there is room, else beside it, else in front
            fx, fy = DIRECTION_VECTORS.get(target.facing, (0, 1))
            spots = [(-fx, -fy), (fy, fx), (-fy, -fx), (fx, fy)]
            # Far enough not to land in the target's body (Broly's is wide)
            side_gap = max(16, (target.body_width + player.body_width) / 2 + 2)
            others = solid_bodies(self.fighters, player)
            for sx, sy in spots:
                feet = (target.feet.centerx + sx * side_gap, target.feet.centery + sy * 12)
                self._place_feet(player, feet)
                if not any(player.feet.colliderect(wall) for wall in self.collisions) and \
                        player.body.collidelist(others) == -1:
                    break
            else:
                player.position = list(old_position)
            # Face the target
            player.facing = direction_to(player.feet.center, target.feet.center)
        else:
            dx, dy = DIRECTION_VECTORS[player.facing]
            player.position = [old_position[0] + dx * 60, old_position[1] + dy * 60]
        player.update()
        if any(player.feet.colliderect(wall) for wall in self.collisions):
            player.position = old_position  # would land in a wall: stay
            player.update()
        player.save_location()
        frames = player.frames(technique.pose_macro(player.facing))[::-1]
        damage = technique.damage * self.damage_multiplier(player, special=True)
        if player is not self.player:
            damage *= getattr(player, "technique_damage", 1.0)

        def strike():
            player.strike()
            # Only if the punch really touches the target (its reaching
            # frame, no bodies shortcut: the drawn hit must land)
            if target is not None and target.hp > 0 and \
                    math.dist(player.feet.center, target.feet.center) <= \
                    self.reach(player, target) + 12 and \
                    character_touches(player, target, player.strike_frame(), bodies=False):
                self._hit_target(target, damage, player.feet.center, 2.0, technique.id, player)

        player._play("teleport", frames, player.SPECIAL_CLOCK_SPEED, on_done=strike)

    # ---- Drawing (see hud.py) -------------------------------------------------------
    def draw(self, screen):
        self.hud.draw(screen)

    def draw_damage_numbers(self, screen, to_screen_rect):
        self.damage_numbers.draw(screen, to_screen_rect)

    def draw_team_panels(self, screen):
        return self.hud.draw_team_panels(screen)

    def draw_npc_bars(self, screen, npcs, to_screen_rect):
        return self.hud.draw_npc_bars(screen, npcs, to_screen_rect)
