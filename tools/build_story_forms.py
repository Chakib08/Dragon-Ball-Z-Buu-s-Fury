#!/usr/bin/env python3
"""Generate the sprite configs of the story mode's own fighters and actors:
Frieza's four anime forms and Krillin in his Namek armor (the Namek arc),
and Teen Trunks as a Super Saiyan (the future, when Gohan dies).

Graphics/assets/frieza/forms.png (dbz-assets: frieza/forms.png) lays out each
form in three columns, front, back and side (drawn facing left), with rows of
labelled moves; every frame sits in a magenta box on a green page. The boxes
are found on the sheet, so only where each move starts is listed below.

    frieza_first, frieza_second, frieza_third: one form each, with the
        frames of their transformation into the next one ("Transform 0..")

frieza_final, the fourth form, is drawn from Graphics/assets/frieza/base.png
(dbz-assets: frieza/final.png), the sheet of the game's own Frieza: the same
frames and techniques, and its 100% Full Power form (ssj.json): the same
frames, bigger.

The game mirrors every "Left" frame (its sheets draw the side facing right):
these sheets draw it facing left, so both side directions are flipped here.

Graphics/assets/krillin/armor.png (dbz-assets: krillin-npc/armor.png) has
Krillin in his gi (left) and in his Namek armor (right), 18 x 32 cells: an
actor of the story's scenes (krillin_namek).

Teen Trunks' Super Saiyan form (trunks_teen/ssj.json) is his own sheet with
the hair turned gold: the colours of adult Future Trunks' two sheets, which
share his palette. His sheet's last frames, Trunks crying over Gohan then
turning gold, are his "Transform" frames.

Graphics/assets/cold_meca_frieza/sheet.png (dbz-assets:
cold_meca_frieza/cold_meca_frieza.png): King Cold (64 x 64 cells, an actor
of the story's scenes: king_cold) and Mecha Frieza (32 x 32 cells, a
fighter: frieza_mecha; cut in two as he falls, his "Faint" frames).

    python3 tools/build_story_forms.py
"""

import json
import os
import sys
from collections import deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = "Graphics/assets/frieza/forms.png"
PAGE = (0, 255, 0)
BOX = {"R": 248, "G": 0, "B": 248}
# The 100% Full Power form: the final form, bulging with muscles
FULL_POWER_SCALE = 1.3

# Each move: (y of its row, x of each frame). Side frames face left.
# Punches: 8 frames, 4 moves of 2 (the game plays 4 moves of 3)
FORMS = {
    "frieza_first": {
        "Down": {"idle": (56, [8, 32]), "walk": (120, [8, 32, 56, 80]),
                 "punch": [(184, [8, 32, 56, 80, 112, 136, 160, 184])], "fire": (248, [8, 32, 56])},
        "Up": {"idle": (56, [216, 240]), "walk": (120, [216, 240, 264, 288]),
               "punch": [(184, [216, 240, 264, 288, 320, 344, 368, 392])], "fire": (248, [216, 240, 264])},
        "Side": {"idle": (56, [424, 448]), "walk": (120, [424, 448, 472, 496]),
                 "punch": [(184, [424, 464, 504, 544, 592, 632, 672, 712])], "fire": (248, [424, 464, 504])},
        "transform": (312, [8, 48, 88, 128, 168]),
    },
    "frieza_second": {
        "Down": {"idle": (56, [760, 800]), "walk": (152, [760, 800, 840, 880]),
                 "punch": [(248, [760, 800, 840, 880]), (320, [760, 800, 840, 880])],
                 "fire": (416, [760, 800, 840])},
        "Up": {"idle": (56, [928, 968]), "walk": (152, [928, 968, 1008, 1048]),
               "punch": [(248, [928, 968, 1008, 1048]), (320, [928, 968, 1008, 1048])],
               "fire": (416, [928, 968, 1008])},
        "Side": {"idle": (56, [1096, 1136]), "walk": (152, [1096, 1136, 1176, 1216]),
                 "punch": [(248, [1096, 1136, 1176, 1216]), (320, [1096, 1136, 1176, 1216])],
                 "fire": (416, [1088, 1128, 1168])},
        "transform": (512, [760, 800, 840, 880, 920]),
    },
    "frieza_third": {
        "Down": {"idle": (56, [1264, 1304]), "walk": (120, [1264, 1304, 1344, 1384]),
                 "punch": [(184, [1264, 1304, 1344, 1384]), (224, [1264, 1304, 1344, 1384])],
                 "fire": (288, [1264, 1304, 1344])},
        "Up": {"idle": (56, [1432, 1472]), "walk": (120, [1432, 1472, 1512, 1552]),
               "punch": [(184, [1432, 1472, 1512, 1552]), (224, [1432, 1472, 1512, 1552])],
               "fire": (288, [1432, 1472, 1512])},
        "Side": {"idle": (56, [1600, 1640]), "walk": (120, [1600, 1640, 1680, 1720]),
                 "punch": [(184, [1600, 1640, 1680, 1720]), (224, [1600, 1640, 1680, 1720])],
                 "fire": (288, [1600, 1640, 1680])},
        "transform": (352, [1264, 1304, 1344, 1384, 1424]),
    },
}
# 8 punch frames played as the game's 4 moves of 3
ATTACK = [0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 7, 7]
DIRECTIONS = {"Down": "Down", "Up": "Up", "Right": "Side", "Left": "Side"}

