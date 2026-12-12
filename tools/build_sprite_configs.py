#!/usr/bin/env python3
"""Generate the sprite configs of the sheets from the dbz-assets repository.

The character sheets (downloaded by setup.sh) are grids of square cells, one
row per direction (Down, Left, Right, Up). Most use 32x32 cells from y=32
and the same columns for the moves every character has:

    0 idle, 2-5 walk, 6-9 run, 10-17 punches and kicks

The rest (hurt, guard, knock-out, transformation, technique poses) differs
per character and is listed in SHEETS below, with the layout of the sheets
that differ (Broly: 64x64 cells, no run).

Writes Config/characters/<name>/<form>.json, and in specials.json the
technique poses of those forms. The effects of the techniques (blasts,
beams, impacts...) come from the spritedatabase.net sheets kept in
Graphics/assets/effects/, or, for the characters that have none there
(Trunks, Broly), from the effects sheet of dbz-assets (EFFECTS_SHEET).

    python3 tools/build_sprite_configs.py
"""

import json
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRECTIONS = ("Down", "Right", "Left", "Up")
# The game mirrors the right-facing frames for the left
SOURCE_ROW = {"Down": "Down", "Right": "Right", "Left": "Right", "Up": "Up"}

# Layout of most sheets
CELL = 32
ROWS = {"Down": 32, "Left": 64, "Right": 96, "Up": 128}
WALK = [2, 3, 4, 5]
RUN = [6, 7, 8, 9]
# Four moves of three frames: punch, hook, knee and kick, second kick
ATTACK = [10, 11, 11, 12, 12, 13, 14, 15, 15, 16, 16, 17]

EFFECTS = "Graphics/assets/effects"
# Effects sheet of dbz-assets: frames on cells of two shades ("auto"
# background: the colour of each frame's own cell)
EFFECTS_SHEET = f"{EFFECTS}/sfx.png"

# Technique poses on each sheet: columns for all directions, or per
# direction; "row" takes them all from one row (poses drawn facing front)
GOKU_SSJ3_TECHNIQUES = {
    "energy_blast": {"pose": [24, 25, 26], "fire_at": 1},
    "kamehameha": {
        "pose": {"Down": [18, 20, 19], "Right": [18, 18, 18, 18, 20, 19], "Up": [18, 20, 19]},
        "fire_at": {"Right": 4, "Down": 1, "Up": 1},
    },
    "instant_transmission": {"vanish": [21, 22, 23]},
    # Both arms raised (front row): his Spirit Bomb (see SPIRIT_BOMB)
    "spirit_bomb": {"pose": [31, 31, 31, 31], "row": "Down", "fire_at": 3},
}
GOHAN_TECHNIQUES = {
    "energy_blast": {"pose": [24, 25, 26], "fire_at": 1},
    # Hands cupped at the hip (held while it charges), then thrust out
    "kamehameha": {"pose": [18, 18, 19, 20], "fire_at": 2},
    "ki_burst": {"pose": [31]},
}
VEGETA_TECHNIQUES = {
    "energy_blast": {"pose": [25, 26, 27], "fire_at": 1},
    "final_flash": {"pose": [21, 21, 24, 24], "fire_at": 2},
    # Big Bang Attack (as his effects sheet shows it): the arm thrust out,
    # then the palm lights up and the ball leaves it
    "big_bang": {"pose": [18, 18, 19, 19], "fire_at": 2},
}
TRUNKS_TECHNIQUES = {
    "energy_blast": {"pose": [29, 30, 31], "fire_at": 1},
    "burning_attack": {"pose": [29, 30, 30], "fire_at": 1},
    "sword_slash": {"pose": [32, 33, 34, 35], "fire_at": 1},
    "heat_dome": {"pose": [29, 29, 30, 30, 30], "fire_at": 2},
}
BROLY_TECHNIQUES = {
    "energy_blast": {"pose": [14, 15, 15], "fire_at": 1},
    "eraser_cannon": {"pose": [40, 41, 41], "row": "Down", "fire_at": 1},
    "blaster_shell": {"pose": [42, 43, 44, 45, 46], "row": "Down", "fire_at": 1},
}

SHEETS = [
    {
        "character": "goku", "form": "ssj3",
        "hurt": [28, 29], "block": 27, "special": [24, 25, 26],
        # The aura of the SSJ3 transformation is only on the old sheet
        "transform_old": {
            "sheet": f"{EFFECTS}/goku_ssj3.png", "background": (0, 128, 0),
            "boxes": [[10, 458, 32, 33], [49, 458, 32, 33], [86, 458, 32, 33], [126, 458, 32, 34],
                      [166, 458, 32, 34], [204, 458, 32, 34], [250, 458, 32, 34], [292, 458, 32, 34],
                      [338, 458, 32, 34], [381, 458, 32, 34], [423, 458, 32, 34], [466, 458, 32, 34],
                      [513, 458, 32, 33], [550, 458, 32, 33], [587, 458, 32, 33]],
        },
        "techniques": GOKU_SSJ3_TECHNIQUES,
        "effects": {"sheet": f"{EFFECTS}/goku_ssj3.png", "from_form": "ssj3"},
    },
    {
        "character": "gohan", "form": "base",
        "hurt": [28, 29], "block": 27, "special": [24, 25, 26],
        "faint": [44, 45, 46, 47], "transform": [63, 63, 64, 64, 65, 66, 65, 66, 67],
        "techniques": GOHAN_TECHNIQUES,
        "effects": {"sheet": f"{EFFECTS}/gohan_base.png", "from_form": "base"},
    },
    {
        "character": "gohan", "form": "ssj",
        "hurt": [28, 29], "block": 27, "special": [24, 25, 26],
        "techniques": GOHAN_TECHNIQUES,
        "effects": {"sheet": f"{EFFECTS}/gohan_base.png", "from_form": "base"},
    },
    {
        "character": "vegeta", "form": "base",
        "hurt": [29, 30], "block": 28, "special": [25, 26, 27],
        "faint": [45, 46, 47, 48], "transform": [52, 52, 53, 54, 53, 54, 55],
        "techniques": VEGETA_TECHNIQUES,
        "effects": {"sheet": f"{EFFECTS}/vegeta_ssj.png", "from_form": "ssj"},
    },
    {
        "character": "vegeta", "form": "ssj",
        "hurt": [29, 30], "block": 28, "special": [25, 26, 27],
        "techniques": VEGETA_TECHNIQUES,
        "effects": {"sheet": f"{EFFECTS}/vegeta_ssj.png", "from_form": "ssj"},
    },
    {
        "character": "trunks", "form": "base",
        "hurt": [36, 37], "block": 38, "special": [29, 30, 31],
        "faint": [52, 53, 54, 55], "transform": [58, 58, 59, 60, 61, 60, 61],
        "techniques": TRUNKS_TECHNIQUES,
    },
    {
        "character": "trunks", "form": "ssj",
        "hurt": [36, 37], "block": 38, "special": [29, 30, 31],
        "techniques": TRUNKS_TECHNIQUES,
    },
    {
        # Super Trunks (Ascended Super Saiyan): his SSJ sheet redrawn, same
        # columns. He transforms as into a Super Saiyan (no frames of his
        # own: the base sheet's, see saiyan.transform)
        "character": "trunks", "form": "ssj2",
        # (his redrawn 41 is a power stance, arms raised: not hurt)
        "hurt": [36, 37], "block": 38, "special": [29, 30, 31],
        "techniques": TRUNKS_TECHNIQUES,
    },
    {
        # Already the Legendary Super Saiyan: one form, bigger cells, and no
        # run (he walks faster instead); knocked out facing front
        "character": "broly", "form": "base",
        "cell": 64, "rows": {"Down": 64, "Left": 128, "Right": 192, "Up": 256},
        "walk": [2, 3, 4, 5], "run": [2, 3, 4, 5],
        "attack": [7, 7, 8, 12, 12, 13, 14, 15, 15, 9, 16, 16],
        "hurt": [18, 19], "block": 17, "special": [14, 15, 15],
        "faint": [21, 27, 28, 28], "faint_row": "Down",
        "techniques": BROLY_TECHNIQUES,
    },
] + []  # the characters added from the second dbz-assets batch: NEW_SHEETS below

# Techniques of the characters whose effects come from EFFECTS_SHEET: name,
# kind, and the effect frames (boxes on that sheet, facing right)
FIREBALL = [[8, 8, 16, 16], [24, 8, 16, 16], [40, 8, 16, 16], [56, 8, 16, 16]]
PURPLE_SPARK = [[72, 8, 16, 16]]
YELLOW_BALL = [[8, 88, 8, 8], [16, 88, 16, 16], [32, 88, 16, 16]]
YELLOW_BLAST = [[48, 88, 32, 16], [80, 88, 32, 16], [112, 80, 32, 32], [144, 80, 32, 32]]
CROSS_SLASH = [[40, 272, 16, 16], [56, 272, 32, 32], [88, 272, 32, 32], [120, 272, 32, 32]]
GREEN_BALL = [[8, 200, 8, 8], [16, 200, 16, 16], [32, 200, 16, 16]]
GREEN_FLYING_BALL = [[48, 192, 32, 32], [80, 192, 32, 32], [112, 192, 32, 32]]
STAR_EXPLOSION = [[16, 232, 16, 16], [32, 232, 32, 32], [64, 232, 32, 32], [96, 232, 32, 32],
                  [128, 232, 32, 32]]
WHITE_RINGS = [[152, 200, 8, 8], [160, 200, 16, 16], [176, 192, 32, 32], [208, 192, 32, 32]]
FIRE_EXPLOSION = [[88, 136, 16, 16], [104, 128, 32, 32], [136, 128, 32, 32]]

# Trunks' Heat Dome Attack: a big golden beam, charged in the hands, that
# bursts into a dome of light where it lands (see effects.HeatDome)
HEAT_DOME = ("Heat Dome Attack", "beam", ("borrow", "final_flash"),
             {"effect_scale": 2, "range_scale": 4,  # (SIGNATURE)
              "dome": {"radius": 70, "damage": 0.4}})

NEW_SPECIALS = {
    "trunks": [
        ("energy_blast", "Energy Blast", "projectile", {"projectile": FIREBALL, "hit": PURPLE_SPARK}),
        ("burning_attack", "Burning Attack", "ball",
         {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:], "hit": YELLOW_BLAST}),
        ("sword_slash", "Sword Slash", "burst", {"rings": CROSS_SLASH}),
        ("heat_dome", *HEAT_DOME[:3], HEAT_DOME[3]),
    ],
    "broly": [
        ("energy_blast", "Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
        ("eraser_cannon", "Eraser Cannon", "ball",
         {"grow": GREEN_BALL, "projectile": GREEN_FLYING_BALL, "hit": STAR_EXPLOSION}),
        ("blaster_shell", "Blaster Shell", "burst", {"rings": WHITE_RINGS}),
    ],
}

# ---- Second batch of dbz-assets characters -------------------------------------
# Legacy of Goku 2 sheets (Piccolo, the androids, Cell) and Buu's Fury ones
# (the others); "no run" sheets reuse the walk, 64 px sheets are the big
# characters (Cell, the Buus). Columns read off each sheet.
BIG = {"cell": 64, "rows": {"Down": 64, "Left": 128, "Right": 192, "Up": 256}}
NO_RUN = [2, 3, 4, 5]
LOG2_ATTACK = [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 16]


def techniques(*entries):
    """{technique id: pose spec} from (id, columns, fire_at[, row]); the
    columns the same for every direction, or {direction: columns}."""
    out = {}
    for entry in entries:
        technique_id, columns, fire_at = entry[:3]
        spec = {"pose": dict(columns) if isinstance(columns, dict) else list(columns)}
        if fire_at is not None:
            spec["fire_at"] = fire_at
        if len(entry) > 3:
            spec["row"] = entry[3]
        out[technique_id] = spec
    return out


PICCOLO = dict(attack=[10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 20], hurt=[35, 36], block=34,
               special=[28, 29, 31], faint=[50, 51, 52, 53],
               techniques=techniques(("energy_blast", [28, 29, 31], 2), ("special_beam_cannon", [31, 31, 32, 33, 32, 33], 2),
                                     ("ki_burst", [23, 24, 25, 26], None)))
ANDROID = dict(run=NO_RUN, attack=LOG2_ATTACK, hurt=[17, 18], block=19, special=[21, 22, 20],
               techniques=techniques(("energy_blast", [21, 22, 20], 2), ("power_blitz", [21, 22, 20], 2),
                                     ("barrier", [21, 22, 23], None)))
GOTEN = dict(hurt=[29, 30], block=28, special=[25, 26, 27], faint=[45, 46, 47, 48],
             techniques=techniques(("energy_blast", [25, 26, 27], 1), ("kamehameha", [18, 18, 19, 20], 2),
                                   ("ki_burst", [24, 24], None)))
KID_TRUNKS = dict(hurt=[25, 26], block=27, special=[21, 22, 23], faint=[39, 40, 41, 42],
                  # Only the side row draws the Burning Attack: facing front or
                  # back, his ki blast poses (the cells there are blank or idle)
                  techniques=techniques(("energy_blast", [21, 22, 23], 1),
                                        ("burning_attack", {"Down": [21, 22, 23], "Right": [43, 44, 45],
                                                            "Up": [21, 22, 23]}, 2),
                                        ("ki_burst", [24, 24], None)))
