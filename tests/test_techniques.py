import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from combat import CombatSystem
from effects import Beam, Burst, ChargeGlow, ExplosionCharge, FinalExplosion, HeatDome, Projectile
from npc import NPC
from saiyan import Saiyan
from techniques import Technique, background_shades
from touch_controls import TouchControls
from utils.config import Config

from average_stats import steady_module_fixtures

# Repeatable NPCs: no lucky dodges or blocks (see average_stats.py)
setUpModule, tearDownModule = steady_module_fixtures()


def _without_dome(init):
    """Technique.__init__, leaving any dome out."""
    def wrapped(self, data, character):
        init(self, data, character)
        self.dome = None
    return wrapped


EXPECTED = {
    "goku": ["Energy Blast", "Kamehameha", "Instant Transmission", "Spirit Bomb", "Potara Fusion (Vegito)",
             "Fusion Dance (Gogeta)"],
    "gohan": ["Energy Blast", "Kamehameha", "Ki Burst"],
    "vegeta": ["Energy Blast", "Final Flash", "Big Bang Attack", "Potara Fusion (Vegito)",
               "Fusion Dance (Gogeta)"],
    "trunks": ["Energy Blast", "Burning Attack", "Sword Slash", "Heat Dome Attack"],
    "broly": ["Energy Blast", "Eraser Cannon", "Blaster Shell"],
    "piccolo": ["Energy Blast", "Makankosappo", "Ki Burst"],
    "android17": ["Energy Blast", "Power Blitz", "Barrier"],
    "android18": ["Energy Blast", "Destructo Disc", "Barrier"],
    "android13": ["Energy Blast", "S.O.S. Bomb", "Ki Burst"],
    "android16": ["Energy Blast", "Hell's Flash", "Ki Burst"],
    "android19": ["Eye Laser", "Photon Wave", "Energy Absorption"],
    "android20": ["Eye Laser", "Photon Wave", "Energy Absorption"],
    "krillin": ["Energy Blast", "Kamehameha", "Destructo Disc"],
    "tien": ["Energy Blast", "Dodon Ray", "Tri-Beam"],
    "yamcha": ["Energy Blast", "Spirit Ball", "Wolf Fang Fist"],
    "cell_jr": ["Energy Blast", "Kamehameha"],
    "frieza": ["Energy Blast", "Death Beam", "Death Ball"],
    "cooler": ["Energy Blast", "Death Beam", "Supernova"],
    "goku_end_of_z": ["Energy Blast", "Kamehameha", "Spirit Bomb"],
    "gohan_teen": ["Energy Blast", "Kamehameha", "Masenko"],
    "gohan_ultimate": ["Energy Blast", "Kamehameha", "Masenko"],
    "goku_log2": ["Energy Blast", "Kamehameha", "Spirit Bomb", "Instant Transmission"],
    "trunks_future": ["Energy Blast", "Burning Attack", "Sword Slash", "Heat Dome Attack"],
    "vegeta_log2": ["Energy Blast", "Big Bang Attack", "Final Flash"],
    "majin_vegeta": ["Energy Blast", "Big Bang Attack", "Final Flash", "Final Explosion"],
    "goku_black": ["Energy Blast", "Black Kamehameha", "Rosé Ki Sphere", "Instant Transmission"],
    "gohan_future": ["Energy Blast", "Masenko", "Ki Burst"],
    "trunks_teen": ["Energy Blast", "Burning Attack", "Ki Burst"],
    "babidi": ["Energy Blast", "Magic Ball", "Barrier"],
    "puipui": ["Energy Blast", "Zoon Ball", "Spin Kick"],
    "yakon": ["Energy Blast", "Dark Ball", "Light Absorption"],
    "yamu": ["Energy Blast", "Energy Absorber", "Ki Burst"],
    "dabura": ["Energy Blast", "Stone Spit", "Evil Impulse"],
    "olibu": ["Energy Blast", "Power Ball", "Ki Burst"],
    "pikkon": ["Energy Blast", "Thunder Flash Attack", "Hurricane"],
    "janemba": ["Energy Blast", "Dimension Sword", "Rakshasa's Claw"],
    "goten": ["Energy Blast", "Kamehameha", "Ki Burst", "Fusion Dance"],
    "kid_trunks": ["Energy Blast", "Burning Attack", "Ki Burst", "Fusion Dance"],
    "gotenks": ["Energy Blast", "Super Ghost Kamikaze Attack", "Galactic Donut"],
    "gohan_great_saiyaman": ["Energy Blast", "Kamehameha", "Ki Burst"],
    "vegito": ["Energy Blast", "Final Kamehameha", "Spirit Sword", "Big Bang Attack"],
    "gogeta": ["Energy Blast", "Big Bang Kamehameha", "Soul Punisher"],
    "cell_imperfect": ["Energy Blast", "Kamehameha", "Absorb Android 17"],
    "cell_semi_perfect": ["Energy Blast", "Kamehameha", "Absorb Android 18"],
    "cell_perfect": ["Energy Blast", "Kamehameha", "Super Kamehameha", "Perfect Barrier"],
    "buu": ["Energy Blast", "Candy Beam", "Steam Rage"],
    "super_buu": ["Energy Blast", "Human Extinction Attack", "Steam Rage"],
    "super_buu_gotenks": ["Energy Blast", "Human Extinction Attack", "Steam Rage"],
    "super_buu_gohan": ["Energy Blast", "Human Extinction Attack", "Steam Rage"],
    "kid_buu": ["Energy Blast", "Planet Burst", "Steam Rage"],
}


class TechniqueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def setUp(self):
        self.now = 10_000
        for target in ("combat", "character", "npc"):
            patcher = patch(f"{target}.pygame.time.get_ticks", side_effect=lambda: self.now)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fighters(self, name="goku", gap=70, dy=0, enemy_name="gohan"):
        player = Saiyan(100, 100, False, name)
        player.update()
        player.facing = "Right"
        enemy = NPC(0, 0, False, enemy_name, 0, [])
        enemy.position = [player.feet.centerx + gap - enemy.rect.width / 2,
                          player.feet.bottom + dy - enemy.rect.height]
        enemy.update()
        enemy.facing = "Left"
        # It must not interrupt the player's techniques by hitting back
        enemy.attack_damage = 0
        combat = CombatSystem(player, (1200, 540))
        return player, enemy, combat

    def run_frames(self, player, enemy, combat, frames=250):
        for _ in range(frames):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])

    def use(self, combat, index):
        combat.selected_technique = index
        combat.player.ki = combat.player.max_ki
        return combat.start_special()

    def test_each_character_has_its_three_techniques_with_sprites_for_each_form(self):
        for name, names in EXPECTED.items():
            player = Saiyan(0, 0, False, name)
            self.assertEqual([t.name for t in player.techniques], names, name)
            for technique in player.techniques:
                if technique.kind == "evolve":
                    continue  # no sprites of its own (see evolution.py)
                for form in player.forms:
                    with self.subTest(character=name, form=form, technique=technique.name):
                        player.set_form(form)
                        sprites = technique.form_for(player)
                        self.assertIsNotNone(sprites)
                        for direction in ("Down", "Right", "Left", "Up"):
                            frames = player.frames(technique.pose_macro(direction))
                            self.assertTrue(frames)
                            self.assertTrue(all(f.get_width() > 0 for f in frames))

    def test_effects_from_the_shared_sheet_are_transparent_around_the_sprite(self):
        """The effects sheet of dbz-assets puts each frame on a cell of its
        own shade: that shade, never a colour of the sprite, is see-through."""
        for name in ("trunks", "broly"):
            player = Saiyan(0, 0, False, name)
            for technique in player.techniques:
                sprites = technique.form_for(player)
                for key in ("projectile", "hit", "grow", "rings"):
                    for image in sprites.cuts(key):
                        with self.subTest(character=name, technique=technique.name, part=key):
                            width, height = image.get_size()
                            key_colour = tuple(image.get_colorkey()[:3])
                            self.assertIn(key_colour, background_shades(sprites.sheet))
                            border = [tuple(image.get_at((x, y))[:3]) for x in range(width) for y in (0, height - 1)]
                            self.assertIn(key_colour, border)

    def test_projectile_hits_the_enemy_in_front_and_misses_one_out_of_line(self):
        player, enemy, combat = self.fighters()
        self.assertTrue(self.use(combat, 0))
        self.assertEqual(player.ki, player.max_ki - combat.technique.cost)
        self.run_frames(player, enemy, combat)
        self.assertLess(enemy.hp, enemy.max_hp)

        player, enemy, combat = self.fighters(dy=60)
        self.use(combat, 0)
        self.run_frames(player, enemy, combat)
        self.assertEqual(enemy.hp, enemy.max_hp)

    def test_kamehameha_borrowed_from_a_strike_has_no_swoosh(self):
        """Cell Jr and Goku (end of Z) have no Kamehameha drawn: their
        thrust is a strike's, without the white arc of its swing."""
        for name in ("cell_jr", "goku_end_of_z"):
            player = Saiyan(0, 0, False, name)
            kamehameha = next(t for t in player.techniques if t.id == "kamehameha")
            for direction in ("Down", "Right", "Left", "Up"):
                with self.subTest(character=name, direction=direction):
                    thrust = player.frames(kamehameha.pose_macro(direction))[-1]
                    white = {(x, y) for x in range(thrust.get_width()) for y in range(thrust.get_height())
                             if tuple(thrust.get_at((x, y)))[:3] == (255, 255, 255)}
                    # Highlights (a few pixels each) stay; no arc
                    largest = 0
                    while white:
                        group, todo = set(), [white.pop()]
                        while todo:
                            x, y = todo.pop()
                            group.add((x, y))
                            near = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & white
                            white -= near
                            todo += near
                        largest = max(largest, len(group))
                    self.assertLess(largest, 5)

    def test_effects_are_sprites_of_the_right_kind(self):
        kinds = {"goku": [Projectile, Beam, None], "gohan": [Projectile, Beam, Burst],
                 "vegeta": [Projectile, Beam, Projectile]}
        for name, expected in kinds.items():
            for index, kind in enumerate(expected):
                if kind is None:
                    continue
                with self.subTest(character=name, technique=index):
                    # A bigger effect (a signature technique) needs more room
                    scale = Saiyan(0, 0, False, name).techniques[index].effect_scale
                    player, enemy, combat = self.fighters(name, gap=30 if kind is Burst else 70 * scale)
                    self.use(combat, index)
                    seen = None
                    for _ in range(160):  # long enough for a full charge
                        self.now += 17
                        player.update_action()
                        combat.update([], [], opponents=[enemy])
                        released = [e for e in combat.effects if not isinstance(e, ChargeGlow)]
                        if released:
                            seen = released[0]
                            break
                    self.assertIsInstance(seen, kind)
                    self.assertGreater(seen.image.get_width(), 0)
                    self.run_frames(player, enemy, combat)
                    self.assertLess(enemy.hp, enemy.max_hp)

    def test_beam_goes_through_the_enemies_and_burns_them_a_little_at_a_time(self):
        player, enemy, combat = self.fighters()
        _, behind, _ = self.fighters(gap=130)
        self.use(combat, 1)
        beam, losses = None, {enemy: 0, behind: 0}
        hp = {enemy: enemy.hp, behind: behind.hp}
        for _ in range(300):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy, behind])
            beam = beam or next((e for e in combat.effects if isinstance(e, Beam)), None)
            for target in losses:
                if target.hp < hp[target]:
                    losses[target] += 1
                    hp[target] = target.hp
        self.assertTrue(beam.hit)
        # Not stopped by the first one: it reached its full length...
        self.assertEqual(beam.length, beam.max_range)
        # ...and burned both, in several hits each
        for target in (enemy, behind):
            self.assertGreater(losses[target], 1)
            self.assertLess(target.hp, target.max_hp)
        self.assertTrue(beam.done)

    def test_a_fighter_out_of_the_beam_in_time_is_spared_the_rest(self):
        player, enemy, combat = self.fighters()
        self.use(combat, 1)
        beam = None
        for _ in range(300):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])
            beam = beam or next((e for e in combat.effects if isinstance(e, Beam)), None)
            if beam is not None and beam.caught:
                break
        burned = enemy.max_hp - enemy.hp
        self.assertGreater(burned, 0)
        enemy.position[1] += 120  # out of its way
        enemy.update()
        self.run_frames(player, enemy, combat)
        self.assertEqual(enemy.max_hp - enemy.hp, burned)
        self.assertLess(beam.caught[enemy][0], Beam.PULSES)

    def test_a_ki_ball_burns_the_enemy_then_blows_up(self):
        from effects import Explosion
        for name, index in (("vegeta", 2), ("goku", 3)):
            with self.subTest(name=name):
                player, enemy, combat = self.fighters(name, gap=110)
                technique = player.techniques[index]
                self.assertEqual(technique.kind, "ball")
                ball = combat._release_by(player, technique, "Right")
                self.assertTrue(ball.burn)
                hits, hp, lodged, exploded = 0, enemy.hp, False, False
                for _ in range(400):
                    self.now += 17
                    combat.update([], [], opponents=[enemy])
                    lodged = lodged or ball.stopped
                    exploded = exploded or any(isinstance(e, Explosion) for e in combat.effects)
                    if enemy.hp < hp:
                        hits += 1
                        hp = enemy.hp
                    if ball.done and not combat.effects:
                        break
                self.assertTrue(lodged)
                self.assertTrue(ball.done)
                self.assertTrue(exploded)
                # Burned a little at a time, then the blast: not all at once
                self.assertGreater(hits, Projectile.PULSES - 1)

    def test_a_ki_blast_still_explodes_at_once(self):
        player, enemy, combat = self.fighters(gap=110)
        blast = combat._release_by(player, next(t for t in player.techniques if t.kind == "projectile"), "Right")
        self.assertFalse(blast.burn)
        for _ in range(200):
            self.now += 17
            combat.update([], [], opponents=[enemy])
            if blast.done:
                break
        self.assertTrue(blast.done)
        self.assertFalse(blast.stopped)
        self.assertLess(enemy.hp, enemy.max_hp)

    def clash(self, mine, theirs, gap=200):
        """The player (Goku) and an enemy (Gohan) facing each other fire at
        the same time: mine and theirs are technique kinds. Returns the
        effects of each still out after a while, and both their HP lost."""
        player, enemy, combat = self.fighters(gap=gap)
        enemy.facing = "Left"
        mine_effect = combat._release_by(player, next(t for t in player.techniques if t.kind == mine), "Right")
        theirs_effect = combat._release_by(enemy, next(t for t in enemy.techniques if t.kind == theirs), "Left")
        met = False
        for _ in range(90):
            self.now += 17
            combat.update([], [], opponents=[enemy])
            met = met or mine_effect.done or theirs_effect.done
            if met:
                break
        return mine_effect, theirs_effect, player.max_hp - player.hp, enemy.max_hp - enemy.hp

    def test_two_ki_blasts_cancel_each_other_out(self):
        mine, theirs, player_lost, enemy_lost = self.clash("projectile", "projectile")
        self.assertTrue(mine.done and theirs.done)
        self.assertEqual((player_lost, enemy_lost), (0, 0))

    def beam_struggle(self, gap=200):
        """The player (Goku) and an enemy (Gohan) facing each other fire
        their beams at once: (player, enemy, combat, mine, theirs)."""
        player, enemy, combat = self.fighters(gap=gap)
        enemy.facing = "Left"
        mine = combat._release_by(player, next(t for t in player.techniques if t.kind == "beam"), "Right")
        theirs = combat._release_by(enemy, next(t for t in enemy.techniques if t.kind == "beam"), "Left")
        return player, enemy, combat, mine, theirs

    def test_two_beams_push_on_each_other_until_both_are_over(self):
        from effects import Explosion
        player, enemy, combat, mine, theirs = self.beam_struggle()
        sparks, locked_lengths, frames = 0, None, 0
        with patch.object(CombatSystem, "add_effect", autospec=True,
                          side_effect=CombatSystem.add_effect) as added:
            for frames in range(1, 600):
                self.now += 17
                combat.update([], [], opponents=[enemy])
                if mine.clashing is theirs and locked_lengths is None:
                    locked_lengths = (mine.length, theirs.length)
                elif locked_lengths is not None and not (mine.done or theirs.done):
                    # Head against head: neither gets any further
                    self.assertEqual((mine.length, theirs.length), locked_lengths)
                    self.assertFalse(mine.done or theirs.done)
                if mine.done and theirs.done:
                    break
            sparks = sum(isinstance(call.args[1], Explosion) for call in added.call_args_list)
        self.assertIsNotNone(locked_lengths)
        self.assertTrue(mine.done and theirs.done)
        # Not cancelled at once: they pushed on for their whole time
        self.assertGreater(frames, 40)
        self.assertGreater(sparks, 3)
        # Neither got through to the other side
        self.assertFalse(mine.caught or theirs.caught)
        self.assertEqual((player.hp, enemy.hp), (player.max_hp, enemy.max_hp))

    def test_the_beam_left_goes_on_when_the_other_is_over(self):
        player, enemy, combat, mine, theirs = self.beam_struggle()
        for _ in range(200):
            self.now += 17
            combat.update([], [], opponents=[enemy])
            if mine.clashing is theirs:
                break
        self.assertIs(mine.clashing, theirs)
        locked = mine.length
        theirs.done = True  # (Gohan's ends first)
        for _ in range(300):
            self.now += 17
            combat.update([], [], opponents=[enemy])
            if mine.done:
                break
        self.assertIsNone(mine.clashing)
        self.assertGreater(mine.length, locked)
        self.assertLess(enemy.hp, enemy.max_hp)

    def test_a_beam_goes_through_a_ki_blast(self):
        beam, blast, player_lost, _ = self.clash("beam", "projectile")
        self.assertTrue(blast.done)
        self.assertFalse(beam.done)
        self.assertEqual(player_lost, 0)

    def test_ki_blasts_of_the_same_side_do_not_clash(self):
        player, enemy, combat = self.fighters(gap=200, dy=200)
        blast = next(t for t in player.techniques if t.kind == "projectile")
        first = combat._release_by(player, blast, "Right")
        second = combat._release_by(player, blast, "Right")
        self.now += 17
        combat.update([], [], opponents=[enemy])
        self.assertFalse(first.done or second.done)

    def test_ki_burst_only_hits_close_enemies(self):
        for gap, hit in ((30, True), (90, False)):
            with self.subTest(gap=gap):
                player, enemy, combat = self.fighters("gohan", gap=gap)
                self.use(combat, 2)
                self.run_frames(player, enemy, combat)
                self.assertEqual(enemy.hp < enemy.max_hp, hit)

    def test_instant_transmission_appears_next_to_the_enemy_and_strikes(self):
        player, enemy, combat = self.fighters("goku", gap=120)
        combat.update([], [], opponents=[enemy])
        self.use(combat, 2)
        self.run_frames(player, enemy, combat, frames=80)
        distance = ((player.feet.centerx - enemy.feet.centerx) ** 2
                    + (player.feet.centery - enemy.feet.centery) ** 2) ** 0.5
        self.assertLess(distance, 30)
        self.assertLess(enemy.hp, enemy.max_hp)

    def test_instant_transmission_never_lands_inside_a_big_enemy(self):
        player, enemy, combat = self.fighters("goku", gap=120, enemy_name="broly")
        combat.update([], [], opponents=[enemy])
        self.use(combat, 2)
        self.run_frames(player, enemy, combat, frames=80)
        self.assertFalse(player.body.colliderect(enemy.body))
        self.assertLess(enemy.hp, enemy.max_hp)

    def charge_and_release(self, name, index, charge_ms, gap=70):
        """Charge for charge_ms (or until it goes by itself), then return the
        released effect and the damage it did."""
        player, enemy, combat = self.fighters(name, gap=gap)
        self.use(combat, index)
        self.assertTrue(combat.charging)
        self.assertEqual(player.action["name"], "charging")
        start = self.now
        while combat.charging and self.now - start < charge_ms:
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])
        combat.release_charge()
        effect = None
        for _ in range(200):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])
            effect = effect or next((e for e in combat.effects if not isinstance(e, ChargeGlow)), None)
        return effect, enemy.max_hp - enemy.hp

    def final_explosion(self, charge_ms, gap=60):
        """Majin Vegeta charges his Final Explosion for charge_ms (or until
        it goes by itself) between two enemies, then lets it go. Returns
        the player, the enemies, the charge's aura sizes, the blast and
        the damage each enemy took."""
        player, front, combat = self.fighters("majin_vegeta", gap=gap)
        behind = NPC(0, 0, False, "gohan", 0, [])
        behind.position = [player.feet.centerx - gap - behind.rect.width / 2,
                           player.feet.bottom - behind.rect.height]
        behind.update()
        behind.attack_damage = 0
        enemies = [front, behind]
        index = next(i for i, t in enumerate(player.techniques) if t.id == "final_explosion")
        self.assertTrue(self.use(combat, index))
        self.assertTrue(combat.charging)
        self.assertEqual(player.action["name"], "charging")
        aura = next(e for e in combat.effects if isinstance(e, ExplosionCharge))
        sizes = []
        start = self.now
        while combat.charging and self.now - start < charge_ms:
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=enemies)
            sizes.append(aura.image.get_height())
        combat.release_charge()
        blast = None
        for _ in range(200):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=enemies)
            blast = blast or next((e for e in combat.effects if isinstance(e, FinalExplosion)), None)
        return player, enemies, sizes, blast, [enemy.max_hp - enemy.hp for enemy in enemies]

    def test_majin_vegeta_charges_his_final_explosion_then_blows_up_all_round_on_1_hp(self):
        player, enemies, sizes, blast, damage = self.final_explosion(2000)
        # The flames around him swell while the button is held
        self.assertGreater(sizes[-1], sizes[0] * 1.4)
        self.assertIsNotNone(blast)
        # Both sides of him, once each
        self.assertTrue(all(amount > 0 for amount in damage), damage)
        self.assertAlmostEqual(damage[0], damage[1], delta=1e-6)
        # He is left standing, on 1 HP as the bar shows it
        self.assertGreater(player.hp, 0)
        self.assertEqual(player.shown_hp(player.hp), 1)
        # Done blowing up: he can move again
        self.assertEqual(player.action, None)

    def test_getting_hit_does_not_stop_the_final_explosion(self):
        player, enemy, combat = self.fighters("majin_vegeta")
        index = next(i for i, t in enumerate(player.techniques) if t.id == "final_explosion")
        self.assertTrue(self.use(combat, index))
        where = list(player.position)
        hp = player.hp
        for _ in range(30):
            self.now += 17
            player.take_damage(1, source=enemy.feet.center, push=3)
            player.update_action()
            combat.update([], [], opponents=[enemy])
        # Hurt, but still charging, not pushed away, nor flinching
        self.assertLess(player.hp, hp)
        self.assertTrue(combat.charging)
        self.assertEqual(player.action["name"], "charging")
        self.assertIsNone(player.knockback)
        self.assertEqual(list(player.position), where)
        # Let go: still blowing up while hit
        combat.release_charge()
        blasted = False
        for _ in range(60):
            self.now += 17
            player.take_damage(0.01, source=enemy.feet.center, push=3)
            player.update_action()
            combat.update([], [], opponents=[enemy])
            blasted = blasted or any(isinstance(e, FinalExplosion) for e in combat.effects)
        self.assertTrue(blasted)
        self.assertLess(enemy.hp, enemy.max_hp)
        # Other charges still break on a hit
        goku, _, goku_combat = self.fighters("goku")
        self.use(goku_combat, 1)
        goku.take_damage(5)
        self.now += 17
        goku_combat.update([], [], opponents=[enemy])
        self.assertFalse(goku_combat.charging)

    def heat_dome(self, name, gap=120):
        """name fires a fully charged Heat Dome Attack at an enemy gap px
        away: the player, the enemy, the beam and the dome it burst into."""
        player, enemy, combat = self.fighters(name, gap=gap)
        index = next(i for i, t in enumerate(player.techniques) if t.id == "heat_dome")
        self.assertTrue(self.use(combat, index))
        self.assertTrue(combat.charging)
        beam = dome = None
        for frame in range(400):
            self.now += 17
            if frame == 150:
                combat.release_charge()
            player.update_action()
            combat.update([], [], opponents=[enemy])
            beam = beam or next((e for e in combat.effects if isinstance(e, Beam)), None)
            dome = dome or next((e for e in combat.effects if isinstance(e, HeatDome)), None)
        return player, enemy, beam, dome

    def test_trunks_heat_dome_attack_bursts_into_a_dome_where_it_lands(self):
        for name in ("trunks", "trunks_future"):
            with self.subTest(name):
                player, enemy, beam, dome = self.heat_dome(name)
                self.assertIsNotNone(beam)
                self.assertTrue(beam.hit)
                # The dome bursts on him, and hits him on top of the beam
                self.assertIsNotNone(dome)
                self.assertLess(abs(dome.center[0] - enemy.rect.centerx), 40)
                self.assertIn(enemy, dome.struck)
        # It hits harder than the same beam without its dome
        _, enemy, _, _ = self.heat_dome("trunks")
        with_dome = enemy.max_hp - enemy.hp
        with patch("techniques.Technique.__init__", autospec=True,
                   side_effect=_without_dome(Technique.__init__)):
            _, enemy, _, dome = self.heat_dome("trunks")
        self.assertIsNone(dome)
        self.assertGreater(with_dome, (enemy.max_hp - enemy.hp) * 1.2)

    def test_a_heat_dome_attack_missing_everyone_still_bursts_at_its_end(self):
        _, enemy, beam, dome = self.heat_dome("trunks", gap=2000)
        self.assertFalse(beam.hit)
        self.assertIsNotNone(dome)
        self.assertEqual(dome.struck, [])
        self.assertEqual(enemy.hp, enemy.max_hp)

    def test_a_longer_final_explosion_is_wider_and_stronger(self):
        _, _, _, quick, quick_damage = self.final_explosion(150)
        _, _, _, full, full_damage = self.final_explosion(10_000)  # goes by itself at 3 s
        self.assertGreater(full.radius, quick.radius * 1.4)
        self.assertGreater(full_damage[0], quick_damage[0] * 1.4)
        # Far enough, the quick one misses what the full one reaches
        _, _, _, _, far_quick = self.final_explosion(150, gap=110)
        _, _, _, _, far_full = self.final_explosion(10_000, gap=110)
        self.assertEqual(far_quick, [0, 0])
        self.assertTrue(all(amount > 0 for amount in far_full))

    def test_npcs_never_blow_themselves_up(self):
        from npc_ai import NpcBrain
        player, enemy, combat = self.fighters("gohan", gap=40)
        vegeta = NPC(0, 0, False, "majin_vegeta", 0, [])
        explosion = next(t for t in vegeta.techniques if t.id == "final_explosion")
        brain = NpcBrain(combat)
        self.assertFalse(brain.technique_fits(vegeta, explosion, player))

    def test_charge_glow_grows_in_the_hands_while_held(self):
        player, enemy, combat = self.fighters("goku")
        self.use(combat, 1)
        glow = next(e for e in combat.effects if isinstance(e, ChargeGlow))
        sizes = []
        for _ in range(60):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])
            sizes.append(glow.image.get_width())
        self.assertGreater(max(sizes[-10:]), sizes[0])
        self.assertTrue(combat.charging)
        self.assertGreater(combat.charge_level, 0.5)

    def test_a_longer_charge_is_bigger_and_stronger(self):
        for name, index in (("goku", 1), ("vegeta", 2)):
            with self.subTest(character=name):
                gap = 70 * Saiyan(0, 0, False, name).techniques[index].effect_scale
                quick, quick_damage = self.charge_and_release(name, index, 100, gap)
                full, full_damage = self.charge_and_release(name, index, 10_000, gap)
                self.assertGreater(full_damage, quick_damage)
                self.assertGreater(full.image.get_height() if isinstance(full, Projectile) else full.pieces["heads"][0].get_height(),
                                   quick.image.get_height() if isinstance(quick, Projectile) else quick.pieces["heads"][0].get_height())

    def test_signature_techniques_are_twice_as_big_and_reach_four_times_farther(self):
        from effects import build_effect
        from techniques import STATS
        signature = {"goku": ["kamehameha"], "gohan": ["kamehameha"], "vegeta": ["final_flash", "big_bang"],
                     "trunks": ["heat_dome"]}
        for name, ids in signature.items():
            player = Saiyan(100, 100, False, name)
            player.update()
            for technique in player.techniques:
                if technique.id == "spirit_bomb":
                    # Bigger still: three times the size
                    self.assertEqual(technique.effect_scale, 3.0)
                    continue
                with self.subTest(character=name, technique=technique.id):
                    usual = STATS[technique.kind]
                    big = technique.id in ids
                    self.assertEqual(technique.effect_scale, 2.0 if big else 1.0)
                    self.assertEqual(technique.stats.get("range"),
                                     usual.get("range") * 4 if big and "range" in usual else usual.get("range"))
                    if not big or technique.kind == "teleport":
                        continue
                    sprites = technique.form_for(player)
                    effect = build_effect(technique, sprites, player, "Right", 0, None, lambda e: None)
                    technique.effect_scale = 1.0
                    plain = build_effect(technique, sprites, player, "Right", 0, None, lambda e: None)
                    technique.effect_scale = 2.0
                    size = (lambda e: e.pieces["heads"][0].get_height()) if technique.kind == "beam" \
                        else (lambda e: e.frames[0].get_height())
                    self.assertAlmostEqual(size(effect) / size(plain), 2, delta=0.1)
        # Everyone else's techniques are as before
        broly = Saiyan(0, 0, False, "broly")
        self.assertTrue(all(t.effect_scale == 1.0 for t in broly.techniques))
        # The shared table is untouched
        self.assertEqual(STATS["beam"]["range"], 230)

    def test_ssj3_kamehameha_is_bigger_and_stronger_than_ssj(self):
        from effects import build_effect
        heads, damage = {}, {}
        for level in (0, 1):
            player, enemy, combat = self.fighters()
            player.selected_level = level
            player.ki = player.max_ki
            player.transform()
            while player.update_action():
                pass
            kamehameha = player.techniques[1]
            beam = build_effect(kamehameha, kamehameha.form_for(player), player, "Right", 0,
                                None, lambda effect: None, power=1.0)
            heads[player.form] = beam.pieces["heads"][0].get_height()
            damage[player.form] = combat.damage_multiplier(player)
        self.assertGreater(heads["ssj3"], heads["ssj"])
        self.assertGreater(damage["ssj3"], damage["ssj"])

    def test_full_charge_releases_by_itself(self):
        player, enemy, combat = self.fighters("gohan")
        self.use(combat, 1)
        for _ in range(int(combat.CHARGE_MS / 17) + 3):
            self.now += 17
            player.update_action()
            combat.update([], [], opponents=[enemy])
        self.assertFalse(combat.charging)
        self.assertEqual(player.action["name"], "special")

    def test_getting_hit_cancels_the_charge(self):
        player, enemy, combat = self.fighters("goku")
        self.use(combat, 1)
        ki = player.ki
        player.take_damage(5)
        self.now += 17
        combat.update([], [], opponents=[enemy])
        self.assertFalse(combat.charging)
        self.assertFalse([e for e in combat.effects if isinstance(e, ChargeGlow) and not e.done])
        self.assertLess(player.ki, ki + 1)  # the ki stays spent

    def test_cost_cooldown_and_busy(self):
        player, enemy, combat = self.fighters()
        combat.selected_technique = 1
        player.ki = combat.technique.cost - 1
        self.assertFalse(combat.start_special())
        player.ki = 100
        self.assertTrue(combat.start_special())
        self.assertFalse(combat.start_special())  # busy posing
        player.action = None
        self.assertFalse(combat.start_special())  # on cooldown
        self.now += combat.technique.stats["cooldown_ms"]
        self.assertTrue(combat.start_special())

    def test_switching_techniques_wraps_around(self):
        player, enemy, combat = self.fighters()
        names = [combat.technique.name]
        for _ in range(len(EXPECTED["goku"])):
            combat.cycle_technique(1)
            names.append(combat.technique.name)
        self.assertEqual(names, EXPECTED["goku"] + ["Energy Blast"])
        combat.cycle_technique(-1)
        self.assertEqual(combat.technique.name, EXPECTED["goku"][-1])


