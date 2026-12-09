"""Collect fight and travel times from a LiveSplit file written by route.py, with a travel and a fight segment per boss.

Unfinished attempts count too. A skipped or misfired travel split is left out, and so is the fight after it,
because its time then includes the travel.
Fights go to data/measured.csv and travel times to data/travel.csv, replacing both.
"""

import argparse
import csv
import statistics
import xml.etree.ElementTree as ET

from model import DATA, ROSTER
from route import attack_power, segment_name, time_of_day

MISFIRE = 2.0  # seconds: a shorter travel segment was split by a flag left over from the previous fight


def to_seconds(text):
    """Convert a LiveSplit time such as 00:01:02.5 to seconds."""
    hours, minutes, secs = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(secs)


def collect(root, clock):
    """Return (fight rows, travel rows) with the median time of every segment that has samples."""
    names = {segment_name(kind, key): (kind, key) for key in ROSTER for kind in ("go", "kill")}
    fights, travel = [], []
    skipped, previous, done = set(), "start", frozenset()
    for segment in root.iter("Segment"):
        name = segment.findtext("Name").strip()
        if name not in names:
            raise SystemExit(f"Unknown segment name: {name}")
        kind, key = names[name]
        samples, now_skipped = [], set()
        for time in segment.iterfind("SegmentHistory/Time"):
            value = time.findtext(clock)
            if value is None or (kind == "go" and to_seconds(value) < MISFIRE):
                now_skipped.add(time.get("id"))
            elif time.get("id") not in skipped:  # after a skipped split the time covers two segments
                samples.append(to_seconds(value))
        skipped = now_skipped
        if samples:
            median = f"{statistics.median(samples):.1f}"
            if kind == "kill":
                fights.append([key, attack_power(done), time_of_day(key, done), median])
            else:
                travel.append([previous, key, median, len(samples)])
        if kind == "kill":
            previous = key
            done |= {key}
    return fights, travel


def main():
    """Read the splits and write median times."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lss")
    parser.add_argument("--clock", choices=["RealTime", "GameTime"], default="RealTime")
    args = parser.parse_args()
    fights, travel = collect(ET.parse(args.lss).getroot(), args.clock)
    for name, header, lines in (
        ("measured.csv", ["boss", "ap", "time_of_day", "seconds"], fights),
        ("travel.csv", ["from", "to", "seconds", "samples"], travel),
    ):
        with open(DATA / name, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows([header, *lines])
        print(f"{name}: {len(lines)} rows")


if __name__ == "__main__":
    main()
