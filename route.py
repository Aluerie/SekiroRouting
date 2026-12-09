"""Search for the fastest All Unique Bosses order, choosing which version of each repeated boss to fight.

Counts fights and travel. Pickups, dialogues, skill points and stealth deathblows are not modelled yet.
"""

import argparse
import base64
import statistics
from functools import cache, lru_cache
from pathlib import Path

from model import AP, ROSTER, paces, read, seconds

# Guessed travel times, used until travel.csv has a measured one.
WALK = 30  # to a boss in the same place
TELEPORT = 13  # idol animations and the loading screen when changing places

ICONS = Path(__file__).parent / "icons"
TRAVEL_EMOJI = "🏃"
# LiveSplit stores a split icon as a serialized .NET bitmap:
# this header, the PNG size, a type byte, the PNG and an end byte.
ICON_HEADER = (
    b"\0\1\0\0\0\xff\xff\xff\xff\1\0\0\0\0\0\0\0\x0c\2\0\0\0Q"
    b"System.Drawing, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a"
    b"\5\1\0\0\0\x15System.Drawing.Bitmap\1\0\0\0\4Data\7\2\2\0\0\0\t\3\0\0\0\x0f\3\0\0\0"
)


def split(text):
    """Turn a "+"-separated roster cell into a set of keys."""
    return frozenset(filter(None, text.split("+")))


MEMORIES = frozenset(k for k, r in ROSTER.items() if r["memory"] == "1")
AFTER = {k: split(r["after"]) for k, r in ROSTER.items()}
GONE = {k: split(r["gone_after"]) for k, r in ROSTER.items()}
GROUP = {k: r["group"] for k, r in ROSTER.items()}


def required():
    """Return every memory boss and every boss that blocks the way to one."""
    result, queue = set(), list(MEMORIES)
    while queue:
        key = queue.pop()
        if key not in result:
            result.add(key)
            queue += AFTER[key]
    return frozenset(result)


REQUIRED = required()
# Groups without a required member leave a choice.
CHOICES = {g: [k for k in ROSTER if GROUP[k] == g] for g in set(GROUP.values()) - {GROUP[k] for k in REQUIRED}}


def time_of_day(key, done):
    """Return the time of day a boss is fought at after the given bosses.

    Entering Fountainhead turns the day to night, so the True Monk is already a night fight.
    """
    if key == "true_monk" or "true_monk" in done:
        return "night"
    progress = len(done & {"genichiro", "fake_monk", "ape", "monkeys"})
    return "evening" if progress >= 3 else "noon" if progress else "morning"


def attack_power(done):
    """Return Attack Power after the given bosses: every memory is spent right away."""
    return min(1 + len(done & MEMORIES), max(AP))


fight_time = lru_cache(maxsize=None)(seconds)


def cost(key, done):
    """Return the fight time of a boss at this point of the run."""
    return fight_time(key, time_of_day(key, done), attack_power(done))


@lru_cache
def measured_travel():
    """Return {(from, to): seconds} for every measured trip."""
    return {(r["from"], r["to"]): float(r["seconds"]) for r in read("travel.csv")}


@cache
def travel(origin, key):
    """Return (seconds, True if measured) for the trip from the previous boss.

    A trip from another place starts with a teleport, so any measured trip from elsewhere is a good estimate.
    """
    trips = measured_travel()
    if (origin, key) in trips:
        return trips[origin, key], True
    place = ROSTER[key]["place"]
    if origin != "start" and ROSTER[origin]["place"] == place:
        return WALK, False
    similar = [t for (a, b), t in trips.items() if b == key and a != "start" and ROSTER[a]["place"] != place]
    return (statistics.median(similar), True) if similar else (WALK + TELEPORT, False)


def options(done, forced):
    """Return the bosses that can and need to be fought next."""
    groups = {GROUP[k] for k in done}
    return [
        k
        for k in ROSTER
        if k not in done
        and (k in REQUIRED or (GROUP[k] in CHOICES and GROUP[k] not in groups))
        and AFTER[k] <= done
        and not (GONE[k] and GONE[k] <= done)
        and not any(b == k and a not in done for a, b in forced)
    ]


