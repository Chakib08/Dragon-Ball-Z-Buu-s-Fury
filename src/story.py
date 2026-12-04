"""The story mode's script and the player's progress in it.

Config/story.json holds the arcs. Each has its hero (the player does not
choose), its partners (who the second player plays in the story mode for 2
players, coop.py: the first who is not the hero) and its quest: steps done one after the other. Side quests, given by
people one meets, are lists of the same steps. A step:

    do        "talk" (to who, on map), "go" (to map), "kill" (n of kind,
              anywhere or on map), "collect" (n of item, lying on map),
              "fight" (foes, on map), "scene" (only what is said)
    text      the objective, as the player reads it
    warp      the map the hero is taken to when the step starts
    say       [[who, line], ...] when it starts (a talk: when one talks)
    after     [[who, line], ...] once it is done
    give      {"xp", "zeni", items...} once it is done
    become    {"hero", "form", "forms"}: who the player is from here on;
              "keep_form": true, a fight's hero stays in that form throughout
    acts      a scene played on the map, the player watching (see
              story_cutscene.py): Frieza transforms, Krillin blows up...

and for a fight: foes [[name, {"hp", "dmg", "form"}]], allies, until (share
of HP left at which the foe gives up), survive (seconds), music; finisher
(the only technique that beats the first foe) and one_shot (it beats it in
one hit); at (where on the map the fight happens) and watchers ([[who, at]]:
who stands watching it).

Each map is a town or the wild (story_world.zone): people live in towns,
where nobody fights; enemies roam the wild. So quests send the player to
talk in towns and to beat enemies in the wild.

Progress is what is saved (story_save.json, next to the settings): where the
story is, the hero's level, the bag, the side quests.
"""

import json
import os

import roster
import settings as user_settings
from utils.config import Config

SAVE_NAME = "story_save.json"
STEP_KINDS = ("talk", "go", "kill", "collect", "fight", "scene")

# Level: what each adds, and the XP the next one takes
MAX_LEVEL = 50
HP_PER_LEVEL = 0.06
POWER_PER_LEVEL = 0.04
# Wild enemies and bosses grow with the arcs
FOE_HP_PER_ARC = 0.07
FOE_DAMAGE_PER_ARC = 0.06

# The bag: id -> (name, what it does, price, icon box on the items sheet)
ITEMS = {
    "senzu": ("Senzu Bean", "Restores all HP and KI", 300, (211, 74, 28, 25)),
    "herb": ("Red Capsule", "Restores half of the HP", 60, (96, 74, 20, 38)),
    "energy": ("Blue Capsule", "Restores all KI", 40, (119, 154, 20, 38)),
}
# What quests ask for: id -> (name, icon box)
QUEST_ITEMS = {
    "fish": ("Fish", (166, 273, 31, 18)), "bread": ("Lunch", (409, 366, 41, 38)),
    "book": ("Math Book", (209, 139, 31, 38)), "part": ("Machine Part", (443, 214, 37, 38)),
    "record": ("Old Record", (524, 278, 36, 28)), "key": ("Gold Key", (434, 144, 41, 24)),
    "radar": ("Dragon Radar", (311, 74, 39, 33)), "paper": ("Letter", (314, 139, 35, 41)),
    "dragon_ball": ("Dragon Ball", (488, 91, 38, 38)),
}

_data = None


def data():
    global _data
    if _data is None:
        _data = {}
        for key, name in (("story", "story.json"), ("world", "story_world.json"), ("people", "npcs.json")):
            with open(os.path.join(Config.ROOT_DIR, "Config", name), encoding="utf-8") as file:
                _data[key] = json.load(file)
    return _data


def arcs():
    return data()["story"]["arcs"]


def side_quests():
    return data()["story"]["side_quests"]


def side_quest(quest_id):
    return next((quest for quest in side_quests() if quest["id"] == quest_id), None)


def person_name(who):
    """What someone is called in the dialogs."""
    entry = data()["people"]["folk"].get(who)
    if entry:
        return entry["name"]
    names = data()["story"].get("names", {})
    return names.get(who) or roster.display_name(who).split(" (")[0]


def item_name(item):
    if item in ITEMS:
        return ITEMS[item][0]
    return QUEST_ITEMS[item][0] if item in QUEST_ITEMS else item.title()


def wild_name(kind, many=False):
    name = data()["people"]["wild"].get(kind, kind)
    if not many:
        return name
    return "Wolves" if name == "Wolf" else name + "s"


def xp_for(level):
    """XP to go from this level to the next."""
    return 40 + 25 * (level - 1)


def save_path():
    return os.path.join(os.path.dirname(user_settings.settings_path()), SAVE_NAME)


def _int(value, default, low=0, high=10 ** 9):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