GOTENKS = dict(hurt=[22, 23], block=24, special=[19, 20, 21], faint=[39, 40, 41, 42],
               techniques=techniques(("energy_blast", [19, 20, 21], 1),
                                     ("super_ghost_kamikaze", [36, 37, 38, 35], 3),
                                     ("galactic_donut", [34, 34], 1)))
# His ghost poses (crouching, then spitting the ghost out) face left on
# the sheets: mirrored for the right
SAIYAMAN = dict(hurt=[28, 29], block=27, special=[24, 25, 26], faint=[44, 45, 46, 47],
                # Kamehameha: hands drawn back to his hip (18), then thrust out (19)
                techniques=techniques(("energy_blast", [24, 25, 26], 1), ("kamehameha", [18, 18, 18, 19, 19], 3),
                                      ("ki_burst", [31], None)))
# Guard: 23, the forearm up in front of the face (26 is a hit, leaning back)
VEGITO = dict(hurt=[24, 25], block=23, special=[20, 21, 22], faint=[40, 41, 42, 43],
              techniques=techniques(("energy_blast", [20, 21, 22], 1), ("final_kamehameha", [21, 21, 22, 22], 4),
                                    ("spirit_sword", [30, 31, 32], 6),
                                    # Big Bang Attack: the hand drawn back, then the arm out, palm open
                                    ("big_bang", [18, 18, 21, 22, 22], 3)))
# Androids 16, 19 and 20 (Legacy of Goku 2): no run, the punches and
# kicks from column 6, a guard, a hand held out for their blasts
# His sheet draws no moves facing back (its Up row stops after the walk):
# those of the front row instead. Its ki pose (20) is only drawn from the
# side (the front row's cell 20 is a small framed head): facing front or
# back, his arm thrust out (10)
ANDROID_16_KI = {"Down": [10, 10, 10], "Right": [20, 10, 10], "Up": [10, 10, 10]}
ANDROID_16 = dict(run=NO_RUN, attack=[10, 10, 11, 11, 12, 12, 13, 13, 10, 11, 12, 13], hurt=[15, 16],
                  block=14, special=ANDROID_16_KI, faint=[15, 16, 17, [608, 32, 32, 22]], faint_row="Down",
                  action_rows={"Up": "Down"},
                  techniques={technique_id: {**spec, "rows": {"Up": "Down"}} for technique_id, spec in techniques(
                      ("energy_blast", ANDROID_16_KI, 1),
                      ("hells_flash", {"Down": [10, 10, 10, 10], "Right": [20, 20, 10, 10], "Up": [10, 10, 10, 10]}, 2),
                      # The front row's cell 18 is blank: powering up there is 17 held
                      ("ki_burst", {"Down": [17, 17], "Right": [17, 18], "Up": [17, 17]}, None)).items()})
GERO_ANDROID = dict(run=NO_RUN, attack=LOG2_ATTACK[:-1] + [17], hurt=[21, 22], block=18, special=[19, 20, 20],
                    techniques=techniques(("eye_laser", [23, 23, 24], 1), ("photon_wave", [19, 20, 20], 2),
                                          ("energy_absorption", [19, 18], None)))
# Super Android 13 (Buu's Fury prototype): one grid of 64 px cells (cell n:
# column n % 10, row n // 10) facing front or left, so the side frames are
# mirrored for the right; Up uses the few drawn from behind
# Punches to the side (drawn facing left), uppercuts and swings facing front
_A13_SIDE_ATTACK = [22, 23, 23, 36, 29, 29, 53, 49, 49, 90, 91, 92]
_A13_FRONT_ATTACK = [24, 25, 26, 33, 34, 35, 28, 30, 31, 14, 18, 19]
# Shown as big as his sheet draws him. Hurt: shaking, sparks at his feet;
# knocked out: he breaks apart (his destruction frames)
ANDROID_13 = dict(cell=64, rows={"Down": 32, "Left": 32, "Right": 32, "Up": 32}, grid=10, flip_right=True,
                  idle={"Down": 0, "Right": 12, "Up": 10},
                  walk={"Down": [3, 4, 5, 6], "Right": [12, 13, 12, 13], "Up": [10, 11, 10, 60]},
                  run={"Down": [3, 4, 5, 6], "Right": [63, 64, 63, 64], "Up": [10, 11, 10, 60]},
                  attack={"Down": _A13_FRONT_ATTACK, "Right": _A13_SIDE_ATTACK, "Up": _A13_FRONT_ATTACK},
                  hurt=[76, 77], block=50,
                  special={"Down": [45, 46, 46], "Right": [12, 36, 36], "Up": [45, 46, 46]},
                  faint=[37, 38, 40, 42, 44], faint_row="Down",
                  techniques={"energy_blast": {"pose": {"Down": [45, 46, 46], "Right": [12, 36, 36],
                                                        "Up": [45, 46, 46]}, "fire_at": 1},
                              "sos_bomb": {"pose": [65, 66, 67, 68, 70, 71], "fire_at": 4, "row": "Down"},
                              "ki_burst": {"pose": [55, 51, 47], "row": "Down"}})
CELL_TECHNIQUES = (("energy_blast", [20, 21, 22], 1), ("kamehameha", [21, 21, 22, 23], 2))

# Future Gohan (LoG2, always a Super Saiyan, one arm): his front row has
# only his idle and walk, so facing down he uses his side frames to act
GOHAN_FUTURE = dict(
    run=NO_RUN, action_rows={"Down": "Right"},
    attack={"Down": [6, 7, 7, 8, 9, 9, 6, 7, 7, 8, 9, 9], "Right": [6, 7, 7, 8, 9, 9, 6, 7, 7, 8, 9, 9],
            "Up": [6, 10, 10, 11, 11, 12, 6, 10, 11, 11, 12, 12]},
    hurt={"Down": [10, 10], "Right": [10, 10], "Up": [7, 8]}, block={"Down": 6, "Right": 6, "Up": 9},
    special={"Down": [8, 9, 9], "Right": [8, 9, 9], "Up": [6, 9, 9]}, faint=[10, 11, 12, 13],
    techniques={"energy_blast": {"pose": {"Down": [8, 9, 9], "Right": [8, 9, 9], "Up": [6, 9, 9]},
                                 "fire_at": 1, "rows": {"Down": "Right"}},
                "masenko": {"pose": {"Down": [7, 7, 9], "Right": [7, 7, 9], "Up": [6, 6, 9]},
                            "fire_at": 2, "rows": {"Down": "Right"}},
                "ki_burst": {"pose": {"Down": [9, 9], "Right": [9, 9], "Up": [9, 9]}, "rows": {"Down": "Right"}}})
# Future Trunks as a teen (LoG2): run 6-9, strikes from 10
TRUNKS_TEEN = dict(run=[6, 7, 8, 9], attack=list(range(10, 22)), hurt=[25, 26], block=22, special=[23, 24, 24],
                   faint=[30, 31, 32],
                   techniques=techniques(("energy_blast", [23, 24, 24], 1), ("burning_attack", [22, 23, 24], 2),
                                         ("ki_burst", [27, 28], None)))

# ---- Third batch: Legacy of Goku 2 / Buu's Fury fighters, Goku Black ---------------
# Small LoG2 sheets: idle, walk 2-5, punches and kicks from 6, then hurt,
# guard, a pose for blasts, knocked out lying (no run: they walk faster)
KRILLIN = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 9, 10, 11, 11, 12, 12], hurt=[13, 14], block=16,
               special=[11, 12, 12], faint=[25, 26, 27, 28],
               techniques=techniques(("energy_blast", [11, 12, 12], 1), ("kamehameha", [10, 10, 11, 12], 2),
                                     ("destructo_disc", [18, 20, 20], 2)))
TIEN = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 10, 11, 11, 12, 12, 13], hurt=[17, 18], block=14,
            special=[15, 16, 16], faint=[30, 31, 32, [1056, 96, 32, 29]],
            techniques=techniques(("energy_blast", [15, 16, 16], 1), ("dodon_ray", [15, 15, 16], 2),
                                  ("tri_beam", [16, 16, 16, 16], 2)))
YAMCHA = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 10, 11, 11, 12, 12, 13], hurt=[18, 19], block=17,
              special=[15, 16, 16], faint=[30, 31, 32, 33],
              techniques=techniques(("energy_blast", [15, 16, 16], 1), ("spirit_ball", [15, 16, 16], 2),
                                    ("wolf_fang_fist", [7, 8, 9, 10, 11, 12], None)))
# Cell Jr: idle, walk and four strikes only (column 1 is empty in his back
# row): each move winds up (6) then strikes; hit, he leans back (6)
CELL_JR = dict(run=NO_RUN, attack=[6, 7, 7, 6, 8, 8, 6, 9, 9, 7, 8, 9], hurt=[6, 0], block=0,
               special=[6, 7, 7], techniques=techniques(("energy_blast", [6, 7, 7], 1),
                                                        ("kamehameha", [6, 6, 7, 7], 2)))
CELL_JR["techniques"]["kamehameha"]["erase_swoosh"] = True
# Frieza (final form) and Cooler (final form, a big 64 px sheet): the
# Death Beam from a fingertip (column 11 / 12), a ball held up (19)
FRIEZA = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 10, 12, 12, 15, 16, 17], hurt=[21, 22], block=23,
              special=[18, 20, 20],
              techniques=techniques(("energy_blast", [18, 20, 20], 1), ("death_beam", [11, 11, 11], 1),
                                    ("death_ball", [19, 19, 19, 20], 3)))
COOLER = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 10, 11, 12, 14, 15, 16], hurt=[21, 22], block=23,
              special=[18, 20, 20],
              techniques=techniques(("energy_blast", [18, 20, 20], 1), ("death_beam", [12, 12, 12], 1),
                                    ("supernova", [19, 19, 19, 20], 3)))
# Goku at the end of Z (Buu's Fury): an arm raised for the Spirit Bomb (18)
GOKU_END_OF_Z = dict(run=NO_RUN, attack=[6, 7, 7, 8, 8, 9, 10, 11, 11, 12, 12, 13], hurt=[15, 16], block=14,
                     special=[6, 7, 7],
                     techniques=techniques(("energy_blast", [6, 7, 7], 1), ("kamehameha", [6, 6, 7, 7], 2),
                                           ("spirit_bomb", [18, 18, 18, 18], 3)))
GOKU_END_OF_Z["techniques"]["kamehameha"]["erase_swoosh"] = True
# Big LoG2 sheets: run 6-9, twelve strikes from 10, then their own moves;
# their transformation is in the front row
LOG2_STRIKES = list(range(10, 22))
GOHAN_TEEN = dict(run=[6, 7, 8, 9], attack=LOG2_STRIKES, hurt=[35, 36], block=37, special=[28, 29, 30],
                  faint=[50, 51, 52, 53],
                  techniques=techniques(("energy_blast", [28, 29, 30], 1), ("kamehameha", [28, 28, 32, 33], 2),
                                        ("masenko", [39, 41, 30], 2)))
GOHAN_ULTIMATE = dict(run=[6, 7, 8, 9], attack=[10, 11, 11, 12, 12, 13, 14, 15, 15, 16, 16, 17], hurt=[28, 29],
                      block=30, special=[24, 25, 26], faint=[44, 45, 46, 47],
                      techniques=techniques(("energy_blast", [24, 25, 26], 1),
                                            ("kamehameha", [18, 18, 19, 20], 2), ("masenko", [31, 31, 26], 2)))
# (41 is an arm held out, not a guard: 40, forearms up in front of the face)
GOKU_LOG2 = dict(run=[6, 7, 8, 9], attack=LOG2_STRIKES, hurt=[38, 39], block=40, erase_sparks="Block", special=[35, 36, 37],
                 faint=[54, 55, 56, 57],
                 techniques={**techniques(("energy_blast", [35, 36, 37], 1), ("kamehameha", [31, 31, 32, 33], 2),
                                          ("spirit_bomb", [34, 34, 34, 34], 3)),
                             "instant_transmission": {"vanish": [23, 23, 23]}})
TRUNKS_FUTURE = dict(run=[6, 7, 8, 9], attack=LOG2_STRIKES, hurt=[36, 37], block=38, special=[29, 30, 31],
                     faint=[52, 53, 54, 55],
                     techniques=techniques(("energy_blast", [29, 30, 31], 1), ("burning_attack", [30, 31, 31], 1),
                                           ("sword_slash", [23, 24, 27, 33, 34, 35], None),
                                           ("heat_dome", [29, 29, 30, 30, 30], 2)))
# (erase_spill: the shadow of the frames above his run right / left
# spills a black line into their top pixel row)
VEGETA_LOG2 = dict(run=[6, 7, 8, 9], attack=LOG2_STRIKES, hurt=[35, 36], block=37, special=[28, 29, 29],
                   faint=[51, 52, 53, 54], erase_spill=True,
                   techniques=techniques(("energy_blast", [28, 29, 29], 1), ("big_bang", [28, 28, 29, 30, 30], 3),
                                         ("final_flash", [30, 31, 32, 33], 2)))
# Goku Black: no grid, each frame in a box of its own (detect_cells), rows
# front / right / left / back and one of his moves ("Extra": Kamehameha,
# Instant Transmission); Super Saiyan Rosé below, laid out the same
GOKU_BLACK_SHEET = "Graphics/assets/goku_black/sheet.png"
_BLACK_STRIKES = [6, 7, 7, 8, 8, 9, 10, 11, 11, 12, 13, 14]


