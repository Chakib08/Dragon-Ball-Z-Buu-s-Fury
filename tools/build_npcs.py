#!/usr/bin/env python3
"""Generate the story mode's people and ordinary enemies.

Their sheets (dbz-assets npc/log2, installed in Graphics/assets/npc by
setup.sh) hold several characters each: rows of 32 px cells (Down, Left,
Right, Up), 16 or 32 px wide; columns 0 idle, 2-5 walk.

Writes Config/npcs.json (the townsfolk, who only stand, walk and talk) and
Config/characters/wild_*/base.json (the enemies one meets on the way).

    python3 tools/build_npcs.py
"""

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEETS = "Graphics/assets/npc"
ROWS = {"Down": 0, "Left": 1, "Right": 2, "Up": 3}

# id: (name, sheet, x, y, columns drawn, portrait on the Legacy of Goku 2
# sheet (column, row) or another character's name[, cell width])
FOLK = {
    "chichi": ("Chi-Chi", "goku-family", 0, 32, 10, (0, 7)),
    "bulma": ("Bulma", "bulma-family", 0, 32, 10, (1, 7)),
    "bulma_baby": ("Bulma", "bulma-family", 176, 32, 10, (1, 7)),
    "mrs_brief": ("Mrs. Brief", "bulma-family", 352, 32, 5, (3, 7)),
    "dr_brief": ("Dr. Brief", "bulma-family", 448, 32, 6, (2, 7)),
    "yajirobe": ("Yajirobe", "goku-friends", 0, 32, 6, (6, 7)),
    "puar": ("Puar", "goku-friends", 112, 32, 6, (4, 6)),
    "oolong": ("Oolong", "goku-friends", 224, 32, 6, (5, 6)),
    "chiaotzu": ("Chiaotzu", "goku-friends", 336, 32, 3, (2, 6)),
    "roshi": ("Master Roshi", "kame-house", 0, 32, 5, (6, 6)),
    "maron": ("Maron", "kame-house", 96, 32, 6, (2, 8)),
    "dende": ("Dende", "kamis-lookout", 0, 32, 6, (5, 5)),
    "kami": ("Kami", "kamis-lookout", 112, 32, 2, (4, 5)),
    "popo": ("Mr. Popo", "kamis-lookout", 160, 32, 6, (4, 7)),
    "korin": ("Korin", "kamis-lookout", 272, 32, 1, (5, 7)),
    "farmer": ("Farmer", "generic-npcs", 0, 32, 10, (5, 9)),
    "villager": ("Villager", "generic-npcs", 176, 32, 10, (4, 9)),
    "merchant": ("Merchant", "generic-npcs", 352, 32, 10, (6, 9)),
    "girl_orange": ("Ginger", "generic-npcs", 528, 32, 10, (6, 10)),
    "girl_black": ("Mina", "generic-npcs", 704, 32, 10, (0, 11)),
    "boy_blond": ("Leo", "generic-npcs", 880, 32, 10, (3, 9)),
    "woman_orange": ("Shopkeeper", "generic-npcs", 1056, 32, 10, (2, 11)),
    "girl_blond": ("Nina", "generic-npcs", 1232, 32, 10, (1, 11)),
    "girl_red": ("Ruby", "generic-npcs", 1408, 32, 10, (3, 11)),
    "kid": ("Tommy", "generic-npcs", 1584, 32, 10, (0, 9)),
    "kid_red": ("Billy", "generic-npcs", 0, 192, 10, (1, 9)),
    "woman_brown": ("Laura", "generic-npcs", 176, 192, 13, (5, 10)),
    "girl_long": ("Emi", "generic-npcs", 400, 192, 13, (4, 10)),
    "dogman": ("Mayor", "generic-npcs", 624, 192, 10, (5, 11)),
    "old_blue": ("Elder", "generic-npcs", 800, 192, 6, (2, 10)),
    "old_red": ("Old Man", "generic-npcs", 912, 192, 6, (3, 10)),
    "granny": ("Granny", "generic-npcs", 1024, 192, 6, (4, 11)),
    "police": ("Police Officer", "generic-npcs", 1136, 192, 6, (3, 8)),
    "agent": ("Announcer", "generic-npcs", 1248, 192, 2, (6, 8)),
    "youth": ("Ken", "generic-npcs", 1296, 192, 6, (3, 9)),
    "youth_blue": ("Sam", "generic-npcs", 1408, 192, 6, (0, 10)),
    "woman_long": ("Anna", "generic-npcs", 1520, 192, 6, (2, 11)),
    "namekian": ("Namekian", "generic-npcs", 1632, 192, 6, (6, 5)),
    "scientist": ("Professor", "generic-npcs", 288, 352, 10, (4, 8), 32),
    # Goku back from Yardrat, in its clothes (the Trunks arc)
    "goku_yardrat": ("Goku", "goku-family", 176, 32, 14, (0, 0), 32),
}
# Columns of their flying frames (story scenes: they fly in and land)
FLY_COLUMNS = {"goku_yardrat": [10, 11, 12, 13]}
# Who only speaks (from far away, or through the sky)
VOICES = {
    "king_kai": ("King Kai", (0, 8)), "shenron": ("Shenron", (2, 12)), "mecha_frieza": ("Mecha Frieza", (4, 4)),
    "goku_ssj": ("Goku", (2, 0)), "vegeta_ssj": ("Vegeta", (5, 0)), "gohan_ssj2": ("Gohan", (4, 1)),
    "hercule": ("Hercule", (1, 8)),
}
# Faces of the Buu's Fury sheet (x, y)
BF_VOICES = {"supreme_kai": ("Supreme Kai", "bf", 33, 1849), "babidi": ("Babidi", "bf", 33, 2044)}