# Krillin in his Namek armor: right half of the sheet, 18 x 32 cells
# from x=187 (each sprite is centred in its cell: his hands reach its edges)
KRILLIN_SHEET = "Graphics/assets/krillin/armor.png"
KRILLIN_X, KRILLIN_CELL, KRILLIN_ROW = 187, 18, 34
KRILLIN_ROWS = {"Down": 0, "Side": 1, "Up": 2, "Down2": 3}
KRILLIN = {"idle": [0], "walk": [2, 3, 4, 5], "hurt": [0, 1], "faint": [2, 3]}


def find_boxes(sheet):
    """{(x, y): (width, height)} of every box on the page."""
    width, height = sheet.get_size()
    seen = bytearray(width * height)
    boxes = {}
    for x in range(width):
        for y in range(height):
            if seen[y * width + x] or tuple(sheet.get_at((x, y)))[:3] == PAGE:
                continue
            todo = deque([(x, y)])
            seen[y * width + x] = 1
            x0, y0, x1, y1 = x, y, x, y
            while todo:
                a, b = todo.popleft()
                x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, a), max(y1, b)
                for p, q in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                    if 0 <= p < width and 0 <= q < height and not seen[q * width + p] \
                            and tuple(sheet.get_at((p, q)))[:3] != PAGE:
                        seen[q * width + p] = 1
                        todo.append((p, q))
            boxes[(x0, y0)] = (x1 - x0 + 1, y1 - y0 + 1)
    return boxes


def frame(name, box, flip=False, background=BOX):
    x, y, width, height = box
    entry = {"AnimationName": name, "x": x, "y": y, "Area Width": width, "Area Height": height,
             "Size": {"Width": width, "Height": height}}
    if background is not None:
        entry["Background"] = background
    if flip:
        entry["Flip"] = True
    return entry


def form_config(name, spec, boxes):
    def box(y, x):
        if (x, y) not in boxes:
            sys.exit(f"{name}: no frame box at ({x}, {y}) on {SHEET}")
        return (x, y, *boxes[(x, y)])

    def row(move):
        y, xs = move
        return [box(y, x) for x in xs]

    animations = []
    poses = {}
    for direction, column in DIRECTIONS.items():
        moves = spec[column]
        # Drawn facing left: flipped to the right (and back again for "Left")
        flip = column == "Side"
        idle, walk, fire = row(moves["idle"]), row(moves["walk"]), row(moves["fire"])
        punches = [b for move in moves["punch"] for b in row(move)]
        add = lambda label, b: animations.append(frame(label, b, flip))
        add(f"IDLE {direction}", idle[0])
        for index, b in enumerate(walk):
            add(f"Walk {direction} {index}", b)
            add(f"Run {direction} {index}", b)
        for index, which in enumerate(ATTACK):
            add(f"Attack {direction} {index}", punches[which])
        # No hurt sprites: a step back to the guard, the second idle frame
        add(f"Hurt {direction} 0", idle[-1])
        add(f"Hurt {direction} 1", idle[0])
        add(f"Block {direction} 0", idle[-1])
        for index, b in enumerate(fire):
            add(f"Special {direction} {index}", b)
        if "angry" in moves:
            for index, b in enumerate(row(moves["angry"])):
                add(f"Angry {direction} {index}", b)
        if direction != "Left":
            poses[direction] = [list(b) for b in (fire[0], fire[1], fire[-1])]
    for key, label in (("transform", "Transform"), ("faint", "Faint")):
        if key in spec:
            for index, b in enumerate(row(spec[key])):
                animations.append(frame(f"{label} {index}", b))
    return animations, poses