def goku_black(top):
    """One form of Goku Black, its rows from y=top on his sheet."""
    bands = {"Down": (top, top + 33), "Right": (top + 34, top + 67), "Up": (top + 118, top + 151),
             "Extra": (top + 157, top + 190)}
    return dict(sheet=GOKU_BLACK_SHEET, cells={"bands": bands, "background": (0, 128, 128),
                                               "cell_background": (0, 64, 64)},
                clear=[(0, 128, 128), (0, 64, 64), (0, 80, 80)],
                walk=[1, 2, 3, 4], run=[1, 2, 3, 4], attack=_BLACK_STRIKES,
                hurt={"Down": [15, 16], "Right": [15, 16], "Up": [15, 15]},
                block={"Down": 17, "Right": 14, "Up": 16}, special=[6, 7, 7],
                techniques={**techniques(("energy_blast", [1, 4, 4], 1, "Extra"),
                                         ("black_kamehameha", [2, 3, 5, 6], 2, "Extra"),
                                         ("rose_sphere", [2, 3, 5, 6], 2, "Extra")),
                            "instant_transmission": {"vanish": [7, 8, 8], "row": "Extra"}})

# ---- Babidi's servants, his ship's guardians and the Other World fighters
# (Buu's Fury sheets). Grid sheets: Babidi, Pikkon, Olibu, Mini-Yakon and
# Super Janemba (64 px cells). No run: their walk, faster
BABIDI = dict(run=NO_RUN, attack=[9, 9, 10, 10, 11, 11, 9, 10, 11, 9, 10, 11], hurt=[6, 7], block=8,
              special=[10, 11, 11],
              # Spells: arms raised (10, 11)
              techniques=techniques(("energy_blast", [9, 10, 11], 2), ("magic_ball", [10, 10, 11, 11], 2),
                                    ("barrier", [10, 11], None)))
PIKKON = dict(run=NO_RUN, attack=[7, 7, 8, 8, 9, 10, 10, 11, 12, 13, 14, 15], hurt=[18, 19], block=17,
              special=[20, 16, 16], faint=[27, 28, 29, 30],
              # Thunder Flash: the ball raised over his head (20, 21), then
              # thrown (16); Hurricane: spinning (7, 8)
              techniques=techniques(("energy_blast", [20, 16, 16], 1), ("thunder_flash", [20, 21, 21, 16], 3),
                                    ("hurricane", [7, 8, 7, 8], 1)))
OLIBU = dict(run=NO_RUN, attack=[6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 6, 7], hurt=[12, 13], block=11,
             special=[14, 6, 6],
             techniques=techniques(("energy_blast", [14, 6, 6], 1), ("power_ball", [14, 14, 6, 6], 2),
                                   ("ki_burst", [14, 14], None)))
# Mini-Yakon: his tongue out (6, 7), mouth wide open to swallow the light (9)
YAKON = dict(run=NO_RUN, attack=[3, 3, 4, 4, 6, 6, 7, 7, 3, 4, 6, 7], hurt=[8, 9], block=5, special=[6, 7, 7],
             techniques=techniques(("energy_blast", [6, 7, 7], 1), ("dark_ball", [6, 6, 7], 2),
                                   ("light_absorption", [9, 9], None)))
# Super Janemba: his sword drawn (11 to 13); Rakshasa's Claw, the sword
# spun in front of him, arms out, only drawn from the side (21 to 26);
# knocked out, he breaks apart (facing front, 19 to 29)
JANEMBA = dict(sheet="Graphics/assets/janemba/super.png", **BIG, run=NO_RUN,
               attack=[6, 6, 7, 7, 8, 8, 9, 9, 10, 12, 13, 14], hurt=[16, 17], block=18, special=[6, 6, 6],
               faint=[21, 23, 25, 27], faint_row="Down",
               techniques=techniques(("energy_blast", [6, 6, 6], 1), ("dimension_sword", [11, 12, 13, 13], 1),
                                     ("rakshasas_claw", [21, 22, 23, 24, 25, 26], 2, "Right")))

# Free-form sheets (no grid, frames of all sizes): Dabura, Pui Pui and Yamu,
# drawn bigger than the game's sprites (scaled down to stand a head or so
# above Goku).
# Their frames' boxes, per direction, in the order the moves below use
DABURA_BOXES = {
    # Front: idle, walk, strikes, hurt, guard, crouched charging, spitting,
    # laughing, dizzy
    "Down": [[36, 138, 47, 63], [100, 138, 47, 63], [173, 138, 62, 63], [243, 140, 50, 61], [301, 138, 62, 63],
             [371, 140, 50, 61], [246, 376, 54, 60], [312, 376, 52, 60], [376, 380, 44, 56], [440, 387, 44, 49],
             [97, 303, 52, 62], [160, 306, 59, 59], [95, 545, 56, 56], [525, 303, 49, 57], [589, 301, 49, 57],
             [528, 473, 47, 62], [592, 473, 47, 62], [528, 546, 47, 59], [592, 546, 47, 59],
             [525, 385, 53, 63], [587, 383, 55, 65], [653, 385, 53, 63], [715, 383, 55, 65],
             [527, 195, 47, 63], [591, 198, 47, 60]],
    # Side (facing right): idle, walk, strikes, hurt, guard
    "Right": [[40, 207, 33, 63], [103, 207, 33, 63], [176, 209, 48, 61], [242, 209, 40, 61], [301, 209, 52, 61],
              [247, 445, 52, 60], [305, 447, 64, 58], [376, 445, 51, 60], [440, 449, 47, 56],
              [92, 380, 51, 56], [161, 375, 49, 61], [165, 544, 40, 56]],
    # Back: idle, walk, strikes, hurt, guard
    "Up": [[37, 67, 47, 64], [101, 67, 47, 64], [181, 69, 47, 62], [237, 69, 62, 62], [307, 68, 49, 63],
           [367, 68, 55, 63], [431, 68, 54, 63], [499, 68, 49, 63], [246, 304, 55, 61], [306, 305, 61, 60],
           [370, 305, 62, 60], [435, 309, 61, 56], [92, 450, 62, 55], [156, 446, 62, 59], [30, 544, 57, 56]],
}
MAGENTA = (255, 0, 255)
DABURA = dict(sheet="Graphics/assets/dabura/base.png", cells={"boxes": DABURA_BOXES, "background": MAGENTA},
              anchor_feet=True,
              walk={"Down": [2, 3, 4, 5], "Right": [2, 3, 4, 3], "Up": [2, 3, 4, 5]},
              run={"Down": [2, 3, 4, 5], "Right": [2, 3, 4, 3], "Up": [4, 5, 6, 7]},
              attack={"Down": [6, 6, 7, 7, 8, 8, 9, 9, 6, 7, 8, 9], "Right": [5, 5, 6, 6, 7, 7, 8, 8, 5, 6, 7, 8],
                      "Up": [8, 8, 9, 9, 10, 10, 11, 11, 8, 9, 10, 11]},
              hurt={"Down": [10, 11], "Right": [9, 10], "Up": [12, 13]}, block={"Down": 12, "Right": 11, "Up": 14},
              special={"Down": [13, 14, 14], "Right": [1, 5, 5], "Up": [0, 8, 8]},
              # Stone Spit: only drawn facing front (15 to 18)
              techniques={**techniques(("energy_blast", {"Down": [13, 6, 6], "Right": [1, 5, 5], "Up": [0, 8, 8]}, 1),
                                       ("evil_impulse", {"Down": [13, 14, 14], "Right": [1, 5, 8],
                                                         "Up": [0, 8, 11]}, 2)),
                          "stone_spit": {"pose": {"Down": [15, 16, 17, 18], "Right": [15, 16, 17, 18],
                                                  "Up": [15, 16, 17, 18]},
                                         "rows": {"Right": "Down", "Up": "Down"}, "fire_at": 2}})
# Dabura's spit, drawn on his sheet
DABURA_SPIT = [[465, 589, 9, 9], [496, 588, 9, 9]]
PUIPUI_BOXES = {
    # Front: idle, walk, strikes (a punch, a spinning slash), hurt
    "Down": [[1, 2, 23, 44], [26, 2, 23, 44], [50, 1, 21, 45], [73, 2, 21, 44], [96, 1, 21, 45], [119, 2, 21, 44],
             [1, 54, 25, 45], [28, 61, 28, 38], [58, 63, 28, 36], [88, 62, 26, 37],
             [4, 109, 25, 46], [33, 115, 26, 40]],
    # Side (facing right): idle, walk, strikes, hurt, standing back up
    "Right": [[287, 2, 22, 44], [312, 2, 22, 44], [335, 2, 28, 44], [366, 1, 23, 45], [391, 2, 26, 44],
              [245, 54, 26, 45], [274, 54, 32, 45], [309, 55, 32, 44], [346, 54, 29, 45],
              [184, 110, 29, 45], [220, 114, 30, 41], [255, 110, 28, 45]],
    # Back: idle, walk, strikes, hurt
    "Up": [[157, 2, 23, 44], [182, 1, 21, 45], [204, 2, 23, 44], [229, 1, 21, 45], [252, 2, 23, 44],
           [118, 55, 27, 46], [148, 48, 32, 51], [183, 49, 30, 50], [218, 52, 24, 47],
           [94, 103, 25, 52], [126, 116, 25, 39], [154, 112, 21, 43]],
}
BF_SKY = (0, 128, 255)
PUIPUI = dict(sheet="Graphics/assets/puipui/base.png", cells={"boxes": PUIPUI_BOXES, "background": BF_SKY},
              anchor_feet=True,
              walk={"Down": [2, 3, 4, 5], "Right": [1, 2, 3, 4], "Up": [1, 2, 3, 4]},
              run={"Down": [2, 3, 4, 5], "Right": [1, 2, 3, 4], "Up": [1, 2, 3, 4]},
              attack={"Down": [6, 6, 7, 7, 8, 8, 9, 9, 6, 7, 8, 9], "Right": [5, 5, 6, 6, 7, 7, 8, 8, 5, 6, 7, 8],
                      "Up": [5, 5, 6, 6, 7, 7, 8, 8, 5, 6, 7, 8]},
              hurt={"Down": [10, 11], "Right": [9, 10], "Up": [9, 10]}, block={"Down": 1, "Right": 11, "Up": 11},
              special={"Down": [0, 6, 6], "Right": [0, 8, 8], "Up": [0, 5, 5]},
              techniques=techniques(("energy_blast", {"Down": [0, 6, 6], "Right": [5, 8, 8], "Up": [0, 5, 5]}, 1),
                                    ("zoon_ball", {"Down": [0, 6, 6, 6], "Right": [5, 5, 8, 8], "Up": [0, 5, 5, 5]}, 2),
                                    ("spin_kick", {"Down": [7, 8], "Right": [6, 7], "Up": [6, 7]}, None)))
YAMU_BOXES = {
    # Front: idle, walk, strikes, hurt, guard, arms flung out
    "Down": [[1, 5, 35, 60], [1, 70, 28, 58], [31, 68, 33, 60], [66, 70, 28, 58], [97, 68, 33, 60],
             [2, 130, 36, 63], [43, 142, 44, 51], [91, 145, 47, 48], [141, 142, 46, 51],
             [5, 198, 32, 64], [40, 198, 32, 64], [177, 6, 26, 59], [3, 265, 52, 61]],
    # Side (facing right): idle, walk, strikes, hurt, guard, his energy
    # absorber (45 to 47), then knocked out (kneeling, lying on his back)
    "Right": [[75, 5, 24, 60], [146, 69, 35, 59], [184, 67, 27, 61], [213, 69, 38, 59], [253, 67, 26, 61],
              [193, 133, 44, 60], [241, 131, 63, 62], [309, 137, 51, 56], [367, 135, 40, 58],
              [122, 202, 28, 60], [165, 208, 41, 54], [207, 6, 30, 59],
              [193, 271, 55, 55], [255, 271, 55, 55], [317, 271, 55, 55],
              [60, 277, 41, 49], [379, 283, 56, 43]],
    # Back: idle, walk, strikes, hurt, guard
    "Up": [[128, 5, 35, 60], [287, 69, 32, 59], [321, 67, 32, 61], [356, 69, 32, 59], [390, 66, 34, 64],
           [418, 134, 40, 59], [461, 129, 46, 64], [510, 129, 52, 64], [580, 133, 32, 60],
           [245, 198, 32, 64], [283, 202, 32, 60], [241, 8, 26, 57]],
}
YAMU = dict(sheet="Graphics/assets/yamu/base.png", cells={"boxes": YAMU_BOXES, "background": BF_SKY},
            anchor_feet=True, walk=[1, 2, 3, 4], run=[1, 2, 3, 4],
            attack=[5, 5, 6, 6, 7, 7, 8, 8, 5, 6, 7, 8], hurt=[9, 10], block=11,
            special={"Down": [12, 12, 12], "Right": [12, 13, 14], "Up": [0, 5, 5]}, faint=[10, 15, 16, 16],
            techniques=techniques(("energy_blast", {"Down": [5, 6, 6], "Right": [5, 6, 6], "Up": [5, 6, 6]}, 1),
                                  ("energy_absorber", {"Down": [12, 12], "Right": [12, 13, 14, 13, 14],
                                                       "Up": [5, 5]}, None),
                                  ("ki_burst", {"Down": [12, 12], "Right": [8, 8], "Up": [8, 8]}, None)))