class LookTests(unittest.TestCase):
    """Sizes and placement of some characters' frames."""

    @classmethod
    def setUpClass(cls):
        pygame.init()
        Config.init()
        pygame.display.set_mode((1200, 540))

    def test_cells_super_kamehameha_is_bigger_than_his_kamehameha(self):
        cell = Saiyan(200, 200, False, "cell_perfect")
        techniques = {t.id: t for t in cell.techniques}
        normal, super_ = techniques["kamehameha"], techniques["super_kamehameha"]
        self.assertGreater(super_.effect_scale, normal.effect_scale)
        self.assertGreater(super_.stats["range"], normal.stats["range"])

    def test_android_13_and_cooler_are_drawn_at_their_sheets_size(self):
        # Big, as their sheets draw them (not shrunk)
        for name in ("android13", "cooler"):
            with self.subTest(character=name):
                fighter = Saiyan(200, 200, False, name)
                self.assertGreater(fighter.animator.image_by_name("IDLE Down").get_height(), 50)

    def test_vegito_keeps_his_feet_in_place_swinging_his_sword(self):
        vegito = Saiyan(200, 200, False, "vegito")
        vegito.update()

        def feet_x(image):
            vegito.image = image
            dx, dy = vegito.image_offset()
            mask = pygame.mask.from_surface(image)
            bottom = max(y for y in range(image.get_height()) for x in range(image.get_width()) if mask.get_at((x, y)))
            row = [x for x in range(image.get_width()) if mask.get_at((x, bottom))]
            return dx + sum(row) / len(row)

        idle = feet_x(vegito.animator.image_by_name("IDLE Right"))
        for index in range(0, 18, 3):
            pose = vegito.animator.image_by_name(f"Tech spirit_sword Right {index}")
            self.assertLess(abs(feet_x(pose) - idle), 4, index)


class TechniqueControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()

    def test_arrows_sit_on_top_of_the_ki_button_and_fire_once(self):
        controls = TouchControls((1200, 540))
        ki_x, ki_y = controls.buttons["special"]
        for name in ("tech_prev", "tech_next"):
            x, y = controls.arrows[name]
            self.assertLess(y, ki_y)
            self.assertEqual(controls._control_at((x, y)), name)
            event = pygame.event.Event(pygame.FINGERDOWN, finger_id=1, x=x / 1200, y=y / 540)
            controls.handle_event(event)
            self.assertTrue(controls.consume_action(name))
            self.assertFalse(controls.consume_action(name))
            controls.handle_event(pygame.event.Event(pygame.FINGERUP, finger_id=1, x=x / 1200, y=y / 540))
        self.assertLess(controls.arrows["tech_prev"][0], ki_x)
        self.assertGreater(controls.arrows["tech_next"][0], ki_x)

    def test_arrows_and_name_stay_on_screen(self):
        for size in ((1200, 540), (800, 480), (2400, 1080)):
            controls = TouchControls(size)
            screen = pygame.Surface(size)
            controls.draw(screen, "Instant Transmission")
            for name, (x, y) in controls.arrows.items():
                radius = controls.radius(name)
                self.assertTrue(pygame.Rect((0, 0), size).contains(
                    pygame.Rect(x - radius, y - radius, radius * 2, radius * 2)))


    def test_level_arrows_sit_on_the_transform_button_and_hide_without_a_choice(self):
        controls = TouchControls((1200, 540))
        transform_x, transform_y = controls.buttons["super"]
        self.assertLess(controls.arrows["form_prev"][0], transform_x)
        self.assertGreater(controls.arrows["form_next"][0], transform_x)
        self.assertLess(controls.arrows["form_prev"][1], transform_y)
        screen = pygame.Surface((1200, 540))
        controls.draw(screen, "Kamehameha", "SSJ3")
        self.assertEqual(controls._control_at(controls.arrows["form_next"]), "form_next")
        controls.draw(screen, "Kamehameha", None)
        self.assertNotEqual(controls._control_at(controls.arrows["form_next"]), "form_next")