def techniques(forms_poses):
    """Its Energy Blast and Death Beam, posed with its own firing frames."""
    effects = "Graphics/assets/effects/sfx.png"
    blast = {"projectile": [[72, 8, 16, 16]],
             "hit": [[16, 232, 16, 16], [32, 232, 32, 32], [64, 232, 32, 32], [96, 232, 32, 32],
                     [128, 232, 32, 32]]}
    beam = {"projectile": [[72, 8, 16, 16]], "hit": [[72, 8, 16, 16]]}
    entries = []
    for technique_id, name, effect in (("energy_blast", "Energy Blast", blast), ("death_beam", "Death Beam", beam)):
        forms = {form: {**effect, "sheet": effects, "background": "auto",
                        "pose": {**poses, "right_flip": True}, "fire_at": 1}
                 for form, poses in forms_poses.items()}
        entries.append({"id": technique_id, "name": name, "kind": "projectile", "forms": forms})
    return {"techniques": entries}


def krillin_config(sheet):
    def box(column, row):
        return (KRILLIN_X + column * KRILLIN_CELL, 2 + KRILLIN_ROWS[row] * KRILLIN_ROW, KRILLIN_CELL, 32)

    background = dict(zip("RGB", tuple(sheet.get_at((KRILLIN_X, 0)))[:3]))
    animations = []
    for direction, row in (("Down", "Down"), ("Up", "Up"), ("Right", "Side"), ("Left", "Side")):
        flip = row == "Side"  # drawn facing left (see the top)
        animations.append(frame(f"IDLE {direction}", box(KRILLIN["idle"][0], row), flip, background))
        for index, column in enumerate(KRILLIN["walk"]):
            animations.append(frame(f"Walk {direction} {index}", box(column, row), flip, background))
        for index, column in enumerate(KRILLIN["hurt"]):
            animations.append(frame(f"Hurt {direction} {index}", box(column, "Down2"), False, background))
    for index, column in enumerate(KRILLIN["faint"]):
        animations.append(frame(f"Faint {index}", box(column, "Down2"), False, background))
    return {"Character": "krillin_namek", "Image path": KRILLIN_SHEET, "Animations": animations}


# Teen Trunks' hair, lavender to gold (from trunks_future base.png -> ssj.png)
GOLD_HAIR = [[[123, 33, 123], [173, 123, 57]], [[214, 82, 255], [231, 165, 66]], [[239, 173, 255], [255, 255, 57]]]


def teen_trunks_ssj():
    with open(os.path.join(ROOT, "Config", "characters", "trunks_teen", "base.json"), encoding="utf-8") as file:
        base = json.load(file)
    # (its transformation is the base sheet's: the hair turns gold in it)
    animations = [a for a in base["Animations"] if not a["AnimationName"].startswith("Transform ")]
    return {"Character": "trunks_teen", "Image path": base["Image path"], "Recolor": GOLD_HAIR,
            **{key: value for key, value in base.items() if key not in ("Character", "Image path")},
            "Animations": animations}


def teen_trunks_techniques():
    """His techniques, posed the same in his Super Saiyan form (its sheet is
    his own, recoloured)."""
    with open(os.path.join(ROOT, "Config", "characters", "trunks_teen", "specials.json"), encoding="utf-8") as file:
        data = json.load(file)
    for technique in data["techniques"]:
        forms = technique.get("forms", {})
        if "base" in forms:
            forms["ssj"] = forms["base"]
    return data


def final_form():
    """frieza_final: the game's Frieza (final.png), and bigger at 100%."""
    def load(file_name):
        with open(os.path.join(ROOT, "Config", "characters", "frieza", file_name), encoding="utf-8") as file:
            return json.load(file)

    base = load("base.json")
    base["Character"] = "frieza_final"
    write("frieza_final", "base.json", base)
    write("frieza_final", "ssj.json", {**base, "Scale": FULL_POWER_SCALE})
    specials = load("specials.json")
    for technique in specials["techniques"]:
        forms = technique.get("forms", {})
        if "base" in forms:
            forms["ssj"] = forms["base"]
    write("frieza_final", "specials.json", specials)