NEW_SHEETS = [
    {"character": "piccolo", "form": "base", "transform": [56, 57, 57, 58, 59], **PICCOLO},
    {"character": "piccolo", "form": "ssj", **PICCOLO},
    {"character": "android17", "form": "base", **ANDROID, "faint": [29, 30, 31, 32], "faint_row": "Down"},
    {"character": "android18", "form": "base", **ANDROID},
    {"character": "android13", "form": "base", **ANDROID_13},
    {"character": "krillin", "form": "base", **KRILLIN},
    {"character": "tien", "form": "base", **TIEN},
    {"character": "yamcha", "form": "base", **YAMCHA},
    {"character": "cell_jr", "form": "base", **CELL_JR},
    {"character": "frieza", "form": "base", **FRIEZA},
    {"character": "cooler", "form": "base", **BIG, **COOLER},
    {"character": "goku_end_of_z", "form": "base", **GOKU_END_OF_Z},
    {"character": "gohan_teen", "form": "base", "transform": [57, 58, 59, 60], **GOHAN_TEEN},
    {"character": "gohan_teen", "form": "ssj", "transform": [56, 57, 58, 59], **GOHAN_TEEN},
    {"character": "gohan_teen", "form": "ssj2", **{**GOHAN_TEEN, "faint": [42, 43, 44, 45]}},
    {"character": "gohan_ultimate", "form": "base", **GOHAN_ULTIMATE},
    {"character": "goku_log2", "form": "base", "transform": [60, 61, 62, 63], **GOKU_LOG2,
     # (a stray line runs under these cells)
     "faint": [[c * 32, 96, 32, 31] for c in (54, 55, 56, 57)]},
    {"character": "goku_log2", "form": "ssj", **GOKU_LOG2},
    {"character": "trunks_future", "form": "base", "transform": [58, 59, 60, 61], **TRUNKS_FUTURE},
    {"character": "trunks_future", "form": "ssj", **TRUNKS_FUTURE},
    {"character": "vegeta_log2", "form": "base", "transform": [57, 58, 59, 60], **VEGETA_LOG2},
    {"character": "vegeta_log2", "form": "ssj", **VEGETA_LOG2},
    # Super Vegeta (Ascended Super Saiyan): his SSJ sheet redrawn, same
    # columns; he transforms as into a Super Saiyan (the base sheet's
    # frames, see saiyan.transform)
    {"character": "vegeta_log2", "form": "ssj2", **VEGETA_LOG2},
    # Majin Vegeta: Buu's Fury SSJ Vegeta's layout, the Majin M on his
    # forehead; only this form (always a Super Saiyan, see roster.json)
    # His knock-out: staggering, on one knee, down, lying with his hair gone
    # black (what is left of him after his Final Explosion)
    {"character": "majin_vegeta", "form": "ssj", "hurt": [29, 30], "block": 28, "special": [25, 26, 27],
     "faint": [41, 42, 43, 44],
     "techniques": {**VEGETA_TECHNIQUES,
                    # Final Explosion: fists clenched, tense, while it charges
                    # (seen from behind: his arms in), then arms flung out,
                    # screaming, as he blows up
                    "final_explosion": {"pose": {"Down": [41, 20, 21, 20, 21], "Right": [41, 20, 21, 20, 21],
                                                 "Up": [24, 20, 21, 20, 21]}, "fire_at": 1}}},
    {"character": "gohan_future", "form": "ssj", **GOHAN_FUTURE},
    {"character": "trunks_teen", "form": "base", **TRUNKS_TEEN},
    {"character": "goku_black", "form": "base", **goku_black(4)},
    {"character": "goku_black", "form": "ssj", **goku_black(204)},
    {"character": "android16", "form": "base", **ANDROID_16},
    {"character": "android19", "form": "base", **GERO_ANDROID},
    {"character": "android20", "form": "base", **GERO_ANDROID},
    # His sheet draws no fusion facing back: the side one instead
    {"character": "goten", "form": "base", "transform": [52, 52, 53, 54, 55, 56], "fuse": [57, 58],
     "fuse_rows": {"Up": "Right"}, **GOTEN},
    {"character": "goten", "form": "ssj", **{**GOTEN, "faint": [41, 42, 43, 44]}},
    # His sheet draws the fusion only from the side: facing front or back
    # too (the front row's cells there are his Super Saiyan pose and a blank)
    {"character": "kid_trunks", "form": "base", "transform": [48, 48, 49, 50, 51], "fuse": [51, 52],
     "fuse_rows": {"Down": "Right", "Up": "Right"}, **KID_TRUNKS},
    {"character": "kid_trunks", "form": "ssj", **{**KID_TRUNKS, "faint": [35, 36, 37, 38]}},
    # Gotenks is always a Super Saiyan; his SSJ sheet turns him into SSJ3.
    # Before he splits (the fusion's time is up) his hair goes back to black
    {"character": "gotenks", "form": "base", "transform": [48, 49, 50, 51, 52],
     **{**GOTENKS, "faint": [43, 44, 45, 46],
        "techniques": techniques(("energy_blast", [19, 20, 21], 1),
                                            ("super_ghost_kamikaze", [40, 41, 42, 39], 3),
                                            ("galactic_donut", [34, 34], 1))}},
    {"character": "gotenks", "form": "ssj", "transform": [42, 43, 44, 45], "defuse": [48, 49, 50], **GOTENKS},
    {"character": "gotenks", "form": "ssj3", "defuse": [43, 44, 45], **GOTENKS},
    {"character": "gohan_great_saiyaman", "form": "base", "transform": [57, 57, 58, 59, 60, 61], **SAIYAMAN},
    {"character": "gohan_great_saiyaman", "form": "ssj", **SAIYAMAN},
    {"character": "vegito", "form": "base", "transform": [32, 33, 33, 34, 35, 36], **VEGITO},
    # Super Saiyan: the effects sheet's sword frames are black-haired, so
    # his Spirit Sword is his own widest swings
    {"character": "vegito", "form": "ssj", **{**VEGITO, "techniques": {
        **VEGITO["techniques"],
        "spirit_sword": {"pose": {"Down": [11, 12, 16, 16], "Right": [12, 15, 16, 16], "Up": [12, 15, 16, 16]},
                         "fire_at": 1}}}},
    {"character": "vegito", "form": "ssjb", "sheet": "Graphics/assets/vegito/ssjb.png"},
    # Gogeta is always a Super Saiyan; his black-haired frames are his
    # fusion running out
    {"character": "gogeta", "form": "ssj", "hurt": [29, 30], "block": 28, "special": [22, 23, 24],
     "faint": [45, 46, 47, 48], "defuse": [47, 48],
     "techniques": techniques(("energy_blast", [22, 23, 24], 1),
                              # Hands cupped at the hip, then thrust out (facing up, the second
                              # thrust is a faded frame: the first is held)
                              ("big_bang_kamehameha", {"Down": [18, 18, 19, 20], "Right": [18, 18, 19, 20],
                                                       "Up": [18, 18, 19, 19]}, 2),
                              ("soul_punisher", [45, 46, 46], 2, "Down"))},
    # Cell: the transformation frames turn him into his next form (played
    # while he absorbs an android, see the "evolve" techniques)
    {"character": "cell_imperfect", "form": "base", **BIG, "attack": list(range(6, 18)), "run": NO_RUN,
     "hurt": [27, 28], "block": 29, "special": [20, 21, 22], "faint": [36, 37, 38, 39],
     "transform": [24, 25, 26, 36, 37, 38, 39], "techniques": techniques(*CELL_TECHNIQUES)},
    {"character": "cell_semi_perfect", "form": "base", **BIG, "attack": list(range(6, 18)), "run": NO_RUN,
     "hurt": [28, 29], "block": 30, "special": [20, 21, 22], "faint": [36, 37, 38, 39],
     "transform": [24, 25, 36, 37, 38, 39, 42, 43], "techniques": techniques(*CELL_TECHNIQUES)},
    {"character": "cell_perfect", "form": "base", **BIG, "attack": list(range(6, 18)), "run": NO_RUN,
     "hurt": [24, 25], "block": 26, "special": [20, 21, 22], "faint": [32, 33, 34, 35],
     # His Super Kamehameha: a longer wind-up, hands cupped at his side
     "techniques": techniques(*CELL_TECHNIQUES, ("super_kamehameha", [21, 21, 21, 22, 23, 23], 3),
                              ("perfect_barrier", [26, 27], None))},
    # Majin Buu: walks on 1-4 (5 is his cape wrapped, not a step), guards
    # with 21, swings (6-9) then his flying tackle (16-17), raises his
    # arms for a blast (18-20), falls (37-40)
    {"character": "buu", "form": "base", **BIG, "walk": [1, 2, 3, 4], "run": [1, 2, 3, 4],
     "attack": [6, 7, 7, 8, 8, 9, 9, 16, 17, 17, 6, 7], "hurt": [22, 23], "block": 21,
     "special": [18, 19, 20], "faint": [37, 38, 39, 40],
     "techniques": techniques(("energy_blast", [18, 19, 20], 2), ("candy_beam", [12, 13, 13], 1),
                              ("rage", [32, 33, 34, 35], None))},
    # (his Steam Rage: BUU_STEAM, added below)
    {"character": "kid_buu", "form": "base", "rows": {**ROWS, "Charge": 192}, "run": NO_RUN,
     "attack": list(range(6, 18)), "hurt": [18, 19], "block": 20, "special": [12, 12, 13],
     "faint": [[192 + 32 * i, 192, 32, 64] for i in range(11)],
     "techniques": techniques(("energy_blast", [12, 12, 13], 1), ("planet_burst", [1, 2, 3, 4], 3, "Charge"),
                              ("rage", [0, 1], None, "Charge"))},
    {"character": "super_buu", "form": "base", **BIG, "run": NO_RUN,
     "attack": [6, 7, 8, 9, 10, 10, 11, 12, 12, 16, 17, 18], "hurt": [23, 24], "block": 25,
     "special": [13, 14, 14], "faint": [35, 36, 37, 38],
     "techniques": techniques(("energy_blast", [13, 14, 14], 1), ("human_extinction", [19, 20, 21], 1),
                              ("rage", [38, 39, 40], None, "Down"))},
    {"character": "super_buu_gotenks", "form": "base", **BIG, "run": NO_RUN,
     "attack": [6, 7, 8, 9, 9, 10, 12, 13, 14, 15, 15, 6], "hurt": [18, 19], "block": 21,
     "special": [16, 17, 17], "faint": [26, 27, 28, 29],
     "techniques": techniques(("energy_blast", [16, 17, 17], 1), ("human_extinction", [15, 16, 17], 1),
                              ("rage", [29, 30, 31], None, "Down"))},
    {"character": "super_buu_gohan", "form": "base", **BIG, "run": NO_RUN,
     "attack": [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 15, 6], "hurt": [27, 28], "block": 29,
     "special": [23, 24, 25], "faint": [39, 40, 41, 42],
     "techniques": techniques(("energy_blast", [23, 24, 25], 1), ("human_extinction", [14, 24, 25], 1),
                              ("rage", [42, 43, 44], None, "Down"))},
    {"character": "babidi", "form": "base", **BABIDI},
    {"character": "pikkon", "form": "base", "sheet": "Graphics/assets/pikkon/base.png", **PIKKON},
    {"character": "olibu", "form": "base", **OLIBU},
    {"character": "yakon", "form": "base", **YAKON},
    {"character": "janemba", "form": "base", **JANEMBA},
    {"character": "dabura", "form": "base", **DABURA, "scale": 0.65},
    {"character": "puipui", "form": "base", **PUIPUI, "scale": 0.8},
    {"character": "yamu", "form": "base", **YAMU, "scale": 0.6},
]
# Gotenks' ghost poses (crouching, then spitting the ghost out) face left
# on his sheets: mirrored for the right
for _sheet in NEW_SHEETS:
    if _sheet["character"] == "gotenks":
        _sheet["techniques"]["super_ghost_kamikaze"]["right_flip"] = True
SHEETS += NEW_SHEETS

# Effects borrowed from another character's techniques (read from its
# specials.json): (character, technique id)
BORROWED = {
    "gohan_beam": ("gohan", "kamehameha"),
    "gohan_blast": ("gohan", "energy_blast"),
    "gohan_burst": ("gohan", "ki_burst"),
    "final_flash": ("vegeta", "final_flash"),
    "big_bang": ("vegeta", "big_bang"),
}
# Buu's Fury sheets of Vegito, Gotenks and Majin Buu with their techniques'
# effects (setup.sh: Graphics/assets/effects/<name>_fx.gif), one background
# colour each; boxes read off the sheets
VEGITO_FX = f"{EFFECTS}/vegito_fx.gif"
GOTENKS_FX = f"{EFFECTS}/gotenks_fx.gif"
BUU_FX = f"{EFFECTS}/buu_fx.gif"
BF_BLUE = (13, 107, 247)
# Vegito's second effects sheet (its own transparency), drawn at about twice
# the game's size: its beam pieces are shrunk ("scale")
VEGITO_FX2 = f"{EFFECTS}/vegito_fx2.png"
VEGITO_FINAL_KAMEHAMEHA = {"beam": {"bodies": [[183, 1462, 66, 135], [567, 1473, 65, 135]],
                                    "head": [[284, 1453, 93, 157], [653, 1466, 103, 154]], "tile": True},
                           "scale": 0.22}
