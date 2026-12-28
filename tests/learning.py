"""Learning for CivPlayerOne: judge a finished game, remember the lessons, adjust the strategy.

The memory file holds the best known parameters, their fitness and a history of all games.
Fitness = own score / average score of the AI nations that started the game (1.0 = as good as they are).
"""
import json, random
from pathlib import Path

MEMORY = Path(__file__).resolve().parent / "civplayerone.json"

# name: (start value, minimum, maximum, step)
PARAMS = {
    "city_target": (18, 8, 40, 3),          # keep building settlers up to this many cities
    "city_distance": (3, 3, 5, 1),          # minimum distance between own cities
    "settlers_at_once": (4, 1, 8, 1),
    "guards": (1, 1, 3, 1),                 # guards per city from the start
    "second_guard_turn": (90, 30, 250, 20),
    "third_guard_turn": (220, 80, 400, 30),
    "gold_reserve": (40, 10, 200, 15),      # never spend below this when buying
    "poor_below": (15, 0, 60, 8),           # below this and losing money: produce coinage
    "workers_per_city": (0.6, 0.2, 1.5, 0.15),
    "tax_start": (40, 20, 60, 10),
    "wonders_from": (100, 40, 300, 25),     # the best city builds wonders from this turn on
}


def defaults():
    return {k: v[0] for k, v in PARAMS.items()}


def clamp(name, value):
    start, low, high, _ = PARAMS[name]
    value = min(high, max(low, value))
    return int(round(value)) if isinstance(start, int) else round(value, 2)


def load(path=MEMORY):
    try:
        memory = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        memory = {"best": defaults(), "fitness": None, "games": []}
    memory["best"] = {**defaults(), **{k: v for k, v in memory["best"].items() if k in PARAMS}}
    return memory


def save(memory, path=MEMORY):
    memory["games"] = memory["games"][-200:]
    Path(path).write_text(json.dumps(memory, indent=1, ensure_ascii=False) + "\n", "utf-8")


def review(stats):
    """Compare our nation with the AI nations, using the recorded statistics of one game."""
    keys, rounds, events = stats["werte"], stats["runden"], stats["ereignisse"]
    turns = sorted(map(int, rounds))
    me = next(p for p, s in stats["spieler"].items() if s["mensch"])
    rivals = [p for p, s in stats["spieler"].items() if p != me and not s["fremd"] and p in rounds[str(turns[0])]]

    def value(turn, player, key):
        row = rounds[str(turn)].get(player)
        return row[keys.index(key)] if row else 0

    def rival_mean(turn, key):
        return sum(value(turn, p, key) for p in rivals) / max(1, len(rivals))

    last = turns[-1]
    early = min(turns, key=lambda t: abs(t - 50))
    alive = [t for t in turns if value(t, me, "lebt")]
    settled = [t for t in alive if t > 40]
    return {
        "turn": last,
        "alive": alive[-1:] == [last],
        "fitness": round(value(last, me, "punkte") / max(1, rival_mean(last, "punkte")), 3),
        "score": value(last, me, "punkte"), "rival_score": round(rival_mean(last, "punkte"), 1),
        "cities_50": value(early, me, "staedte"), "rival_cities_50": round(rival_mean(early, "staedte"), 1),
        "cities": value(last, me, "staedte"), "rival_cities": round(rival_mean(last, "staedte"), 1),
        "techs": value(last, me, "technik"), "rival_techs": round(rival_mean(last, "technik"), 1),
        "units": value(last, me, "einheiten"), "gold": value(last, me, "gold"),
        "poor_share": round(sum(value(t, me, "gold") < 15 for t in settled) / max(1, len(settled)), 2),
        "unrest_share": round(sum(value(t, me, "unruhig") > 0 for t in settled) / max(1, len(settled)), 2),
        "cities_lost": sum(e[1] in "CD" and (e[4] if e[1] == "C" else e[2]) == me for e in events),
    }


def lessons(r, params):
    """Turn the mistakes of a game into parameter changes. Returns [(reason, name, direction)]."""
    out = []
    if r["cities_50"] < r["rival_cities_50"] * 0.8:
        out.append(("expanded too slowly", "settlers_at_once", 1))
        out.append(("expanded too slowly", "second_guard_turn", 1))
    if r["cities"] >= params["city_target"] - 1 or r["cities"] < r["rival_cities"] * 0.8:
        out.append(("too few cities at the end", "city_target", 1))
        out.append(("too few cities at the end", "city_distance", -1))
    if r["poor_share"] > 0.15:
        out.append(("often out of money", "gold_reserve", 1))
        out.append(("often out of money", "tax_start", 1))
        out.append(("often out of money", "workers_per_city", -1))
    elif r["gold"] > 300:
        out.append(("hoarded gold", "gold_reserve", -1))
    if r["cities_lost"]:
        out.append(("lost cities", "second_guard_turn", -1))
        out.append(("lost cities", "third_guard_turn", -1))
    elif r["units"] > 4 * max(1, r["cities"]):
        out.append(("too many units for the empire", "third_guard_turn", 1))
    if r["techs"] < r["rival_techs"] * 0.8 and r["poor_share"] <= 0.15:
        out.append(("fell behind in research", "tax_start", -1))
    return out


def adjust(params, changes):
    new = dict(params)
    for _, name, direction in changes:
        new[name] = clamp(name, new[name] + direction * PARAMS[name][3])
    return new


def mutate(params, rng, count=2):
    return adjust(params, [("trying something new", n, rng.choice((-1, 1))) for n in rng.sample(sorted(PARAMS), count)])
