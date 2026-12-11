"""Collect fight and travel times from LiveSplit files written by route.py, with a travel and a fight segment per boss.

Each file's rules come from its "Rules" custom variable, and every time is recorded with them. Unfinished attempts
count too. A skipped or misfired travel split is left out, and so is the fight after it, because its time then
includes the travel. So are the segments listed in data/excluded.csv, such as a trip with a break in it. A waypoint
segment counts as part of the travel after it. Fights go to data/measured.csv and travel times to data/travel.csv,
replacing both.
"""

import csv
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path

import click

from model import DATA, ROSTER, read
from route import RULES_VARIABLE, Plan, Rules, segment_kinds, segment_name, time_of_day

MISFIRE = 2.0  # seconds: a shorter travel segment was split by a flag left over from the previous fight


def to_seconds(text):
    """Convert a LiveSplit time such as 00:01:02.5 to seconds."""
    hours, minutes, secs = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(secs)


def read_rules(root):
    """Return the Rules a splits file was made for."""
    variable = root.find(f"Metadata/CustomVariables/Variable[@name='{RULES_VARIABLE}']")
    return Rules.parse(variable.text if variable is not None else "")


def collect(root, clock, excluded=frozenset()):
    """Return (fight rows, travel rows) with the median time of every segment that has samples.

    excluded holds (segment name, attempt id) pairs to leave out.
    """
    rules = read_rules(root)
    plan = Plan(rules)
    tags = ["1" if rules.skills else "0", rules.sword]
    names = {segment_name(kind, key): (kind, key) for key in ROSTER for kind in segment_kinds(key)}
    fights, travel = [], []
    skipped, previous, done = set(), "start", frozenset()
    via = {}  # attempt id: seconds of the waypoint segment before this travel
    for segment in root.iter("Segment"):
        name = segment.findtext("Name", "").strip()
        if name not in names:
            raise SystemExit(f"Unknown segment name: {name}")
        kind, key = names[name]
        if kind == "via":
            # A skipped waypoint split needs nothing: the travel time after it covers both.
            for time in segment.iterfind("SegmentHistory/Time"):
                value, attempt = time.findtext(clock), time.get("id")
                if value is not None:
                    via[attempt] = to_seconds(value)
                    if (name, attempt) in excluded:
                        skipped.add(attempt)
            continue
        samples, now_skipped = [], set()
        for time in segment.iterfind("SegmentHistory/Time"):
            value, attempt = time.findtext(clock), time.get("id")
            if value is None or (kind == "go" and to_seconds(value) < MISFIRE):
                now_skipped.add(attempt)
            # After a skipped split the time covers two segments.
            elif attempt not in skipped and (name, attempt) not in excluded:
                samples.append(to_seconds(value) + (via.get(attempt, 0) if kind == "go" else 0))
        skipped, via = now_skipped, {}
        if samples:
            median = f"{statistics.median(samples):.1f}"
            if kind == "kill":
                fights.append([key, plan.attack_power(done), time_of_day(key, done), median, *tags])
            else:
                travel.append([previous, key, median, len(samples), rules.sword])
        if kind == "kill":
            previous = key
            done |= {key}
    return fights, travel


@click.command(help=__doc__)
@click.argument("lss", nargs=-1, required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--clock", type=click.Choice(["RealTime", "GameTime"]), default="RealTime", show_default=True)
def main(lss, clock):
    """Read the splits and write median times."""
    fights, travel = [], []
    excluded = read("excluded.csv")
    for path in lss:
        own = {(r["segment"], r["attempt"]) for r in excluded if r["file"] == Path(path).name}
        more_fights, more_travel = collect(ET.parse(path).getroot(), clock, own)
        fights += more_fights
        travel += more_travel
    for name, header, lines in (
        ("measured.csv", ["boss", "ap", "time_of_day", "seconds", "skills", "sword"], fights),
        ("travel.csv", ["from", "to", "seconds", "samples", "sword"], travel),
    ):
        with open(DATA / name, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows([header, *lines])
        print(f"{name}: {len(lines)} rows")


if __name__ == "__main__":
    main()