BUU_BLUE = (0, 6, 254)
VEGITO_EFFECTS = {
    "energy_blast": {"projectile": [[312, 303, 16, 16]],
                     "hit": [[290, 298, 14, 15], [340, 294, 14, 15], [362, 294, 16, 16]]},
}


def _held(boxes, times=3):
    """Each pose shown times as long (a sword swing is slower than a blast)."""
    return [box for box in boxes for _ in range(times)]


# Vegito's Final Kamehameha: hands cupped, a blue ball growing in them,
# then thrust out; from the side, from behind (the ball over his head) and
# from the front (the ball at his feet)
VEGITO_KAMEHAMEHA = {"sheet": VEGITO_FX, "background": BF_BLUE,
                     "boxes": {"Right": _held([[12, 342, 28, 31], [49, 342, 30, 31], [87, 342, 22, 31],
                                               [116, 342, 22, 31]], 2),
                               "Up": _held([[162, 379, 19, 35], [192, 377, 20, 37], [224, 383, 19, 31],
                                            [253, 383, 19, 31]], 2),
                               "Down": _held([[283, 382, 20, 31], [311, 380, 20, 33], [339, 383, 20, 31],
                                              [369, 383, 20, 31]], 2)}}
# Vegito with his Spirit Sword: from the side facing left (mirrored for the
# right), from the front (the blade down, hanging below his feet: the fifth
# number) and from behind (the blade up)
VEGITO_SWORD = {"sheet": VEGITO_FX, "background": BF_BLUE, "right_flip": True,
                "boxes": {"Right": _held([[6, 438, 32, 32], [49, 438, 32, 32], [95, 431, 40, 39], [150, 431, 40, 39],
                                          [199, 427, 44, 43], [257, 427, 44, 43]]),
                          "Down": _held([[99, 521, 38, 50, 18], [312, 438, 38, 50, 18], [224, 521, 15, 56, 24],
                                         [224, 521, 15, 56, 24]]),
                          "Up": _held([[47, 503, 37, 50], [357, 420, 37, 50], [18, 499, 15, 54], [18, 499, 15, 54]])}}

GOTENKS_EFFECTS = {
    "energy_blast": {"projectile": [[309, 294, 16, 16]],
                     "hit": [[287, 290, 13, 14], [337, 290, 13, 10], [398, 290, 13, 10]]},
    # The ghosts fly at the foe and burst in big yellow balls
    "super_ghost_kamikaze": {"grow": [[182, 335, 16, 30]], "projectile": [[206, 333, 16, 32], [230, 333, 16, 32]],
                             "hit": [[199, 466, 32, 32], [250, 447, 32, 32], [330, 449, 32, 32],
                                     [370, 448, 32, 32]]},
    # The ring thrown flat, a thin yellow line
    "galactic_donut": {"beam": {"full": [[247, 425, 48, 4]], "tail": 4, "head": 4}},
}
BUU_EFFECTS = {
    # From the antenna on his head, ending in the candy-making tip
    "candy_beam": {"beam": {"full": [[252, 167, 60, 10]], "tail": 4, "head": 16}},
}
# Buu fuming, steam out of his head (facing front, for every direction)
_BUU_STEAM = [[18, 679, 43, 58], [75, 688, 49, 49], [136, 680, 54, 56], [198, 676, 64, 63], [271, 674, 63, 64],
              [341, 672, 64, 64], [420, 676, 59, 63]]
BUU_STEAM = {"sheet": BUU_FX, "background": BUU_BLUE,
             "boxes": {"Down": _BUU_STEAM, "Right": _BUU_STEAM, "Up": _BUU_STEAM}}
# (both forms of Vegito share his techniques)
VEGITO["techniques"]["spirit_sword"]["pose_sheet"] = VEGITO_SWORD


def _band(name, count, first=0):
    return [[name, index] for index in range(first, first + count)]


# Vegito Blue (Super Saiyan Blue): no grid, frames on a plain background in
# two blocks: on the left the idle poses (L0), walks (L1 front, L2 side, L3
# back), strikes (L4-L6), blast and Kamehameha poses (L7-L9); on the right
# the hurt frames (R0), falling and powering down (R1), the transformation
# from black hair (R2). Each direction's frames are picked from them:
#   Down   0 idle, 1-8 walk, 9-16 strikes, 17-18 hurt, 19 guard, 20-22 blast,
#          23-26 transformation, 27-30 powering down
#   Right  0 idle, 1-8 walk, 9-16 strikes, 17-18 hurt, 19 guard, 20-22 blast,
#          23-25 Kamehameha, 26-27 falling, lying
#   Up     0 idle, 1-8 walk, 9-16 strikes, 17-18 hurt, 19 guard, 20-22 blast,
#          23-24 Kamehameha
_BLUE_BANDS = {**{f"L{i}": (top, bottom, 0, 215) for i, (top, bottom) in enumerate(
    ((4, 36), (40, 72), (76, 108), (112, 144), (148, 179), (183, 215), (219, 251), (255, 287), (291, 322),
     (326, 358)))},
    "R0": (14, 46, 215, 434), "R1": (50, 81, 215, 434), "R2": (85, 117, 215, 434)}
VEGITO_BLUE_PICK = {
    "Down": [["L0", 0], *_band("L1", 8), *_band("L4", 8), ["R0", 1], ["R0", 0], ["R1", 4],
             *_band("L7", 3), *_band("R2", 4), *_band("R1", 4, 4)],
    "Right": [["L0", 2], *_band("L2", 8), *_band("L5", 8), ["R0", 3], ["R0", 4], ["R1", 0],
              *_band("L7", 3, 3), ["L8", 2], ["L9", 0], ["L9", 1], ["R1", 1], ["R1", 2]],
    "Up": [["L0", 7], *_band("L3", 8), *_band("L6", 8), ["R0", 6], ["R0", 7], ["R0", 8],
           *_band("L7", 3, 6), ["L8", 4], ["L8", 5]],
}
_STRIKES = [9, 10, 10, 11, 11, 12, 13, 14, 14, 15, 15, 16]
VEGITO_BLUE = dict(
    cells={"bands": _BLUE_BANDS, "background": (171, 227, 167), "pick": VEGITO_BLUE_PICK},
    idle=0, walk=[1, 3, 5, 7], run=[2, 4, 6, 8], attack=_STRIKES, hurt=[17, 18], block=19,
    special=[20, 21, 22], transform=[23, 24, 25, 26], defuse=[27, 28, 29, 30], faint=[26, 27, 27],
    techniques={
        "energy_blast": {"pose": [20, 21, 22], "fire_at": 1},
        # Hands at the hip (held while it charges), then thrust out (facing
        # up, 24 is a faded frame: 23 is held)
        "final_kamehameha": {"pose": {"Down": [20, 20, 21, 22], "Right": [20, 20, 24, 25], "Up": [20, 20, 23, 23]},
                             "fire_at": 2},
        # No sword on this sheet: his widest swings
        "spirit_sword": {"pose": {"Down": [9, 13, 15], "Right": [11, 14, 15], "Up": [10, 13, 14]}, "fire_at": 1},
        "big_bang": {"pose": [20, 20, 21, 22, 22], "fire_at": 3},
    })
next(s for s in NEW_SHEETS if s["character"] == "vegito" and s["form"] == "ssjb").update(VEGITO_BLUE)
# His Final Kamehameha from his own sheets (the effects sheet's poses are
# black-haired: a Super Saiyan went back to normal while firing): hands
# cupped at his side (held while it charges), then both thrust out (facing
# up, his one arm raised: 22 is a darkened flash frame), each pose held longer
# (changed in place: both his forms' specs share it)
_final_kamehameha = VEGITO["techniques"]["final_kamehameha"]
_final_kamehameha.clear()
_final_kamehameha.update({
    "pose": {"Down": [23, 23, 23, 30, 30, 30], "Right": [23, 23, 23, 30, 31, 31], "Up": [23, 23, 23, 21, 21, 21]},
    "fire_at": 3})
next(s for s in NEW_SHEETS if s["character"] == "buu")["techniques"]["rage"]["pose_sheet"] = BUU_STEAM
# Gogeta's Fusion Dance (Vegeta on the left, Goku on the right): the dance,
# their fingers meeting, the light, Gogeta's white shape (then the flash)
FUSION_DANCE = {
    "sheet": f"{EFFECTS}/fusion_dance.png", "background": [0, 128, 0],
    "frames": [[18, 651, 48, 31], [93, 650, 47, 32], [164, 651, 59, 31], [248, 651, 56, 31], [326, 651, 46, 31],
               [402, 651, 46, 31], [474, 652, 48, 30], [549, 652, 46, 30], [14, 693, 54, 31], [91, 693, 52, 31],
               [160, 693, 63, 31], [249, 696, 52, 28], [325, 703, 51, 21], [399, 703, 51, 21], [474, 703, 51, 21],
               [549, 703, 51, 21], [17, 748, 51, 21], [93, 748, 51, 21], [166, 748, 51, 21], [243, 748, 51, 21],
               [325, 748, 51, 21], [445, 590, 16, 33]],
}

# Bigger and farther than their kind's usual (see techniques.py)
SIGNATURE = {"effect_scale": 2, "range_scale": 4}
# A Spirit Bomb gathers energy for a while, then flies slowly
GATHERING = {"charge_ms": 4000, "speed_scale": 0.5, "min_charge_ms": 2000}
# Bigger still (Cell's Super Kamehameha)
SUPER_SIGNATURE = {"effect_scale": 3, "range_scale": 5}

# Piccolo's Makankosappo (Legacy of Goku 2): sparks, the beam leaving them,
# its spiral (repeating every 16 px: four steps of it, so it drills forward)
# and its torn purple tip
MAKANKOSAPPO = {
    "charge": [[8, 168, 16, 16], [24, 168, 16, 16]] * 4,
    "beam": {"starts": [[40, 168, 16, 16], [56, 168, 16, 16]],
             "bodies": [[176 + shift, 168, 16, 8] for shift in (12, 8, 4, 0)],
             "head": [[72, 168, 16, 16], [88, 168, 16, 16]], "tile": True},
}

# Name, kind and effects of the new characters' techniques: effects frames
# on EFFECTS_SHEET, or ("borrow", key of BORROWED)
YELLOW_PROJECTILE = {"projectile": YELLOW_BALL[-1:], "hit": YELLOW_BLAST}
ENERGY_BLAST = ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": PURPLE_SPARK})
NEW_CHARACTER_SPECIALS = {
    "piccolo": {"energy_blast": ("Energy Blast", "projectile", YELLOW_PROJECTILE),
                # Sparks at his forehead, then the beam and the spiral around it
                "special_beam_cannon": ("Makankosappo", "beam", MAKANKOSAPPO,
                                        {"effect_scale": 2, "glow_at": "head"}),
                "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "android17": {"energy_blast": ENERGY_BLAST,
                  "power_blitz": ("Power Blitz", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                         "hit": YELLOW_BLAST}),
                  "barrier": ("Barrier", "burst", {"rings": WHITE_RINGS})},
    "android18": {"energy_blast": ENERGY_BLAST,
                  "power_blitz": ("Destructo Disc", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                            "hit": YELLOW_BLAST}),
                  "barrier": ("Barrier", "burst", {"rings": WHITE_RINGS})},
    "android13": {"energy_blast": ENERGY_BLAST,
                  "sos_bomb": ("S.O.S. Bomb", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                       "hit": STAR_EXPLOSION}),
                  "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "android16": {"energy_blast": ENERGY_BLAST,
                  "hells_flash": ("Hell's Flash", "beam", ("borrow", "final_flash")),
                  "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "android19": {"eye_laser": ("Eye Laser", "projectile", {"projectile": PURPLE_SPARK, "hit": PURPLE_SPARK}),
                  "photon_wave": ("Photon Wave", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                         "hit": YELLOW_BLAST}),
                  "energy_absorption": ("Energy Absorption", "burst", {"rings": WHITE_RINGS})},
    "goten": {"energy_blast": ("Energy Blast", "projectile", ("borrow", "gohan_blast")),
              "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam")),
              "ki_burst": ("Ki Burst", "burst", ("borrow", "gohan_burst"))},
    "kid_trunks": {"energy_blast": ENERGY_BLAST,
                   "burning_attack": ("Burning Attack", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                                "hit": YELLOW_BLAST}),
                   "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "gotenks": {"energy_blast": ("Energy Blast", "projectile",
                                 ("sheet", GOTENKS_FX, BF_BLUE, GOTENKS_EFFECTS["energy_blast"])),
                "super_ghost_kamikaze": ("Super Ghost Kamikaze Attack", "ball",
                                         ("sheet", GOTENKS_FX, BF_BLUE, GOTENKS_EFFECTS["super_ghost_kamikaze"])),
                "galactic_donut": ("Galactic Donut", "beam",
                                   ("sheet", GOTENKS_FX, BF_BLUE, GOTENKS_EFFECTS["galactic_donut"]))},
    "gohan_great_saiyaman": {"energy_blast": ("Energy Blast", "projectile", ("borrow", "gohan_blast")),
                       "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
                       "ki_burst": ("Ki Burst", "burst", ("borrow", "gohan_burst"))},
    "vegito": {"energy_blast": ("Energy Blast", "projectile",
                                ("sheet", VEGITO_FX, BF_BLUE, VEGITO_EFFECTS["energy_blast"])),
               # His Final Kamehameha (blue Kamehameha and yellow Final Flash
               # in one beam, from his second effects sheet), from his own
               # pose (VEGITO_KAMEHAMEHA)
               "final_kamehameha": ("Final Kamehameha", "beam",
                                    ("sheet", VEGITO_FX2, "alpha", VEGITO_FINAL_KAMEHAMEHA), SIGNATURE),
               # The blade is in his poses (VEGITO_SWORD): the cut itself
               # shows nothing more (blank cells of his sheet), it only hits
               "spirit_sword": ("Spirit Sword", "burst",
                                ("sheet", VEGITO_FX, BF_BLUE, {"rings": [[390, 4, 16, 16]] * 4})),
               "big_bang": ("Big Bang Attack", "ball", ("borrow", "big_bang"), SIGNATURE)},
    "gogeta": {"energy_blast": ENERGY_BLAST,
               "big_bang_kamehameha": ("Big Bang Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
               "soul_punisher": ("Soul Punisher", "ball", ("borrow", "big_bang"))},
    "cell_imperfect": {"energy_blast": ENERGY_BLAST,
                       "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"))},
    "cell_semi_perfect": {"energy_blast": ENERGY_BLAST,
                          "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"))},
    "cell_perfect": {"energy_blast": ENERGY_BLAST,
                     "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam")),
                     "super_kamehameha": ("Super Kamehameha", "beam", ("borrow", "gohan_beam"), SUPER_SIGNATURE),
                     "perfect_barrier": ("Perfect Barrier", "burst", {"rings": WHITE_RINGS})},
    "buu": {"energy_blast": ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
            "candy_beam": ("Candy Beam", "beam", ("sheet", BUU_FX, BUU_BLUE, BUU_EFFECTS["candy_beam"])),
            "rage": ("Steam Rage", "burst", {"rings": WHITE_RINGS})},
    "kid_buu": {"energy_blast": ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
                "planet_burst": ("Planet Burst", "ball", {"grow": GREEN_BALL, "projectile": GREEN_FLYING_BALL,
                                                         "hit": STAR_EXPLOSION}),
                "rage": ("Steam Rage", "burst", {"rings": WHITE_RINGS})},
}
NEW_CHARACTER_SPECIALS["android20"] = NEW_CHARACTER_SPECIALS["android19"]
NEW_CHARACTER_SPECIALS["gohan_future"] = {
    "energy_blast": ("Energy Blast", "projectile", ("borrow", "gohan_blast")),
    "masenko": ("Masenko", "beam", ("borrow", "final_flash")),
    "ki_burst": ("Ki Burst", "burst", ("borrow", "gohan_burst"))}