COLD_SHEET = "Graphics/assets/cold_meca_frieza/sheet.png"
# Mecha Frieza: 32 x 32 cells from (928, 64); the side ones lean left
MECHA = {"front": [0, 1, 3, 5, 9], "side": [2, 4, 8], "point": 6, "hurt": 7, "cut": [10, 11, 12],
         "back": [(928, 96), (960, 96), (928, 128), (960, 128)]}
# King Cold: 64 x 64 cells from (0, 64); side ones at (0|64, 128|192)
COLD = {"front": [0, 2, 5, 9], "angry": [6, 7, 8, 10], "side": (0, 128), "back": (64, 192),
        "hurt": 12, "down": 13}


def cell_frame(sheet, name, box, flip=False):
    """A frame of a sheet whose cells each have their own background."""
    background = dict(zip("RGB", tuple(sheet.get_at((box[0] + 1, box[1] + 1)))[:3]))
    return frame(name, box, flip, background)


def mecha_frieza(sheet):
    def cell(index):
        return (928 + 32 * index, 64, 32, 32)

    back = [(x, y, 32, 32) for x, y in MECHA["back"]]
    rows = {
        "Down": {"idle": cell(0), "walk": [cell(i) for i in (0, 3, 1, 5)],
                 "attack": [cell(MECHA["point"]), cell(9), cell(0)], "special": [cell(9), cell(MECHA["point"])],
                 "hurt": cell(MECHA["hurt"])},
        "Side": {"idle": cell(2), "walk": [cell(i) for i in (2, 4, 8, 4)],
                 "attack": [cell(8), cell(MECHA["point"]), cell(4)], "special": [cell(2), cell(MECHA["point"])],
                 "hurt": cell(MECHA["hurt"])},
        "Up": {"idle": back[0], "walk": back, "attack": [back[1], back[3], back[0]], "special": [back[0], back[2]],
               "hurt": back[1]},
    }
    animations, poses = [], {}
    for direction, column in DIRECTIONS.items():
        row = rows[column]
        flip = column == "Side"  # leaning left (see the top)
        add = lambda label, box: animations.append(cell_frame(sheet, label, box, flip))
        add(f"IDLE {direction}", row["idle"])
        for index, box in enumerate(row["walk"]):
            add(f"Walk {direction} {index}", box)
            add(f"Run {direction} {index}", box)
        for index in range(12):
            add(f"Attack {direction} {index}", row["attack"][index // 4 % len(row["attack"])])
        add(f"Hurt {direction} 0", row["hurt"])
        add(f"Hurt {direction} 1", row["idle"])
        add(f"Block {direction} 0", row["idle"])
        for index, box in enumerate(row["special"]):
            add(f"Special {direction} {index}", box)
        if direction != "Left":
            poses[direction] = [list(b) for b in (row["special"][0], row["special"][1], row["special"][1])]
    for index, i in enumerate(MECHA["cut"]):
        animations.append(cell_frame(sheet, f"Faint {index}", cell(i)))
    return {"Character": "frieza_mecha", "Image path": COLD_SHEET, "Animations": animations}, poses


def king_cold(sheet):
    def cell(index):
        return (64 * index, 64, 64, 64)

    side, back = (*COLD["side"], 64, 64), (*COLD["back"], 64, 64)
    animations = []
    for direction, box in (("Down", cell(0)), ("Up", back), ("Right", side), ("Left", side)):
        flip = direction in ("Right", "Left")  # facing left (see the top)
        animations.append(cell_frame(sheet, f"IDLE {direction}", box, flip))
        for index, i in enumerate(COLD["front"]):
            animations.append(cell_frame(sheet, f"Walk {direction} {index}", box if flip or direction == "Up"
                                         else cell(i), flip))
        animations.append(cell_frame(sheet, f"Hurt {direction} 0", cell(COLD["hurt"])))
        animations.append(cell_frame(sheet, f"Hurt {direction} 1", cell(COLD["hurt"])))
        for index, i in enumerate(COLD["angry"]):
            animations.append(cell_frame(sheet, f"Special {direction} {index}", cell(i)))
    animations.append(cell_frame(sheet, "Faint 0", cell(COLD["hurt"])))
    animations.append(cell_frame(sheet, "Faint 1", cell(COLD["down"])))
    return {"Character": "king_cold", "Image path": COLD_SHEET, "Animations": animations}


# Teen Trunks over Gohan's body: crying, rising, golden (his sheet's top row)
TEEN_TRANSFORM = [992, 1024, 1056, 1088, 1120, 1152]


def teen_trunks_transform():
    path = os.path.join(ROOT, "Config", "characters", "trunks_teen", "base.json")
    with open(path, encoding="utf-8") as file:
        base = json.load(file)
    sheet = pygame.image.load(os.path.join(ROOT, base["Image path"]))
    base["Animations"] = [a for a in base["Animations"] if not a["AnimationName"].startswith(("Transform ", "Anger "))]
    for index, x in enumerate(TEEN_TRANSFORM):
        base["Animations"].append(cell_frame(sheet, f"Transform {index}", (x, 32, 32, 32)))
    for index, x in enumerate(TEEN_ANGER):
        base["Animations"].append(cell_frame(sheet, f"Anger {index}", (x, 32, 32, 32)))
    return base


# Flying (Legacy of Goku 2 sheets): the column of the first of 4 frames,
# rows Down (y 32), side (y 96, facing right) and Up (y 128); the same in
# their Super Saiyan sheet
FLY = {"goku_log2": 1472, "vegeta_log2": 1376, "gohan_teen": 1344, "piccolo": 1344, "trunks_future": 1408}
FLY_ROWS = {"Down": 32, "Right": 96, "Left": 96, "Up": 128}
# Forms flying on those frames: base and SSJ, and Super Vegeta's sheet
# (vegeta_log2/ssj2.json: his SSJ sheet redrawn, the same layout)
FLY_FORMS = {"vegeta_log2": ("base.json", "ssj.json", "ssj2.json")}
# Teen Trunks on his knees, hitting the ground (over Gohan's body)
TEEN_ANGER = [960, 992, 960, 992]


def with_flight(name, file_name):
    """Its "Fly <direction> 0..3" frames, added to (or renewed in) its config."""
    path = os.path.join(ROOT, "Config", "characters", name, file_name)
    with open(path, encoding="utf-8") as file:
        config = json.load(file)
    sheet = pygame.image.load(os.path.join(ROOT, config["Image path"]))
    config["Animations"] = [a for a in config["Animations"] if not a["AnimationName"].startswith("Fly ")]
    for direction, y in FLY_ROWS.items():
        for index in range(4):
            config["Animations"].append(cell_frame(sheet, f"Fly {direction} {index}", (FLY[name] + 32 * index, y, 32, 32)))
    return config


def write(name, file_name, data):
    folder = os.path.join(ROOT, "Config", "characters", name)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, file_name), "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
        file.write("\n")


def main():
    pygame.init()
    for path in (SHEET, KRILLIN_SHEET, COLD_SHEET):
        if not os.path.exists(os.path.join(ROOT, path)):
            sys.exit(f"{path} is missing: run ./setup.sh")
    sheet = pygame.image.load(os.path.join(ROOT, SHEET))
    boxes = find_boxes(sheet)
    for name, spec in FORMS.items():
        animations, poses = form_config(name, spec, boxes)
        write(name, "base.json", {"Character": name, "Image path": SHEET, "Animations": animations})
        write(name, "specials.json", techniques({"base": poses}))
    final_form()
    write("krillin_namek", "base.json", krillin_config(pygame.image.load(os.path.join(ROOT, KRILLIN_SHEET))))
    write("trunks_teen", "base.json", teen_trunks_transform())
    write("trunks_teen", "ssj.json", teen_trunks_ssj())
    write("trunks_teen", "specials.json", teen_trunks_techniques())
    cold = pygame.image.load(os.path.join(ROOT, COLD_SHEET))
    mecha, poses = mecha_frieza(cold)
    write("frieza_mecha", "base.json", mecha)
    write("frieza_mecha", "specials.json", techniques({"base": poses}))
    write("king_cold", "base.json", king_cold(cold))
    for name in FLY:
        for file_name in FLY_FORMS.get(name, ("base.json", "ssj.json")):
            if os.path.exists(os.path.join(ROOT, "Config", "characters", name, file_name)):
                write(name, file_name, with_flight(name, file_name))
    print("Wrote", ", ".join([*FORMS, "frieza_final", "krillin_namek", "trunks_teen (ssj, transform)", "frieza_mecha",
                              "king_cold", *(f"{name} (fly)" for name in FLY)]))


if __name__ == "__main__":
    main()
