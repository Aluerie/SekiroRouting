"""Read boss stats and time-of-day scaling from Sekiro's params, and where bosses stand from its maps, into CSVs.

Game and Smithbox paths are set in gamedata/paths.py of SekiroBossAI, installed by `uv run --group extract`.
"""

import csv
import re
import sys
from pathlib import Path

from gamedata.msb import maps, position
from gamedata.params import param

DATA = Path(__file__).parent / "data"


def write(name, header, lines):
    """Write one CSV file into the data folder."""
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([header, *lines])
    print(f"{name}: {len(lines)} rows")


def npc_id(entry):
    """The leading NpcParam id of a roster entry like 51000000x2."""
    m = re.match(r"\d+", entry)
    if not m:
        sys.exit(f"roster.csv: {entry!r} does not start with an NpcParam id")
    return m[0]


def main():
    """Extract everything the routing model needs."""
    npcs = param("NpcParam")
    effects = param("SpEffectParam")

    with open(DATA / "roster.csv", encoding="utf-8") as f:
        roster = list(csv.DictReader(f))
    # Entries look like 51000000, 51000000x2 or 50601010@7120: the NpcParam id comes first.
    ids = {int(npc_id(n)) for r in roster if r["npcs"] for n in r["npcs"].split("+")}
    bosses = []
    for i in sorted(ids):
        n = npcs[i]
        # Each boss carries three effects that slow posture recovery below an HP threshold. They multiply together.
        steps = [effects[v] for k, v in n.items() if k.startswith("spEffectID") and 300580 <= v <= 300607]
        steps.sort(key=lambda e: -e["conditionHp"])
        bosses.append(
            [
                i,
                n["hp"],
                n["stamina"],
                n["staminaRecoverBaseVel"],
                n["ninsatuNum"],
                n["growthDopingSpEffectID"],
                f"{effects[n['HardModeSpEffectID']]['maxHpRate']:g}",
                f"{n['slashDamageCutRate']:g}",
                f"{n['magicDamageCutRate']:g}",
                f"{n['slashStaminaDmgRate']:g}",
                ";".join(f"{e['conditionHp']:g}:{e['staminaRecoverSpeedRate']:.3f}" for e in steps),
            ]
        )
    header = "npc,hp,posture,regen,bars,area,charmless,slash_hp,magic_hp,slash_posture,regen_steps"
    write("bosses.csv", header.split(","), bosses)

    scaling = [
        [area, step, f"{effects[area + step]['maxHpRate']:g}", f"{effects[area + 700 + step]['maxHpRate']:g}"]
        for area in range(7000, 7180, 10)
        for step in range(5)
        if area + step in effects and area + 700 + step in effects
    ]
    write("scaling.csv", ["area", "step", "charm", "charmless"], scaling)
    power = [[ap, f"{effects[160000 + ap]['physicsAttackRate']:g}"] for ap in range(1, 22)]
    write("attack_power.csv", ["ap", "multiplier"], power)

    # Where each boss with an entity id in the roster, and each waypoint, stands, for SoulSplitter's position splits.
    with open(DATA / "waypoints.csv", encoding="utf-8") as f:
        waypoints = list(csv.DictReader(f))
    spots = []
    for r in roster + waypoints:
        if r["entity"]:
            spot = next(filter(None, (position(m, int(r["entity"])) for m in maps())), None)
            if spot is None:
                sys.exit(f"entity {r['entity']} of {r['key']} is in no map")
            spots.append([r["key"], *(f"{v:.2f}" for v in spot)])
    write("positions.csv", ["key", "x", "y", "z"], spots)


if __name__ == "__main__":
    main()