NEW_CHARACTER_SPECIALS["trunks_teen"] = {
    "energy_blast": ENERGY_BLAST,
    "burning_attack": ("Burning Attack", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                 "hit": YELLOW_BLAST}),
    "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})}

# Goku Black's effects sheet (one background colour): a pink ki blast, the
# black and pink Kamehameha, a pink ki sphere; drawn at about twice the
# game's size ("scale")
GOKU_BLACK_FX = f"{EFFECTS}/goku_black_fx.png"
BLACK_BLUE = (87, 137, 170)
PINK_SPARK = [[651, 601, 13, 14], [672, 605, 6, 6]]
GOKU_BLACK_EFFECTS = {
    "energy_blast": {"projectile": [[414, 300, 82, 21]], "hit": PINK_SPARK, "scale": 0.45},
    "black_kamehameha": {"beam": {"start": [190, 448, 68, 62], "bodies": [[261, 463, 31, 32], [295, 464, 36, 30]],
                                  "head": [[333, 455, 65, 48], [401, 456, 60, 46]], "tile": True},
                         "scale": 0.5},
    "rose_sphere": {"grow": PINK_SPARK[::-1], "projectile": [[535, 564, 88, 89]],
                    "hit": [[377, 553, 112, 111], [92, 553, 112, 111]], "scale": 0.35},
}
FIRE_BALL = {"grow": [[8, 8, 16, 16], [24, 8, 16, 16]], "projectile": [[40, 8, 16, 16]], "hit": FIRE_EXPLOSION}
NEW_CHARACTER_SPECIALS.update({
    "krillin": {"energy_blast": ENERGY_BLAST,
                "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam")),
                "destructo_disc": ("Destructo Disc", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                             "hit": YELLOW_BLAST})},
    "tien": {"energy_blast": ENERGY_BLAST,
             "dodon_ray": ("Dodon Ray", "projectile", {"projectile": YELLOW_BALL[-1:], "hit": YELLOW_BLAST}),
             "tri_beam": ("Tri-Beam", "beam", ("borrow", "final_flash"), SIGNATURE)},
    "yamcha": {"energy_blast": ENERGY_BLAST,
               "spirit_ball": ("Spirit Ball", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                      "hit": YELLOW_BLAST}),
               "wolf_fang_fist": ("Wolf Fang Fist", "burst", {"rings": CROSS_SLASH})},
    "cell_jr": {"energy_blast": ENERGY_BLAST,
                "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"))},
    "frieza": {"energy_blast": ("Energy Blast", "projectile", {"projectile": PURPLE_SPARK, "hit": STAR_EXPLOSION}),
               "death_beam": ("Death Beam", "projectile", {"projectile": PURPLE_SPARK, "hit": PURPLE_SPARK}),
               "death_ball": ("Death Ball", "ball", FIRE_BALL, SIGNATURE)},
    "babidi": {"energy_blast": ("Energy Blast", "projectile", {"projectile": PURPLE_SPARK, "hit": PURPLE_SPARK}),
               "magic_ball": ("Magic Ball", "ball", {"grow": GREEN_BALL, "projectile": GREEN_FLYING_BALL,
                                                    "hit": STAR_EXPLOSION}),
               "barrier": ("Barrier", "burst", {"rings": WHITE_RINGS})},
    "pikkon": {"energy_blast": ENERGY_BLAST,
               "thunder_flash": ("Thunder Flash Attack", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                                 "hit": STAR_EXPLOSION}, {"above": True}),
               "hurricane": ("Hurricane", "burst", {"rings": WHITE_RINGS})},
    "olibu": {"energy_blast": ("Energy Blast", "projectile", YELLOW_PROJECTILE),
              "power_ball": ("Power Ball", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                   "hit": YELLOW_BLAST}),
              "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "yakon": {"energy_blast": ("Energy Blast", "projectile", {"projectile": PURPLE_SPARK, "hit": PURPLE_SPARK}),
              "dark_ball": ("Dark Ball", "ball", {"grow": GREEN_BALL, "projectile": GREEN_FLYING_BALL,
                                                 "hit": STAR_EXPLOSION}),
              "light_absorption": ("Light Absorption", "burst", {"rings": WHITE_RINGS})},
    "janemba": {"energy_blast": ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
                "dimension_sword": ("Dimension Sword", "burst", {"rings": CROSS_SLASH}),
                "rakshasas_claw": ("Rakshasa's Claw", "burst", {"rings": WHITE_RINGS}, {"effect_scale": 2})},
    "dabura": {"energy_blast": ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
               "stone_spit": ("Stone Spit", "projectile",
                              ("sheet", "Graphics/assets/dabura/base.png", MAGENTA,
                               {"projectile": DABURA_SPIT, "hit": DABURA_SPIT})),
               "evil_impulse": ("Evil Impulse", "ball", FIRE_BALL, SIGNATURE)},
    "puipui": {"energy_blast": ENERGY_BLAST,
               "zoon_ball": ("Zoon Ball", "ball", {"grow": YELLOW_BALL, "projectile": YELLOW_BALL[-1:],
                                                  "hit": YELLOW_BLAST}),
               "spin_kick": ("Spin Kick", "burst", {"rings": WHITE_RINGS})},
    "yamu": {"energy_blast": ("Energy Blast", "projectile", YELLOW_PROJECTILE),
             "energy_absorber": ("Energy Absorber", "burst", {"rings": WHITE_RINGS}),
             "ki_burst": ("Ki Burst", "burst", {"rings": WHITE_RINGS})},
    "cooler": {"energy_blast": ("Energy Blast", "projectile", {"projectile": PURPLE_SPARK, "hit": STAR_EXPLOSION}),
               "death_beam": ("Death Beam", "projectile", {"projectile": PURPLE_SPARK, "hit": PURPLE_SPARK}),
               "supernova": ("Supernova", "ball", FIRE_BALL, SIGNATURE)},
    "goku_end_of_z": {"energy_blast": ENERGY_BLAST,
                      "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
                      "spirit_bomb": ("Spirit Bomb", "ball", ("borrow", "big_bang"), {**SIGNATURE, "above": True})},
    "gohan_teen": {"energy_blast": ("Energy Blast", "projectile", ("borrow", "gohan_blast")),
                   "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
                   "masenko": ("Masenko", "beam", ("borrow", "final_flash"))},
    "gohan_ultimate": {"energy_blast": ("Energy Blast", "projectile", ("borrow", "gohan_blast")),
                       "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
                       "masenko": ("Masenko", "beam", ("borrow", "final_flash"))},
    "goku_log2": {"energy_blast": ENERGY_BLAST,
                  "kamehameha": ("Kamehameha", "beam", ("borrow", "gohan_beam"), SIGNATURE),
                  "spirit_bomb": ("Spirit Bomb", "ball", ("borrow", "big_bang"),
                                  {**SIGNATURE, "above": True, **GATHERING}),
                  "instant_transmission": ("Instant Transmission", "teleport", {})},
    "trunks_future": {"energy_blast": ENERGY_BLAST,
                      "burning_attack": ("Burning Attack", "ball", {"grow": YELLOW_BALL,
                                                                   "projectile": YELLOW_BALL[-1:],
                                                                   "hit": YELLOW_BLAST}),
                      "sword_slash": ("Sword Slash", "burst", {"rings": CROSS_SLASH}),
                      "heat_dome": HEAT_DOME},
    "vegeta_log2": {"energy_blast": ENERGY_BLAST,
                    "big_bang": ("Big Bang Attack", "ball", ("borrow", "big_bang"), SIGNATURE),
                    "final_flash": ("Final Flash", "beam", ("borrow", "final_flash"), SIGNATURE)},
    "majin_vegeta": {"energy_blast": ENERGY_BLAST,
                     "big_bang": ("Big Bang Attack", "ball", ("borrow", "big_bang"), SIGNATURE),
                     "final_flash": ("Final Flash", "beam", ("borrow", "final_flash"), SIGNATURE),
                     # Held to charge (3 s to the full blast); leaves him on 1 HP
                     "final_explosion": ("Final Explosion", "explode", {}, {"charge_ms": 3000})},
    "goku_black": {
        "energy_blast": ("Energy Blast", "projectile",
                         ("sheet", GOKU_BLACK_FX, BLACK_BLUE, GOKU_BLACK_EFFECTS["energy_blast"])),
        "black_kamehameha": ("Black Kamehameha", "beam",
                             ("sheet", GOKU_BLACK_FX, BLACK_BLUE, GOKU_BLACK_EFFECTS["black_kamehameha"]), SIGNATURE),
        "rose_sphere": ("Rosé Ki Sphere", "ball",
                        ("sheet", GOKU_BLACK_FX, BLACK_BLUE, GOKU_BLACK_EFFECTS["rose_sphere"])),
        "instant_transmission": ("Instant Transmission", "teleport", {})},
})
for _buu in ("super_buu", "super_buu_gotenks", "super_buu_gohan"):
    NEW_CHARACTER_SPECIALS[_buu] = {
        "energy_blast": ("Energy Blast", "projectile", {"projectile": FIREBALL, "hit": FIRE_EXPLOSION}),
        "human_extinction": ("Human Extinction Attack", "ball",
                             {"grow": GREEN_BALL, "projectile": GREEN_FLYING_BALL, "hit": STAR_EXPLOSION}),
        "rage": ("Steam Rage", "burst", {"rings": WHITE_RINGS}),
    }

# Techniques that turn the user into another character (techniques.py
# "evolve"): the partner who appears, how (a Potara fusion, or Cell
# absorbing an android), the character it becomes
# A fusion lasts lasts_s seconds, then the fighter is itself again and
# cannot fuse for cooldown_s seconds; an absorption is for good
FUSION_SECONDS = 60
FUSION_COOLDOWN_SECONDS = 90
EVOLVE = {
    "goku": [{"id": "potara", "name": "Potara Fusion (Vegito)", "kind": "evolve", "style": "fusion",
              "partner": "vegeta", "becomes": "vegito", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS},
             {"id": "fusion_gogeta", "name": "Fusion Dance (Gogeta)", "kind": "evolve", "style": "fusion",
              "partner": "vegeta", "becomes": "gogeta", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS, "dance": FUSION_DANCE}],
    "vegeta": [{"id": "potara", "name": "Potara Fusion (Vegito)", "kind": "evolve", "style": "fusion",
                "partner": "goku", "becomes": "vegito", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS},
               {"id": "fusion_gogeta", "name": "Fusion Dance (Gogeta)", "kind": "evolve", "style": "fusion",
                "partner": "goku", "becomes": "gogeta", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS, "dance": FUSION_DANCE}],
    "goten": [{"id": "fusion_dance", "name": "Fusion Dance", "kind": "evolve", "style": "fusion",
               "partner": "kid_trunks", "becomes": "gotenks", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS}],
    "kid_trunks": [{"id": "fusion_dance", "name": "Fusion Dance", "kind": "evolve", "style": "fusion",
                    "partner": "goten", "becomes": "gotenks", "lasts_s": FUSION_SECONDS,
              "cooldown_s": FUSION_COOLDOWN_SECONDS}],
    "cell_imperfect": [{"id": "absorb_17", "name": "Absorb Android 17", "kind": "evolve", "style": "absorb",
                        "partner": "android17", "becomes": "cell_semi_perfect"}],
    "cell_semi_perfect": [{"id": "absorb_18", "name": "Absorb Android 18", "kind": "evolve", "style": "absorb",
                           "partner": "android18", "becomes": "cell_perfect"}],
}


