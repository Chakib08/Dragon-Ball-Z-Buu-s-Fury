"""Each character's own strength, whoever controls it (the player, an ally,
an enemy, or the other player online).

Config/stats.json gives every character six numbers, as the character
screen shows them. An average fighter (Gohan is the reference) has

    hp       3000  its health
    attack   100   damage of its punches and kicks
    defense  100   how well it takes hits: damage taken is divided by it
    special  100   damage of its special techniques (ki blasts, beams...)
    ki       100   how much ki it holds (what its techniques cost from)
    speed    100   walking and running speed

and the others are as many times as strong as their numbers say: 3500 HP
is 3500 / 3000 of an average fighter's health, attack 150 hits 1.5 times
as hard. The game's own scale (Character.MAX_HP, the damage of a punch)
stays the same; the numbers only say who is stronger.

"power_ups" can say when a character controlled by the game (an ally or an
enemy) transforms: each level with the share of HP left at which it does,
for instance Goku: SSJ at 70% (30% lost), SSJ3 at 50%. A Saiyan without
an entry powers up once, when its difficulty says (difficulty.py).

An enemy's difficulty (Config/enemies.json, difficulty.py) applies on top:
the stats are who the fighter is, the difficulty how hard the AI plays.
A character missing from the file is average.
"""

import json
import os
from dataclasses import dataclass

from utils.config import Config

# An average fighter's numbers
AVERAGE_HP = 3000
AVERAGE_RATING = 100


@dataclass(frozen=True)
class Stats:
    hp: int = AVERAGE_HP
    attack: int = AVERAGE_RATING
    defense: int = AVERAGE_RATING
    special: int = AVERAGE_RATING
    ki: int = AVERAGE_RATING
    speed: int = AVERAGE_RATING

    # How many times an average fighter's each one is
    @property
    def hp_factor(self):
        return self.hp / AVERAGE_HP

    @property
    def attack_factor(self):
        return self.attack / AVERAGE_RATING

    @property
    def defense_factor(self):
        return self.defense / AVERAGE_RATING

    @property
    def special_factor(self):
        return self.special / AVERAGE_RATING

    @property
    def ki_factor(self):
        return self.ki / AVERAGE_RATING

    @property
    def speed_factor(self):
        return self.speed / AVERAGE_RATING


AVERAGE = Stats()
FIELDS = ("hp", "attack", "defense", "special", "ki", "speed")

_stats = None
_power_ups = None


def _entry(values):
    """A character's Stats; a missing number is average, a broken one too."""
    numbers = {}
    for field in FIELDS:
        try:
            value = float(values[field])
        except (KeyError, TypeError, ValueError):
            continue
        if value > 0:
            numbers[field] = round(value)
    return Stats(**numbers)


def _load():
    global _stats, _power_ups
    if _stats is None:
        path = os.path.join(os.path.dirname(os.path.normpath(Config.CONFIG_DIR)), "stats.json")
        try:
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, ValueError):
            data = {}
        characters = data.get("characters", {})
        _stats = {name: _entry(values) for name, values in characters.items() if isinstance(values, dict)}
        _power_ups = {}
        for name, steps in data.get("power_ups", {}).items():
            try:
                # Weakest level (most HP left) first
                _power_ups[name] = tuple(sorted(((str(form), float(share)) for form, share in steps),
                                                key=lambda step: -step[1]))
            except (TypeError, ValueError):
                continue
    return _stats


def character_stats(name):
    return _load().get(name, AVERAGE)


def power_ups(name):
    """((form, share of HP left), ...) when the game transforms this
    character, weakest level first; () when none is set."""
    _load()
    return _power_ups.get(name, ())