class MakankosappoTests(unittest.TestCase):
    """Piccolo's: sparks at the forehead, then his own drilling beam."""

    def setUp(self):
        pygame.init()
        pygame.display.set_mode((8, 8))
        Config.init()
        if not os.path.exists("Graphics/assets/piccolo/base.png"):
            self.skipTest("Piccolo's sheets not installed (setup.sh)")

    def fight(self, form="base", facing="Right"):
        from combat import CombatSystem
        from saiyan import Saiyan
        piccolo = Saiyan(300, 300, False, "piccolo")
        piccolo.set_form(form)
        piccolo.facing = facing
        piccolo.face_idle()
        piccolo.update()
        combat = CombatSystem(piccolo, (800, 600))
        combat.selected_technique = [t.id for t in piccolo.techniques].index("special_beam_cannon")
        return piccolo, combat

    def test_the_sparks_gather_at_his_forehead(self):
        for facing in ("Right", "Left", "Down", "Up"):
            piccolo, combat = self.fight(facing=facing)
            self.assertTrue(combat.start_special())
            glow = next(e for e in combat.effects if isinstance(e, ChargeGlow))
            self.assertLess(glow.rect.centery, piccolo.rect.centery)
            self.assertTrue(piccolo.rect.collidepoint(glow.rect.center))

    def test_the_beam_spirals_without_a_seam(self):
        from effects import beam_pieces
        for form in ("base", "ssj"):
            piccolo, combat = self.fight(form)
            sprites = combat.technique.form_for(piccolo)
            pieces = beam_pieces(sprites)
            self.assertTrue(pieces["tile"])
            self.assertEqual(len(pieces["starts"]), 2)
            bodies = pieces["bodies"]
            self.assertEqual(len(bodies), 4)
            first = bodies[0]
            for step, body in enumerate(bodies):
                for x in range(body.get_width()):
                    for y in range(body.get_height()):
                        # Each step is the same spiral, 4 px further on
                        self.assertEqual(body.get_at((x, y)), first.get_at(((x - 4 * step) % 16, y)))

    def npc_charging(self):
        from combat import CombatSystem
        from npc import SaiyanNPC
        player = Saiyan(100, 300, False, "goku")
        player.update()
        piccolo = SaiyanNPC(220, 300, False, "piccolo", 0, [])
        piccolo.update()
        combat = CombatSystem(player, (800, 600))
        combat.heroes, combat.targets = [player], [piccolo]
        technique = next(t for t in piccolo.techniques if t.id == "special_beam_cannon")
        with patch("combat.pygame.time.get_ticks", return_value=0):
            self.assertTrue(combat.use_technique(piccolo, technique, player))
        return player, piccolo, combat, technique

    def advance(self, combat, now):
        with patch("combat.pygame.time.get_ticks", return_value=now):
            combat._update_npc_charges(now)

    def test_an_npc_charges_it_with_the_sparks_too(self):
        player, piccolo, combat, technique = self.npc_charging()
        self.assertEqual(piccolo.action["name"], "charging")
        self.advance(combat, technique.charge_ms * 0.7)
        self.assertEqual([type(e) for e in combat.effects], [ChargeGlow])
        self.assertLess(combat.effects[0].rect.centery, piccolo.rect.centery)
        # The player moved to its other side meanwhile: it fires that way
        player.position[0] = piccolo.position[0] + 120
        player.update()
        self.advance(combat, technique.charge_ms * 0.75)
        self.assertTrue(combat.effects[0].done)
        beam = combat.effects[-1]
        self.assertIsInstance(beam, Beam)
        hp = player.hp
        for _ in range(60):
            beam.update_effect([player])
        self.assertLess(player.hp, hp)

    def test_hitting_the_npc_stops_its_charge(self):
        player, piccolo, combat, technique = self.npc_charging()
        piccolo.take_damage(1, player.feet.center)
        self.advance(combat, 10 ** 5)
        self.assertFalse([e for e in combat.effects if isinstance(e, Beam)])
        self.assertTrue(all(e.done for e in combat.effects))

    def test_it_hits_at_the_end_of_the_beam(self):
        from npc import NPC
        piccolo, combat = self.fight()
        enemy = NPC(0, 0, False, "gohan", 0, [])
        enemy.position = [piccolo.position[0] + 120, piccolo.position[1]]
        enemy.update()
        beam = combat._release_by(piccolo, combat.technique, "Right", 1.0)
        for _ in range(60):
            beam.update_effect([enemy])
        self.assertIsInstance(beam, Beam)
        self.assertLess(enemy.hp, enemy.max_hp)
        self.assertTrue(beam.done)


if __name__ == "__main__":
    unittest.main()