def borrowed_effects(key):
    character, technique_id = BORROWED[key]
    path = os.path.join(ROOT, "Config", "characters", character, "specials.json")
    with open(path, encoding="utf-8") as file:
        specials = json.load(file)
    technique = next(t for t in specials["techniques"] if t["id"] == technique_id)
    form = next(iter(technique["forms"].values()))
    # The frames are on that character's effects sheet: keep which one
    return {**effects_only(form), "sheet": form["sheet"], "background": form["background"]}


def build_character_specials(character, form_poses):
    """Techniques of a second-batch character."""
    techniques = []
    for technique_id, entry in NEW_CHARACTER_SPECIALS[character].items():
        name, kind, effects = entry[:3]
        extra = entry[3] if len(entry) > 3 else {}
        if isinstance(effects, tuple) and effects[0] == "sheet":
            # Effects on a sheet of their own: ("sheet", path, background, frames)
            background = effects[2] if isinstance(effects[2], str) else list(effects[2])
            effects = {**effects[3], "sheet": effects[1], "background": background}
        elif isinstance(effects, tuple):
            effects = borrowed_effects(effects[1])  # with its own "sheet" and "background"
        else:
            effects = {**effects, "sheet": EFFECTS_SHEET, "background": "auto"}
        forms = {form: {**effects, **poses[technique_id]} for form, poses in form_poses.items()}
        techniques.append({"id": technique_id, "name": name, "kind": kind, **extra, "forms": forms})
    write_specials(character, {"techniques": techniques + EVOLVE.get(character, [])})


# Background colour of the spritedatabase.net sheets the effects come from
OLD_BACKGROUNDS = {
    "goku_ssj3": [0, 128, 0],
    "gohan_base": [0, 156, 255],
    "vegeta_ssj": [0, 128, 0],
}


def sheet_path(character, form):
    return f"Graphics/assets/{character}/{form}.png"


def _inside(image, box, colour, background):
    """box tightened to where colour is (a frame's own box on a sheet; a
    box of another shade: its own most common colour but the sheet's)."""
    x, y, width, height = box
    pixels = [(i, j, tuple(image.get_at((x + i, y + j)))[:3]) for j in range(height) for i in range(width)]
    if not any(c == colour for _, _, c in pixels):
        others = [c for _, _, c in pixels if c != background]
        if not others:
            return box
        colour = max(set(others), key=others.count)
    points = [(i, j) for i, j, c in pixels if c == colour]
    if not points:
        return box
    left, top = min(i for i, _ in points), min(j for _, j in points)
    right, bottom = max(i for i, _ in points), max(j for _, j in points)
    return [x + left, y + top, right - left + 1, bottom - top + 1]


def detect_cells(image, bands, background, cell_background=None):
    """{row: [[x, y, width, height]]}: the frames of a sheet that is no grid
    (each frame in a box of its own, of cell_background, on the
    background), row by row from the bands of rows they are in ({row: (top,
    bottom)}, or (top, bottom, left, right) for one block of the sheet). Two touching boxes, too wide for one frame, are split in
    halves."""
    background = tuple(background)[:3]
    width = image.get_width()
    cells = {}
    for row, band in bands.items():
        top, bottom = band[:2]
        # (top, bottom) across the sheet, or (top, bottom, left, right)
        left, right = (band[2], band[3]) if len(band) > 2 else (0, width)
        filled = [left <= x < right and any(tuple(image.get_at((x, y)))[:3] != background
                                             for y in range(top, bottom))
                  for x in range(width)]
        boxes = []
        x = 0
        while x < width:
            if not filled[x]:
                x += 1
                continue
            start = x
            while x < width and filled[x]:
                x += 1
            ys = [y for y in range(top, bottom) for column in range(start, x)
                  if tuple(image.get_at((column, y)))[:3] != background]
            box = [start, min(ys), x - start, max(ys) - min(ys) + 1]
            if box[2] > 40:
                half = box[2] // 2
                boxes += [[box[0], box[1], half, box[3]], [box[0] + half, box[1], box[2] - half, box[3]]]
            else:
                boxes.append(box)
        if cell_background is not None:
            boxes = [_inside(image, box, tuple(cell_background), background) for box in boxes]
        cells[row] = boxes
    return cells