def search(forced=(), width=200):
    """Return (seconds, order), or None without a legal route.

    Beam search: after every fight it keeps the fastest partial routes for each set of dead memory bosses.
    A higher width checks more routes and takes longer.
    """
    total = len(REQUIRED) + len(CHOICES)
    beam = [(0.0, (), frozenset())]
    for _ in range(total):
        found = {}
        for spent, order, done in beam:
            last = order[-1] if order else "start"
            for key in options(done, forced):
                now = done | {key}
                time = spent + travel(last, key)[0] + cost(key, done)
                if (now, key) not in found or time < found[now, key][0]:
                    found[now, key] = (time, (*order, key), now)
        buckets = {}
        for state in sorted(found.values(), key=lambda s: s[0]):
            bucket = buckets.setdefault(state[2] & MEMORIES, [])
            if len(bucket) < width:
                bucket.append(state)
        beam = [state for bucket in buckets.values() for state in bucket]
    return min(beam)[:2] if beam else None


def steps(order):
    """Return [(boss, bosses already dead)] for a route."""
    return [(key, frozenset(order[:i])) for i, key in enumerate(order)]


def rules():
    """Return a Markdown table with what every boss needs, what it blocks and when it disappears."""
    lines = ["| Boss | Role | Needs | Blocks | Disappears after |", "|---|---|---|---|---|"]
    for key, row in ROSTER.items():
        blocks = [k for k in ROSTER if key in AFTER[k]]
        if key in MEMORIES:
            role = "memory"
        elif key in REQUIRED:
            role = "road-block"
        else:
            role = "choice" if GROUP[key] in CHOICES else "not needed"  # its group already has a required boss
        gone = "road-block" if key in REQUIRED and blocks else " + ".join(sorted(GONE[key])) or "never"
        needs = " + ".join(sorted(AFTER[key])) or "-"
        lines.append(f"| {row['name']} (`{key}`) | {role} | {needs} | {', '.join(blocks) or '-'} | {gone} |")
    return "\n".join(lines)


def soulsplitter(order):
    """Return SoulSplitter v2 settings that split at the start and the end of every fight.

    Bosses without a known flag get a manual start split, and so do bosses whose shared miniboss start flag
    the previous boss in the same place has already set: the game only clears it on a teleport.
    """
    splits = ""
    for previous, key in zip((None, *order[:-1]), order, strict=True):
        for kind in ("start", "kill"):
            flag = ROSTER[key][f"{kind}_flag"]
            if (
                kind == "start"
                and previous
                and flag == ROSTER[previous]["start_flag"]
                and ROSTER[key]["place"] == ROSTER[previous]["place"]
            ):
                flag = ""
            if flag:
                trigger = (
                    "<TimingType>Immediate</TimingType><SplitType>Flag</SplitType>"
                    f"<FlagModel><Flag>{flag}</Flag></FlagModel>"
                )
            else:
                trigger = (
                    '<TimingType p10:nil="true" xmlns:p10="http://www.w3.org/2001/XMLSchema-instance" />'
                    "<SplitType>Manual</SplitType>"
                )
            splits += f"<Split><Game>Sekiro</Game>{trigger}<Description>{kind}: {key}</Description></Split>\n"
    return (
        "<SoulSplitterSettings><Version>2.0.48</Version><Language>English</Language><DropModType>None</DropModType>"
        "<StartAutomatically>true</StartAutomatically><OverwriteIgtOnStart>false</OverwriteIgtOnStart>"
        "<FlagTrackerViewModel />\n"
        f"<Splits>\n{splits}</Splits></SoulSplitterSettings>"
    )


def icon_path(emoji):
    """Return the path of the PNG for an emoji."""
    return ICONS / ("-".join(f"{ord(c):x}" for c in emoji) + ".png")