# Wild enemies: name, sheet, x, y, cell width, idle, walk, attack, hurt
WILD = {
    "wild_wolf": ("Wolf", "animals", 0, 32, 32, 0, [2, 3, 4, 3], [4, 5, 5, 2] * 3, [1, 3]),
    "wild_gator": ("Alligator", "alligator", 0, 32, 32, 0, [2, 3, 4, 5], [6, 6, 7, 5] * 3, [11, 12]),
    "wild_soldier": ("Frieza Soldier", "generic-npcs", 112, 352, 16, 0, [2, 3, 4, 5], [9, 9, 2, 9, 9, 4] * 2, [6, 7]),
    "wild_mutant": ("Mutant", "generic-npcs", 0, 352, 16, 0, [2, 3, 4, 5], [4, 2, 4, 2] * 3, [1, 3]),
    "wild_bandit": ("Bandit", "generic-npcs", 352, 32, 16, 0, [2, 3, 4, 5], [9, 8, 9, 8] * 3, [6, 7]),
    "wild_thug": ("Thug", "generic-npcs", 0, 32, 16, 0, [2, 3, 4, 5], [9, 8, 9, 8] * 3, [6, 7]),
}


def frame(name, sheet_x, sheet_y, cell, column, row):
    return {"AnimationName": name, "x": sheet_x + column * cell, "y": sheet_y + ROWS[row] * 32,
            "Area Width": cell, "Area Height": 32, "Size": {"Width": cell, "Height": 32}}


def wild_config(name, spec):
    _, sheet, x, y, cell, idle, walk, attack, hurt = spec
    frames = []
    for row in ROWS:
        # (the cell of column 1 is empty in the row seen from behind)
        safe = lambda column: idle if row == "Up" and column == 1 else column
        # The game mirrors the right-facing frames for the left
        source = "Right" if row == "Left" else row
        add = lambda label, column: frames.append(frame(label, x, y, cell, safe(column), source))
        add(f"IDLE {row}", idle)
        for i, column in enumerate(walk):
            add(f"Walk {row} {i}", column)
            add(f"Run {row} {i}", column)
        for i, column in enumerate(attack):
            add(f"Attack {row} {i}", column)
        for i, column in enumerate(hurt):
            add(f"Hurt {row} {i}", column)
        for i in range(3):
            add(f"Special {row} {i}", attack[0])
        add(f"Block {row} 0", idle)
    return {"Character": name, "Image path": f"{SHEETS}/{sheet}.png", "Animations": frames}


def main():
    folk = {}
    for who, entry in FOLK.items():
        name, sheet, x, y, columns, face = entry[:6]
        cell = entry[6] if len(entry) > 6 else 16
        folk[who] = {"name": name, "sheet": f"{SHEETS}/{sheet}.png", "x": x, "y": y, "cell": cell,
                     "columns": columns, "face": ["log2", face[0] * 64, 63 + face[1] * 64]}
        if who in FLY_COLUMNS:
            folk[who]["fly"] = FLY_COLUMNS[who]
    for who, (name, face) in VOICES.items():
        folk[who] = {"name": name, "face": ["log2", face[0] * 64, 63 + face[1] * 64]}
    for who, (name, *face) in BF_VOICES.items():
        folk[who] = {"name": name, "face": face}
    with open(os.path.join(ROOT, "Config", "npcs.json"), "w", encoding="utf-8") as file:
        file.write('{\n  "comment": "Story mode people, generated by tools/build_npcs.py",\n  "folk": {\n')
        file.write(",\n".join(f"    {json.dumps(who)}: {json.dumps(entry)}" for who, entry in folk.items()))
        file.write("\n  },\n  \"wild\": ")
        file.write(json.dumps({name: spec[0] for name, spec in WILD.items()}) + "\n}\n")
    for name, spec in WILD.items():
        folder = os.path.join(ROOT, "Config", "characters", name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "base.json"), "w", encoding="utf-8") as file:
            json.dump(wild_config(name, spec), file, indent=2)
            file.write("\n")
    print(f"{len(folk)} people, {len(WILD)} wild enemies")


if __name__ == "__main__":
    main()