class Sheet:
    def __init__(self, path, cell, rows, grid=None, cells=None):
        self.image = pygame.image.load(os.path.join(ROOT, path))
        self.path = path
        self.cell = cell
        self.rows = rows
        # A sheet of numbered cells instead of one row per direction: cell
        # n is column n % grid of row n // grid (from the direction's row)
        self.grid = grid
        # A sheet that is no grid at all: {row: [boxes]}, column n of a row
        # is its n-th box (see detect_cells)
        # (or its frames' boxes given, {row: [boxes]}, on one background)
        self.fixed_background = tuple(cells["background"])[:3] if cells and "boxes" in cells else None
        if cells and "boxes" in cells:
            self.cells = {row: [list(box) for box in boxes] for row, boxes in cells["boxes"].items()}
        else:
            self.cells = detect_cells(self.image, cells["bands"], cells["background"],
                                      cells.get("cell_background")) if cells else None
        if cells and "pick" in cells:
            # Each direction's frames picked from the bands: [band, n]
            found = self.cells
            self.cells = {row: [found[band][index] for band, index in picks]
                          for row, picks in cells["pick"].items()}

    def box(self, column, row):
        """[x, y, width, height] of a frame of a sheet that is no grid."""
        return list(self.cells[row][column])

    def origin(self, column, row):
        """Top left corner of a cell."""
        if self.cells:
            return tuple(self.cells[row][column][:2])
        if self.grid:
            return (column % self.grid) * self.cell, self.rows[row] + (column // self.grid) * self.cell
        return column * self.cell, self.rows[row]

    def background(self, column, row):
        """The cell's own colour (the cells alternate two shades)."""
        if self.fixed_background:
            return self.fixed_background
        if self.cells:
            x, y, width, height = self.cells[row][column]
            corners = [tuple(self.image.get_at((x + dx, y + dy)))[:3] for dx in (0, width - 1)
                       for dy in (0, height - 1)]
            return max(set(corners), key=corners.count)
        (x, y), size = self.origin(column, row), self.cell
        corners = [tuple(self.image.get_at((x + dx, y + dy)))[:3] for dx in (0, size - 1) for dy in (0, size - 1)]
        return max(set(corners), key=corners.count)

    def bounds(self, column, row):
        """Top and bottom rows of the sprite in a cell (None when empty)."""
        background = self.background(column, row)
        x, y = self.origin(column, row)
        rows = [dy for dy in range(self.cell) for dx in range(self.cell)
                if tuple(self.image.get_at((x + dx, y + dy)))[:3] != background]
        return (min(rows), max(rows)) if rows else None


def _is_light(colour):
    """A blade's or a glow's colour: light blue or white."""
    r, g, b = colour[:3]
    return (b > 180 and g > 150 and r < 200) or (r > 230 and g > 230 and b > 230)


def anchored(image, box, background):
    """[x, y, width, height, below, feet x]: box (below: how far the pose
    hangs below the feet) with the middle of the feet across it, from the
    lowest rows of the body (light blades and glows left out)."""
    x, y, width, height = box[:4]
    below = box[4] if len(box) > 4 else 0
    background = tuple(background)[:3]
    body = [(i, j) for j in range(height - below) for i in range(width)
            if tuple(image.get_at((x + i, y + j)))[:3] != background and not _is_light(image.get_at((x + i, y + j)))]
    if not body:
        return [x, y, width, height, below, width / 2]
    feet = max(j for _, j in body)
    across = [i for i, j in body if j >= feet - 4]
    return [x, y, width, height, below, round(sum(across) / len(across) + 0.5, 1)]


def frame(name, box, background, extra=None):
    x, y, width, height = box
    data = {"AnimationName": name, "x": x, "y": y, "Area Width": width, "Area Height": height,
            "Size": {"Width": width, "Height": height},
            "Background": {"R": background[0], "G": background[1], "B": background[2]}}
    data.update(extra or {})
    return data


def facing(value, row):
    """A move's columns (or column): the same for every direction, or
    {row: ...} (Down, Right, Up) when the sheet draws each its own way."""
    return value[row] if isinstance(value, dict) else value


def spark_pixels(image, animation):
    """[x, y] (in the frame) of the white pixels touching nothing of the
    body: the sparks of a hit."""
    x0, y0, width, height = (animation[key] for key in ("x", "y", "Area Width", "Area Height"))
    background = tuple(animation["Background"][key] for key in "RGB")
    drawn = {(x, y): tuple(image.get_at((x0 + x, y0 + y)))[:3] for x in range(width) for y in range(height)
             if tuple(image.get_at((x0 + x, y0 + y)))[:3] != background}
    sparks, seen = [], set()
    for start in drawn:
        if start in seen:
            continue
        group, todo = {start}, [start]
        while todo:
            x, y = todo.pop()
            for spot in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if spot in drawn and spot not in group:
                    group.add(spot)
                    todo.append(spot)
        seen |= group
        if all(min(drawn[spot]) > 230 for spot in group):
            sparks += [list(spot) for spot in sorted(group)]
    # A spark stuck to the hair: pure white, up there and against the
    # background (the whites of the eyes are lower, highlights inside)
    top = min(y for _, y in drawn)
    for (x, y), colour in sorted(drawn.items()):
        outside = any((x + dx, y + dy) not in drawn for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        if min(colour) > 230 and y < top + 6 and outside and [x, y] not in sparks:
            sparks.append([x, y])
    return sparks


def spill_pixels(image, animation):
    """[x, y] (in the frame) of what spills into its top pixel row from the
    cell above (the shadow under its feet): drawn there, with nothing of
    the body right under it."""
    x0, y0, width = (animation[key] for key in ("x", "y", "Area Width"))
    background = tuple(animation["Background"][key] for key in "RGB")
    if animation["Area Height"] < 2:
        return []
    return [[x, 0] for x in range(width)
            if tuple(image.get_at((x0 + x, y0)))[:3] != background
            and tuple(image.get_at((x0 + x, y0 + 1)))[:3] == background]


def swoosh_pixels(image, box, background):
    """[x, y] (in the box) of the swoosh of a strike drawn in a pose: the
    pure white shapes of 5 pixels or more (an arc of the swing), and the
    smaller ones mostly in the air (at least half of what is around them is
    background: its ends, specks). The small highlights on the body (eyes,
    gloves: a few pixels each, inside it) stay."""
    x0, y0, width, height = box[:4]
    white = {(x, y) for x in range(width) for y in range(height)
             if tuple(image.get_at((x0 + x, y0 + y)))[:3] == (255, 255, 255)}
    swoosh, seen = [], set()
    for start in sorted(white):
        if start in seen:
            continue
        group, todo = {start}, [start]
        while todo:
            x, y = todo.pop()
            for spot in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if spot in white and spot not in group:
                    group.add(spot)
                    todo.append(spot)
        seen |= group
        around = {(x + dx, y + dy) for x, y in group for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - group
        around = [spot for spot in around if 0 <= spot[0] < width and 0 <= spot[1] < height]
        in_air = sum(tuple(image.get_at((x0 + x, y0 + y)))[:3] == background for x, y in around)
        if len(group) >= 5 or in_air * 2 >= len(around):
            swoosh += [list(spot) for spot in sorted(group)]
    return swoosh


def body_frames(spec):
    """(name, column, row) of every frame of the form."""
    frames = [(f"IDLE {direction}", facing(spec.get("idle", 0), SOURCE_ROW[direction]), SOURCE_ROW[direction])
              for direction in DIRECTIONS]
    moves = (("Walk", spec.get("walk", WALK)), ("Run", spec.get("run", RUN)),
             ("Attack", spec.get("attack", ATTACK)), ("Hurt", spec["hurt"]), ("Special", spec["special"]))
    # A sheet without some direction's moves (only its idle and walk):
    # they come from another row ({"Down": "Right"})
    action_rows = spec.get("action_rows", {})
    for direction in DIRECTIONS:
        row = SOURCE_ROW[direction]
        acting = action_rows.get(row, row)
        for prefix, columns in moves:
            source = row if prefix in ("Walk", "Run") else acting
            frames += [(f"{prefix} {direction} {i}", c, source) for i, c in enumerate(facing(columns, source))]
        frames.append((f"Block {direction} 0", facing(spec["block"], acting), acting))
    faint_row = spec.get("faint_row", "Right")
    frames += [(f"Faint {i}", c, faint_row) for i, c in enumerate(spec.get("faint", [])) if isinstance(c, int)]
    frames += [(f"Transform {i}", c, "Down") for i, c in enumerate(spec.get("transform", []))]
    # A fusion: glowing as it merges (per direction), and the fused
    # character powering down before it splits again (facing front)
    # (taken from another row when its own has none: "fuse_rows")
    fuse_rows = spec.get("fuse_rows", {})
    for direction in DIRECTIONS:
        row = fuse_rows.get(SOURCE_ROW[direction], SOURCE_ROW[direction])
        frames += [(f"Fuse {direction} {i}", c, row) for i, c in enumerate(spec.get("fuse", []))]
    frames += [(f"Defuse {i}", c, "Down") for i, c in enumerate(spec.get("defuse", []))]
    return frames


def technique_cells(technique):
    """{direction: [(column, row)]} of a technique's poses."""
    poses = technique.get("pose") or technique.get("vanish")
    if isinstance(poses, list):
        poses = {direction: poses for direction in ("Down", "Right", "Up")}
    rows = technique.get("rows", {})  # a direction's poses from another row
    return {direction: [(c, rows.get(direction, technique.get("row", direction))) for c in columns]
            for direction, columns in poses.items()}


def build_form(spec):
    sheet = Sheet(spec.get("sheet") or sheet_path(spec["character"], spec["form"]), spec.get("cell", CELL),
                  spec.get("rows", ROWS),
                  spec.get("grid"), spec.get("cells"))
    # Sheets drawing the side frames facing left: the game's "Right" frames
    # are those, mirrored
    flip_right = spec.get("flip_right", False)
    frames = body_frames(spec)
    cells = {(c, row) for _, c, row in frames}
    for technique in spec["techniques"].values():
        for pose_cells in technique_cells(technique).values():
            cells |= set(pose_cells)
    # One crop for the whole sheet, so every frame lines up (feet on the
    # same row) and nothing jumps from one frame to the next
    if sheet.cells and spec.get("anchor_feet"):
        # Frames of all sizes, each box as it is: drawn with the middle of
        # the feet where the character stands (not the box's middle, which
        # moves with an arm thrown out)
        def box(column, row):
            return anchored(sheet.image, sheet.box(column, row) + [0], sheet.background(column, row))
    elif sheet.cells:
        # Frames in boxes of their own: each box as it is
        box = sheet.box
    else:
        bounds = [b for b in (sheet.bounds(c, row) for c, row in cells) if b]
        top = min(b[0] for b in bounds)
        bottom = max(b[1] for b in bounds)

        def box(column, row):
            x, y = sheet.origin(column, row)
            return [x, y + top, sheet.cell, bottom - top + 1]

    def extra(c, row):
        data = {"Flip": True} if flip_right and row == "Right" else {}
        if spec.get("anchor_feet"):
            data["Anchor X"] = box(c, row)[5]
        return data or None

    animations = [frame(name, box(c, row)[:4], sheet.background(c, row), extra(c, row)) for name, c, row in frames]
    # A pose drawn with the sparks of a hit around it, used without
    erase = spec.get("erase_sparks")
    for animation in animations:
        if erase and animation["AnimationName"].startswith(erase):
            spots = spark_pixels(sheet.image, animation)
            if spots:
                animation["Erase"] = spots
        if spec.get("erase_spill"):
            spots = [spot for spot in spill_pixels(sheet.image, animation)
                     if spot not in animation.get("Erase", [])]
            if spots:
                animation["Erase"] = animation.get("Erase", []) + spots
    # Knock-out frames outside the grid, given as boxes
    for i, b in enumerate(spec.get("faint", [])):
        if not isinstance(b, int):
            animations.append(frame(f"Faint {i}", b, tuple(sheet.image.get_at(b[:2]))[:3]))
    old = spec.get("transform_old")
    if old:
        animations += [frame(f"Transform {i}", b, old["background"], {"Sheet": old["sheet"]})
                       for i, b in enumerate(old["boxes"])]
    config = {"Character": spec["character"], "Image path": sheet.path, "Animations": animations}
    if "scale" in spec:
        config["Scale"] = spec["scale"]
    if "clear" in spec:
        config["Clear"] = [list(colour) for colour in spec["clear"]]
    path = os.path.join(ROOT, "Config", "characters", spec["character"], f"{spec['form']}.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(config, file, indent=2)
        file.write("\n")

    poses = {}
    for technique_id, technique in spec["techniques"].items():
        key = "vanish" if "vanish" in technique else "pose"
        boxes = {d: [box(c, row) for c, row in pose_cells] for d, pose_cells in technique_cells(technique).items()}
        if flip_right or technique.get("right_flip"):
            boxes["right_flip"] = True
        poses[technique_id] = {key: boxes, **({"fire_at": technique["fire_at"]} if "fire_at" in technique else {})}
        if technique.get("erase_swoosh") or spec.get("erase_spill"):
            def erased(b, c, row):
                background = sheet.background(c, row)
                # Poses borrowed from a strike: without the arc of its swing
                spots = swoosh_pixels(sheet.image, b, background) if technique.get("erase_swoosh") else []
                if spec.get("erase_spill"):
                    cell = frame("", b, background)
                    spots += [spot for spot in spill_pixels(sheet.image, cell) if spot not in spots]
                return spots
            erase = {
                direction: [erased(b, c, row)
                            for b, (c, row) in zip(direction_boxes, technique_cells(technique)[direction])]
                for direction, direction_boxes in boxes.items() if direction != "right_flip"}
            if any(any(spots) for spots in erase.values()):
                poses[technique_id]["erase"] = erase
        elsewhere = technique.get("pose_sheet")
        if elsewhere:
            # Poses of some directions drawn on another sheet (with their
            # effect: a sword, steam), as boxes there, with where the feet
            # are across each (they stay where the character stands)
            other = Sheet(elsewhere["sheet"], CELL, ROWS)
            boxes.update({direction: [anchored(other.image, box, elsewhere["background"]) for box in direction_boxes]
                          for direction, direction_boxes in elsewhere["boxes"].items()})
            poses[technique_id]["pose_sheet"] = {
                "sheet": elsewhere["sheet"], "background": list(elsewhere["background"]),
                "directions": list(elsewhere["boxes"]), "right_flip": elsewhere.get("right_flip", False)}
    return poses


def old_background(character, form):
    return OLD_BACKGROUNDS[f"{character}_{form}"]


POSE_KEYS = ("pose", "vanish", "fire_at", "right_flip", "sheet", "background", "pose_sheet", "erase")


def effects_only(form_data):
    return {k: v for k, v in form_data.items() if k not in POSE_KEYS}


def write_specials(character, specials):
    path = os.path.join(ROOT, "Config", "characters", character, "specials.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(specials, file, indent=2)
        file.write("\n")


def update_specials(character, form_poses, effects):
    """Techniques with spritedatabase.net effects: new poses, same effects."""
    path = os.path.join(ROOT, "Config", "characters", character, "specials.json")
    with open(path, encoding="utf-8") as file:
        specials = json.load(file)
    for technique in specials["techniques"]:
        if "forms" not in technique or technique["id"] in OWN_EFFECTS:
            continue  # an "evolve" technique (no sprites), or one with effects of its own
        forms = technique["forms"]
        for form, poses in form_poses.items():
            if technique["id"] not in poses:
                continue
            source = effects[form]
            entry = effects_only(forms.get(source["from_form"]) or forms.get(form) or {})
            entry.update(poses[technique["id"]])
            entry["sheet"] = source["sheet"]
            entry["background"] = source["background"]
            forms[form] = entry
    # The evolve techniques as EVOLVE says now (replacing older entries)
    evolve = EVOLVE.get(character, [])
    ids = {technique["id"] for technique in evolve}
    specials["techniques"] = [t for t in specials["techniques"] if t["id"] not in ids] + evolve
    write_specials(character, specials)


# Goku's Spirit Bomb: both arms raised (on his base sheet, his SSJ sheet's
# "item found" pose, his SSJ3 sheet's front row), then the big blue-white
# ball (Vegeta's Big Bang effect), three times its size
SPIRIT_BOMB_POSES = {"base": [[410, 672, 25, 32], [440, 672, 25, 32], [440, 672, 25, 32], [440, 672, 25, 32]],
                     "ssj": [[24, 1922, 16, 31]] * 4}
OWN_EFFECTS = ("spirit_bomb",)

# Every Kamehameha looks like Goku's: his beam (and its charge in the
# hands) of the same level, base, Super Saiyan or Super Saiyan 3; the
# poses stay each one's own. Vegito's Final Kamehameha and Goku Black's
# black one have beams of their own.
KAMEHAMEHAS = ("kamehameha", "super_kamehameha", "big_bang_kamehameha")


def goku_kamehameha():
    """{goku's form: its Kamehameha's effects, with the sheet they are on}."""
    path = os.path.join(ROOT, "Config", "characters", "goku", "specials.json")
    with open(path, encoding="utf-8") as file:
        technique = next(t for t in json.load(file)["techniques"] if t["id"] == "kamehameha")
    effects = {}
    for form, data in technique["forms"].items():
        entry = effects_only(data)
        if "sheet" not in data:
            # On his own sheet of that form, on its background colour
            with open(os.path.join(ROOT, "Config", "characters", "goku", f"{form}.json"), encoding="utf-8") as file:
                config = json.load(file)
            background = config["Animations"][0]["Background"]
            entry["sheet"] = config["Image path"]
            entry["background"] = [background["R"], background["G"], background["B"]]
        else:
            entry["sheet"], entry["background"] = data["sheet"], data["background"]
        effects[form] = entry
    return effects


def unify_kamehameha():
    """Give every character's Kamehameha Goku's effects (KAMEHAMEHAS)."""
    goku = goku_kamehameha()
    for name in sorted(os.listdir(os.path.join(ROOT, "Config", "characters"))):
        path = os.path.join(ROOT, "Config", "characters", name, "specials.json")
        if name == "goku" or not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as file:
            specials = json.load(file)
        changed = False
        for technique in specials["techniques"]:
            if technique["id"] not in KAMEHAMEHAS:
                continue
            for form, data in technique["forms"].items():
                # Super Saiyan 2 (and Blue...) look like his Super Saiyan
                source = goku.get(form) or (goku["base"] if form == "base" else goku["ssj"])
                technique["forms"][form] = {**source, **{k: v for k, v in data.items()
                                                         if k in POSE_KEYS and k not in ("sheet", "background")}}
                changed = True
        if changed:
            write_specials(name, specials)


def add_spirit_bomb(form_poses):
    """Goku's Spirit Bomb in his specials.json (form_poses: his built forms'
    poses, the SSJ3 one's among them)."""
    path = os.path.join(ROOT, "Config", "characters", "goku", "specials.json")
    with open(path, encoding="utf-8") as file:
        specials = json.load(file)
    effects = borrowed_effects("big_bang")
    forms = {form: {**effects, "pose": {direction: boxes for direction in ("Down", "Right", "Up")}, "fire_at": 3}
             for form, boxes in SPIRIT_BOMB_POSES.items()}
    if "spirit_bomb" in form_poses.get("ssj3", {}):
        forms["ssj3"] = {**effects, **form_poses["ssj3"]["spirit_bomb"]}
    technique = {"id": "spirit_bomb", "name": "Spirit Bomb", "kind": "ball", "effect_scale": 3, "range_scale": 4,
                 "above": True, **GATHERING,
                 "forms": forms}
    techniques = [t for t in specials["techniques"] if t["id"] != "spirit_bomb"]
    # After his Instant Transmission, before his fusions
    at = next((i for i, t in enumerate(techniques) if t.get("kind") == "evolve"), len(techniques))
    specials["techniques"] = techniques[:at] + [technique] + techniques[at:]
    write_specials("goku", specials)


def build_new_specials(character, form_poses):
    """Techniques with effects from EFFECTS_SHEET."""
    techniques = []
    for technique_id, name, kind, effects, *extra in NEW_SPECIALS[character]:
        # (effects borrowed from another character's: ("borrow", key))
        source = borrowed_effects(effects[1]) if isinstance(effects, tuple) else \
            {"sheet": EFFECTS_SHEET, "background": "auto"}
        effects = {} if isinstance(effects, tuple) else effects
        forms = {}
        for form, poses in form_poses.items():
            forms[form] = {**effects, **poses[technique_id], **source}
        techniques.append({"id": technique_id, "name": name, "kind": kind, **(extra[0] if extra else {}),
                           "forms": forms})
    write_specials(character, {"techniques": techniques})


def main():
    pygame.init()
    poses_by_character = {}
    effects_by_character = {}
    for spec in SHEETS:
        os.makedirs(os.path.join(ROOT, "Config", "characters", spec["character"]), exist_ok=True)
        poses = build_form(spec)
        poses_by_character.setdefault(spec["character"], {})[spec["form"]] = poses
        if "effects" in spec:
            source = spec["effects"]
            character, form = os.path.basename(source["sheet"])[:-4].split("_")
            effects_by_character.setdefault(spec["character"], {})[spec["form"]] = {
                **source, "background": old_background(character, form)}
        print(f"{spec['character']}/{spec['form']}: written")
    for character, form_poses in poses_by_character.items():
        if character in NEW_SPECIALS:
            build_new_specials(character, form_poses)
        elif character in NEW_CHARACTER_SPECIALS:
            build_character_specials(character, form_poses)
        else:
            update_specials(character, form_poses, effects_by_character[character])
    add_spirit_bomb(poses_by_character.get("goku", {}))
    unify_kamehameha()
    print("specials updated")


if __name__ == "__main__":
    sys.exit(main())