def icon(emoji):
    """Return an emoji as a LiveSplit icon element."""
    png = icon_path(emoji).read_bytes()
    data = ICON_HEADER + len(png).to_bytes(4, "little") + b"\2" + png + b"\x0b"
    return f"<Icon><![CDATA[{base64.b64encode(data).decode()}]]></Icon>"


def segment_name(kind, key):
    """Return the name of a travel ("go") or fight ("kill") segment.

    LiveSplit's subsplit syntax puts both in one group: "-" starts a subsplit and "{group}" names the group it ends.
    """
    label = ROSTER[key]["label"]
    return f"-To {label}" if kind == "go" else f"{{{label}}} Fight"


def livesplit(order):
    """Return a LiveSplit file with a travel segment and a fight segment per boss, split by SoulSplitter v2.

    The category stays empty, because LiveSplit 1.8.37 can freeze at startup while it looks one up on speedrun.com.
    """
    segments = "".join(
        f"<Segment><Name>{segment_name(kind, key)}</Name>"
        f"{icon(TRAVEL_EMOJI if kind == 'go' else ROSTER[key]['emoji'])}"
        '<SplitTimes><SplitTime name="Personal Best" /></SplitTimes>'
        "<BestSegmentTime /><SegmentHistory /></Segment>\n"
        for key in order
        for kind in ("go", "kill")
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Run version="1.7.0"><GameIcon />'
        "<GameName>Sekiro: Shadows Die Twice</GameName><CategoryName></CategoryName>"
        '<LayoutPath></LayoutPath><Metadata><Run id="" /><Platform usesEmulator="False"></Platform><Region></Region>'
        "<Variables /><CustomVariables /></Metadata>"
        "<Offset>00:00:00</Offset><AttemptCount>0</AttemptCount><AttemptHistory />\n"
        f"<Segments>\n{segments}</Segments>\n"
        f"<AutoSplitterSettings>{soulsplitter(order)}</AutoSplitterSettings></Run>\n"
    )


def main():
    """Print the best route and optionally write LiveSplit splits for it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", nargs=2, action="append", default=[], metavar=("A", "B"), help="force A before B")
    parser.add_argument("--width", type=int, default=200, help="search width (default: 200)")
    parser.add_argument("--flags", action="store_true", help="show the autosplitter flags of every boss")
    parser.add_argument("--lss", help="write LiveSplit splits for the route to this file")
    parser.add_argument("--rules", action="store_true", help="only print what every boss needs and blocks")
    args = parser.parse_args()
    if args.rules:
        print(rules())
        return
    for key in (k for pair in args.before for k in pair):
        if key not in ROSTER:
            parser.error(f"unknown boss {key}. Choose from: {', '.join(ROSTER)}")
    result = search(args.before, args.width)
    if result is None:
        raise SystemExit("No legal route with these constraints.")
    total, order = result
    print("time     AP    go  fight  boss   (* = real time, the rest are guesses)")
    last = "start"
    for key, done in steps(order):
        go, real_go = travel(last, key)
        fight = f"{cost(key, done):4.0f}{'*' if key in paces() else ' '}" if ROSTER[key]["npcs"] else "  -- "
        line = f"{time_of_day(key, done):8} {attack_power(done):<3} {go:4.0f}{'*' if real_go else ' '} {fight}  "
        line += ROSTER[key]["name"]
        if args.flags:
            line += f"  [start {ROSTER[key]['start_flag'] or 'manual'}, kill {ROSTER[key]['kill_flag']}]"
        print(line)
        last = key
    print(f"\nTotal: {total / 60:.1f} min. Bosses with a real fight time: {len(paces())}.")
    if args.lss:
        try:
            with open(args.lss, "x", newline="\n", encoding="utf-8") as f:
                f.write(livesplit(order))
        except FileExistsError:
            raise SystemExit(f"{args.lss} already exists and may hold recorded times. Choose another name.") from None


if __name__ == "__main__":
    main()