class Progress:
    """Everything about a game that is saved."""

    def __init__(self):
        self.arc = 0
        self.step = 0
        # What the current step counts (enemies beaten, things found)
        self.count = 0
        self.level = 1
        self.xp = 0
        self.zeni = 50
        self.bag = {"herb": 2, "energy": 1}
        # Side quests: id -> {"step", "count"}; done: their ids
        self.quests = {}
        self.done = []
        # Things picked up for good: "map:item:index"
        self.taken = []
        # Regions the hero has been to (he can fly back there)
        self.regions = []
        self.map = None
        self.position = None
        self.hp = None
        self.hero = None
        self.form = None
        self.forms = None
        self.finished = False

    # ---- Saving -------------------------------------------------------------------
    def to_json(self):
        return dict(self.__dict__)

    @classmethod
    def from_json(cls, saved):
        """A saved game; whatever is missing or odd gets its default."""
        progress = cls()
        if not isinstance(saved, dict):
            return progress
        progress.arc = _int(saved.get("arc"), 0, 0, len(arcs()) - 1)
        steps = arcs()[progress.arc]["steps"]
        progress.step = _int(saved.get("step"), 0, 0, max(0, len(steps) - 1))
        for name, low, high in (("count", 0, 999), ("level", 1, MAX_LEVEL), ("xp", 0, 10 ** 6),
                                ("zeni", 0, 10 ** 7)):
            setattr(progress, name, _int(saved.get(name), getattr(progress, name), low, high))
        bag = saved.get("bag")
        if isinstance(bag, dict):
            progress.bag = {str(item): _int(n, 0, 0, 99) for item, n in bag.items()
                            if item in ITEMS or item in QUEST_ITEMS}
        quests = saved.get("quests")
        if isinstance(quests, dict):
            for quest_id, state in quests.items():
                quest = side_quest(quest_id)
                if quest and isinstance(state, dict):
                    progress.quests[quest_id] = {
                        "step": _int(state.get("step"), 0, 0, len(quest["steps"]) - 1),
                        "count": _int(state.get("count"), 0, 0, 999)}
        for name in ("done", "taken", "regions"):
            values = saved.get(name)
            if isinstance(values, list):
                setattr(progress, name, [str(value) for value in values])
        place = saved.get("map")
        if place in data()["world"]["maps"]:
            progress.map = place
            position = saved.get("position")
            if isinstance(position, list) and len(position) == 2 and \
                    all(isinstance(value, (int, float)) for value in position):
                progress.position = position
        hp = saved.get("hp")
        progress.hp = float(hp) if isinstance(hp, (int, float)) and hp > 0 else None
        for name in ("hero", "form"):
            value = saved.get(name)
            setattr(progress, name, value if isinstance(value, str) else None)
        forms = saved.get("forms")
        progress.forms = [str(form) for form in forms] if isinstance(forms, list) else None
        progress.finished = bool(saved.get("finished"))
        return progress

    def save(self):
        path = save_path()
        try:
            # Whole or not at all: a game cut off while saving keeps the old one
            with open(path + ".part", "w", encoding="utf-8") as file:
                json.dump(self.to_json(), file, indent=1)
            os.replace(path + ".part", path)
        except OSError:
            pass  # not being able to save must not stop the game

    # ---- Where the story is --------------------------------------------------------
    @property
    def arc_data(self):
        return arcs()[self.arc]

    @property
    def step_data(self):
        """The main quest's current step (None once everything is over)."""
        steps = self.arc_data["steps"]
        return steps[self.step] if not self.finished and self.step < len(steps) else None

    def hero_now(self):
        """(hero, form, forms allowed) the player plays."""
        arc = self.arc_data
        return (self.hero or arc["hero"], self.form if self.hero or self.form else arc.get("form"),
                self.forms if self.forms is not None else arc.get("forms"))

    def steps(self):
        """[(quest or None for the main one, step, count)] being done."""
        found = []
        if self.step_data is not None:
            found.append((None, self.step_data, self.count))
        for quest_id, state in self.quests.items():
            quest = side_quest(quest_id)
            found.append((quest, quest["steps"][state["step"]], state["count"]))
        return found

    # ---- The bag and the level -------------------------------------------------------
    def add(self, item, count=1):
        self.bag[item] = max(0, min(99, self.bag.get(item, 0) + count))
        if not self.bag[item]:
            del self.bag[item]

    def has(self, item):
        return self.bag.get(item, 0)

    def gain_xp(self, amount):
        """Returns how many levels were gained."""
        gained = 0
        self.xp += int(amount)
        while self.level < MAX_LEVEL and self.xp >= xp_for(self.level):
            self.xp -= xp_for(self.level)
            self.level += 1
            gained += 1
        if self.level >= MAX_LEVEL:
            self.xp = 0
        return gained

    @property
    def hp_factor(self):
        return 1 + HP_PER_LEVEL * (self.level - 1)

    @property
    def power_factor(self):
        return 1 + POWER_PER_LEVEL * (self.level - 1)


def load():
    """The saved game, or None."""
    try:
        with open(save_path(), encoding="utf-8") as file:
            saved = json.load(file)
    except (OSError, ValueError):
        return None
    return Progress.from_json(saved) if isinstance(saved, dict) else None


def playable():
    """Whether the story's sheets and first map are installed."""
    from story_world import map_built
    try:
        arc = arcs()[0]
        return roster.installed(arc["hero"]) and map_built(arc["start"])
    except (OSError, ValueError, KeyError, IndexError):
        return False


def step_text(step, count):
    """The objective as the player reads it, with how far it is."""
    text = step.get("text", "")
    if step["do"] in ("kill", "collect") and step.get("n", 1) > 1:
        text += f" ({min(count, step['n'])}/{step['n']})"
    return text


def reset():
    """Read the files again (tests)."""
    global _data
    _data = None
