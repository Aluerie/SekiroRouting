"""Estimate how long a Sekiro boss fight takes from HP, posture, posture recovery, time of day and Attack Power.

All numbers are for NG+0, charmless, with the Demon Bell.
"""

import csv
import math
import statistics
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
TIMES = ["morning", "noon", "evening", "night"]

# Player damage at Attack Power 1.
R1_HP, R1_POSTURE, R1_GUARDED_POSTURE, DEFLECT_POSTURE = 80, 30, 21, 15
CARP = 1.25  # Ascending Carp for deflects, Descending Carp for the counterattack after one
CONFETTI = 0.25  # bonus magic damage
# Groups with an apparition barrier (SpEffect category 1002), which Confetti removes. The underwater Headless have none.
APPARITIONS = {"headless", "shichimen", "orin"}

# Guessed fight rhythm, repeated until the bar breaks. Measured times replace the guess with a per-boss pace.
CYCLE = 4.0  # seconds
DEFLECTS, HITS, GUARDED = 2, 1, 1  # per cycle; the clean hit is the counterattack
REGEN_TIME = 1.5  # seconds per cycle in which the boss recovers posture
DEATHBLOW = 5.0  # seconds per deathblow, where no damage is dealt
MAX_CYCLES = 1000


def read(name):
    """Load a CSV file from the data folder as a list of dicts."""
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


ROSTER = {r["key"]: r for r in read("roster.csv")}
NPCS = {r["npc"]: r for r in read("bosses.csv")}
SCALING = {(int(r["area"]), int(r["step"])): float(r["charmless"]) for r in read("scaling.csv")}
AP = {int(r["ap"]): float(r["multiplier"]) for r in read("attack_power.csv")}


def scaling(area, time):
    """Return the HP, posture and recovery multiplier. The bell moves the time of day one step forward.

    Areas without separate times of day only have a normal row and a bell row, and the bell row starts at night.
    """
    return SCALING.get((area, TIMES.index(time) + 1), SCALING[area, 0])


def bars(key, time):
    """Return one dict of scaled stats per health bar."""
    result = []
    for part in filter(None, ROSTER[key]["npcs"].split("+")):
        part, _, area = part.partition("@")
        npc_id, _, count = part.partition("x")
        npc = NPCS[npc_id]
        mult = scaling(int(area or npc["area"]), time) * float(npc["charmless"])
        bar = {k: float(npc[k]) * mult for k in ("hp", "posture", "regen")}
        bar |= {k: float(npc[k]) for k in ("slash_hp", "magic_hp", "slash_posture")}
        bar["steps"] = [tuple(map(float, s.split(":"))) for s in npc["regen_steps"].split(";") if s]
        result += [bar] * int(count or npc["bars"])
    return result


def r1_to_kill(key, time, ap):
    """Return how many clean R1 hits empty the first health bar, ignoring posture and confetti."""
    bar = bars(key, time)[0]
    return math.ceil(bar["hp"] / (R1_HP * AP[ap] * bar["slash_hp"]))


def fight_bar(bar, ap, pace, confetti, carps):
    """Simulate one health bar. Return (seconds, "HP" or "posture")."""
    power, carp = AP[ap], CARP if carps else 1
    hit_hp = R1_HP * power * (bar["slash_hp"] + (CONFETTI * bar["magic_hp"] if confetti else 0))
    posture_per_cycle = power * (
        DEFLECTS * DEFLECT_POSTURE * carp
        + bar["slash_posture"] * (HITS * R1_POSTURE * carp + GUARDED * R1_GUARDED_POSTURE)
    )
    hp, posture = bar["hp"], 0.0
    for cycle in range(1, MAX_CYCLES):
        hp -= HITS * hit_hp
        posture += posture_per_cycle
        if hp <= 0 or posture >= bar["posture"]:
            return cycle * CYCLE * pace, "HP" if hp <= 0 else "posture"
        rate = bar["regen"]
        for threshold, factor in bar["steps"]:
            if 100 * hp / bar["hp"] <= threshold:
                rate *= factor
        posture = max(0.0, posture - rate * REGEN_TIME * pace)
    raise ValueError("The boss never dies with this rhythm")


def fight(key, time, ap, pace=1.0, carps=True):
    """Return (seconds, how each bar ends). Gimmick fights have no model and return zero seconds."""
    confetti = ROSTER[key]["group"] in APPARITIONS
    results = [fight_bar(b, ap, pace, confetti, carps) for b in bars(key, time)]
    return sum(s + DEATHBLOW for s, _ in results), [how for _, how in results]


@lru_cache
def paces(sword):
    """Fit a pace for every measured boss, so that the model reproduces the measured time.

    A time counts with the carps it was played with: a run with skills had them. Times played under the given
    sword rule ("only" or "based") are used when a boss has any, otherwise those under the other rule.
    """
    fitted = {}
    for row in read("measured.csv"):
        if not ROSTER[row["boss"]]["npcs"]:
            continue
        low, high = 0.02, 10.0
        for _ in range(40):
            mid = (low + high) / 2
            carps = row["skills"] == "1"
            if fight(row["boss"], row["time_of_day"], int(row["ap"]), mid, carps)[0] < float(row["seconds"]):
                low = mid
            else:
                high = mid
        fitted.setdefault(row["boss"], {}).setdefault(row["sword"] == sword, []).append(low)
    # True sorts last: the boss's times under the same rule win when there are any
    return {boss: statistics.median(groups[max(groups)]) for boss, groups in fitted.items()}


def seconds(key, time, ap, carps, sword):
    """Return the estimated fight time, using the measured pace when there is one."""
    return fight(key, time, ap, paces(sword).get(key, 1.0), carps)[0]
