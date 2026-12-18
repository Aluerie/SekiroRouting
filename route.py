"""Search for the fastest order of a Sekiro boss run, choosing which version of each repeated boss to fight.

The run's rules pick the bosses (All Memories, All Unique Bosses or All Bosses), the ending (normal or Shura),
Attack Power (normal levelling or UDB), skills and the sword rule. Counts fights and travel. Pickups, dialogues,
skill points and stealth deathblows are not modelled yet.
"""

import base64
import itertools
from dataclasses import dataclass
from functools import cache, cached_property
from pathlib import Path
from xml.sax.saxutils import escape

import click

from model import AP, ROSTER, read, seconds
from model import paces as measured_paces

# Guessed travel times, used until travel.csv has a measured one.
WALK = 30  # along a line of lines.csv without a time, or from an idol to a boss without one in roster.csv
TELEPORT = 15  # the idol, the menu and the loading screen

ICONS = Path(__file__).parent / "icons"
TRAVEL_EMOJI = "🏃"
# LiveSplit stores a split icon as a serialized .NET bitmap:
# this header, the PNG size, a type byte, the PNG and an end byte.
ICON_HEADER = (
    b"\0\1\0\0\0\xff\xff\xff\xff\1\0\0\0\0\0\0\0\x0c\2\0\0\0Q"
    b"System.Drawing, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a"
    b"\5\1\0\0\0\x15System.Drawing.Bitmap\1\0\0\0\4Data\7\2\2\0\0\0\t\3\0\0\0\x0f\3\0\0\0"
)
RULES_VARIABLE = "Rules"  # the LiveSplit custom variable that records the rules of a splits file

BOSS_SETS = {"memories": "All Memories", "unique": "All Unique Bosses", "all": "All Bosses"}
SWORD = {"based": "Sword-Based", "only": "Sword Only"}


def split(text):
    """Turn a "+"-separated roster cell into a set of keys."""
    return frozenset(filter(None, text.split("+")))


MEMORIES = frozenset(k for k, r in ROSTER.items() if r["memory"] == "1")
AFTER = {k: split(r["after"]) for k, r in ROSTER.items()}
GONE = {k: split(r["gone_after"]) for k, r in ROSTER.items()}
GROUP = {k: r["group"] for k, r in ROSTER.items()}
LINES = {(r["from"], r["to"]): float(r["seconds"] or WALK) for r in read("lines.csv")}
ENTRY = {r["place"]: float(r["entry"]) for r in read("places.csv")}
BEFORE = {k: frozenset(a for a, b in LINES if b == k) for k in ROSTER}  # bosses whose line leads to this one
SPOTS = {r["key"]: (r["x"], r["y"], r["z"]) for r in read("positions.csv")}  # where each boss stands, from extract.py
BOX = 8  # metres: a position split fires within this distance of the boss on every axis
# A spot or a flag to reach before a boss, because the way there passes the boss before the fight: {boss: row}.
# Its box column sets the size of the boss's position box after it, which the waypoint keeps from firing too early.
WAYPOINTS = {r["boss"]: r for r in read("waypoints.csv")}


@dataclass(frozen=True)
class Rules:
    """The category and restrictions of a run. NG+0, charmless, with the Demon Bell and no hit in every case."""

    bosses: str = "unique"  # a key of BOSS_SETS
    ending: str = "normal"  # "normal" or "shura"
    udb: bool = False  # Attack Power stays at 1: no memory is spent
    skills: bool = True  # skills such as the carps and Mikiri are allowed
    sword: str = "based"  # "based": Gachiin and Bloodsmoke allowed for stealth; "only": no tools at all

    def category(self):
        """Return the category, such as "All Bosses Shura"."""
        return BOSS_SETS[self.bosses] + (" Shura" if self.ending == "shura" else "")

    def restrictions(self):
        """Return the restrictions, such as "Sword Only, No Skills, UDB, No Hit"."""
        parts = [SWORD[self.sword], *([] if self.skills else ["No Skills"]), "UDB" if self.udb else "NKC + DB"]
        return ", ".join([*parts, "No Hit"])

    def text(self):
        """Return the category and restrictions on one line, as stored in splits files."""
        return f"{self.category()}; {self.restrictions()}"

    @classmethod
    def parse(cls, text):
        """Read the rules back from text().

        Splits files from before the rules were recorded have no text: they were All Unique Bosses, Sword-Based.
        """
        if not text:
            return cls()
        category, _, restrictions = text.partition("; ")
        shura = category.endswith(" Shura")
        name = category.removesuffix(" Shura")
        bosses = next((k for k, v in BOSS_SETS.items() if v == name), None)
        parts = set(restrictions.split(", "))
        sword = next((k for k, v in SWORD.items() if v in parts), None)
        if bosses is None or sword is None:
            raise ValueError(f"Unknown rules: {text!r}")
        ending = "shura" if shura else "normal"
        return cls(bosses, ending, "UDB" in parts, "No Skills" not in parts, sword)


class Plan:
    """Which bosses a run allows, needs and lets you choose from, and what each fight and trip costs."""

    def __init__(self, rules):
        self.rules = rules
        self.allowed = self._allowed()
        # Choosing Shura ends the game, so its bosses come last.
        self.finale = frozenset(k for k in self.allowed if ROSTER[k]["ending"] == "shura")
        self.required = self._required()
        # Groups without a required member leave a choice.
        groups = {GROUP[k] for k in self.allowed} - {GROUP[k] for k in self.required}
        choices = groups if rules.bosses == "unique" else set()
        self.choices = {g: [k for k in self.allowed if GROUP[k] == g] for g in choices}
        self.targets = len(self.required) + len(self.choices)
        self._cost = cache(self._fight)

    def _allowed(self):
        """Bosses of this ending: not those of the other ending, nor any that need one of them first."""
        allowed = {k for k, r in ROSTER.items() if r["ending"] in ("", self.rules.ending)}
        while dropped := {k for k in allowed if not AFTER[k] <= allowed}:
            allowed -= dropped
        return frozenset(allowed)

    def _required(self):
        """Every boss of the boss set, and every boss that blocks the way to one."""
        if self.rules.bosses == "all":
            return self.allowed
        result, queue = set(), list((MEMORIES & self.allowed) | self.finale)
        while queue:
            key = queue.pop()
            if key not in result:
                result.add(key)
                queue += AFTER[key]
        return frozenset(result)

    def role(self, key):
        """Return what a boss is to this run: memory, road-block, finale, choice, not needed or not reachable."""
        if key not in self.allowed:
            return "not reachable"
        if key in self.finale:
            return "finale"
        if key in self.required:
            return "memory" if key in MEMORIES else "road-block" if self.rules.bosses != "all" else "boss"
        return "choice" if GROUP[key] in self.choices else "not needed"

    def attack_power(self, done):
        """Return Attack Power after the given bosses: every memory is spent right away, unless the run is UDB."""
        return 1 if self.rules.udb else min(1 + len(done & MEMORIES), max(AP))

    def _fight(self, key, time, ap):
        return seconds(key, time, ap, self.rules.skills, self.rules.sword)

    def cost(self, key, done):
        """Return the fight time of a boss at this point of the run."""
        return self._cost(key, time_of_day(key, done), self.attack_power(done))

    @cached_property
    def paces(self):
        """Return {boss: pace} for the bosses with a measured time."""
        return measured_paces(self.rules.sword)

    def travel(self, origin, key, done):
        """Return (seconds, True if measured) for the trip from the previous boss."""
        first_visit = ROSTER[key]["place"] not in {ROSTER[k]["place"] for k in done}
        return travel(origin, key, self.rules.sword, first_visit, BEFORE[key] & done)

    def options(self, done, forced=()):
        """Return the bosses that can and need to be fought next."""
        groups = {GROUP[k] for k in done}
        targets_done = (self.required - self.finale) <= done and all(g in groups for g in self.choices)
        return [
            k
            for k in self.allowed
            if k not in done
            and (k in self.required or (GROUP[k] in self.choices and GROUP[k] not in groups))
            and AFTER[k] <= done
            and not (GONE[k] and GONE[k] <= done)
            and (k not in self.finale or targets_done)
            and not any(b == k and a not in done for a, b in forced)
        ]

    def dead(self, done):
        """Return True when a boss the run still needs is gone for good."""
        for key in self.required - done:
            if GONE[key] and GONE[key] <= done:
                return True
        groups = {GROUP[k] for k in done}
        return any(
            g not in groups and all(GONE[k] and GONE[k] <= done for k in members) for g, members in self.choices.items()
        )

    def search(self, forced=(), width=200):
        """Return (seconds, order), or None without a legal route.

        Beam search: after every fight it keeps the fastest partial routes for each set of dead memory bosses.
        Routes that can no longer finish are dropped. A higher width checks more routes and takes longer.
        """
        beam = [(0.0, (), frozenset())]
        for _ in range(self.targets):
            found = {}
            for spent, order, done in beam:
                last = order[-1] if order else "start"
                for key in self.options(done, forced):
                    now = done | {key}
                    if self.dead(now):
                        continue
                    time = spent + self.travel(last, key, done)[0] + self.cost(key, done)
                    if (now, key) not in found or time < found[now, key][0]:
                        found[now, key] = (time, (*order, key), now)
            buckets = {}
            for state in sorted(found.values(), key=lambda s: s[0]):
                bucket = buckets.setdefault(state[2] & MEMORIES, [])
                if len(bucket) < width:
                    bucket.append(state)
            beam = [state for bucket in buckets.values() for state in bucket]
        return min(beam)[:2] if beam else None


def time_of_day(key, done):
    """Return the time of day a boss is fought at after the given bosses.

    Entering Fountainhead turns the day to night, so the True Monk is already a night fight.
    """
    if key == "true_monk" or "true_monk" in done:
        return "night"
    progress = len(done & {"genichiro", "fake_monk", "ape", "monkeys"})
    return "evening" if progress >= 3 else "noon" if progress else "morning"


@cache
def measured_travel():
    """Return {(from, to, sword rule): seconds} for every measured trip."""
    return {(r["from"], r["to"], r["sword"]): float(r["seconds"]) for r in read("travel.csv")}


@cache
def travel(origin, key, sword, first_visit, reached=frozenset()):
    """Return (seconds, True if measured) for the trip from the previous boss.

    A measured trip comes first, from the same sword rule if there is one. Otherwise a trip along a line is a walk,
    and any other trip is a teleport. A boss with an idol time in the roster is reached from its own idol. Without
    one, the teleport goes to a dead boss whose line leads to it (reached) and walks on, because the idols further
    along are not lit yet. The first trip into a place, walked or teleported, also runs through it, for its entry
    time.
    """
    trips = measured_travel()
    for rule in (sword, *(r for r in SWORD if r != sword)):
        if (origin, key, rule) in trips:
            return trips[origin, key, rule], True
    entry = ENTRY[ROSTER[key]["place"]] if first_visit else 0
    if (origin, key) in LINES:
        return LINES[origin, key] + entry, False
    row = ROSTER[key]
    if not row["idol"] and reached:
        return min(TELEPORT + float(ROSTER[a]["idol"] or WALK) + LINES[a, key] for a in reached), False
    return TELEPORT + float(row["idol"] or WALK) + entry, False


def read_route(path):
    """Return the boss keys of a route file: one boss per line, by key, name or LiveSplit label.

    Blank lines and anything after a # are ignored.
    """
    names = {}
    # Labels first, so that a key or full name wins: "Emma" is the Shura Emma's name and the Reflection Emma's label.
    for field in ("label", "name", "key"):
        for key, row in ROSTER.items():
            names[(key if field == "key" else row[field]).casefold()] = key
    order = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        text = line.split("#", 1)[0].strip()
        if not text:
            continue
        if text.casefold() not in names:
            raise click.ClickException(f"{path}:{number}: unknown boss {text!r}. See --rules for the keys.")
        order.append(names[text.casefold()])
    return tuple(order)


def total_time(plan, order):
    """Return the estimated seconds of a route, travel and fights."""
    last, total = "start", 0.0
    for key, done in steps(order):
        total += plan.travel(last, key, done)[0] + plan.cost(key, done)
        last = key
    return total


def steps(order):
    """Return [(boss, bosses already dead)] for a route."""
    return [(key, frozenset(order[:i])) for i, key in enumerate(order)]


def rules_table(plan):
    """Return a Markdown table with what every boss needs, what it blocks and when it disappears."""
    lines = ["| Boss | Role | Needs | Blocks | Disappears after |", "|---|---|---|---|---|"]
    for key, row in ROSTER.items():
        blocks = [k for k in ROSTER if key in AFTER[k]]
        role = plan.role(key)
        gone = "road-block" if role == "road-block" and blocks else " + ".join(sorted(GONE[key])) or "never"
        needs = " + ".join(sorted(AFTER[key])) or "-"
        lines.append(f"| {row['name']} (`{key}`) | {role} | {needs} | {', '.join(blocks) or '-'} | {gone} |")
    return "\n".join(lines)


def start_trigger(key, since_teleport, size=BOX):
    """Return (SoulSplitter trigger, description suffix) for the split that starts a fight.

    A start flag of "box", no start flag, or a shared miniboss flag that a boss since the last teleport has already
    set (the game only clears it on a teleport) is replaced by a box of size metres around where the boss stands.
    Without a position the split is manual. SoulSplitter waits at a manual split until you split, and the kill split
    after it waits too.
    """
    flag = ROSTER[key]["start_flag"]
    if flag and flag != "box" and flag not in since_teleport:
        return flag_trigger(flag), ""
    if key in SPOTS:
        return position_trigger(*SPOTS[key], size), " (position)"
    manual = (
        '<TimingType p10:nil="true" xmlns:p10="http://www.w3.org/2001/XMLSchema-instance" />'
        "<SplitType>Manual</SplitType>"
    )
    return manual, " (manual)"


def position_trigger(x, y, z, size=BOX, timing="Immediate"):
    """Return a SoulSplitter trigger that splits when the player enters the box of size metres around a spot.

    timing is Immediate, OnLoading or OnBlackscreen (wait for the next loading or black screen after that).
    """
    return (
        f"<TimingType>{timing}</TimingType><SplitType>Position</SplitType>"
        f"<PositionViewModel><Position><X>{x}</X><Y>{y}</Y><Z>{z}</Z></Position>"
        f"<Size>{size}</Size></PositionViewModel>"
    )


def flag_trigger(flag):
    """Return a SoulSplitter trigger that splits when an event flag turns on."""
    return f"<TimingType>Immediate</TimingType><SplitType>Flag</SplitType><FlagModel><Flag>{flag}</Flag></FlagModel>"


def soulsplitter(order):
    """Return SoulSplitter v2 settings that split at the start and the end of every fight.

    SoulSplitter v2 only watches the current split, so a split that never fires holds back every later one.
    """
    splits = ""
    since_teleport = set()
    for previous, key in zip(("start", *order[:-1]), order, strict=True):
        if (previous, key) not in LINES:
            since_teleport = set()
        size = BOX
        if key in WAYPOINTS:
            w = WAYPOINTS[key]
            if w["flag"]:
                trigger = flag_trigger(w["flag"])
            else:
                trigger = position_trigger(w["x"], w["y"], w["z"], w["size"], w["timing"])
            splits += f"<Split><Game>Sekiro</Game>{trigger}<Description>via: {w['key']}</Description></Split>\n"
            size = w["box"] or BOX
        trigger, note = start_trigger(key, since_teleport, size)
        splits += f"<Split><Game>Sekiro</Game>{trigger}<Description>start: {key}{note}</Description></Split>\n"
        trigger = flag_trigger(ROSTER[key]["kill_flag"])
        splits += f"<Split><Game>Sekiro</Game>{trigger}<Description>kill: {key}</Description></Split>\n"
        since_teleport.add(ROSTER[key]["start_flag"])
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
    path = icon_path(emoji)
    if not path.exists():
        raise click.ClickException(f"No icon for {emoji}: run `uv run icons.py` first.")
    png = path.read_bytes()
    data = ICON_HEADER + len(png).to_bytes(4, "little") + b"\2" + png + b"\x0b"
    return f"<Icon><![CDATA[{base64.b64encode(data).decode()}]]></Icon>"


def segment_kinds(key):
    """Return the kinds of segment a boss gets: a waypoint ("via") if it has one, travel ("go") and fight ("kill")."""
    return ("via", "go", "kill") if key in WAYPOINTS else ("go", "kill")


def segment_emoji(kind, key):
    """Return the icon emoji of a waypoint ("via"), travel ("go") or fight ("kill") segment."""
    if kind == "via":
        return WAYPOINTS[key]["emoji"]
    return ROSTER[key]["emoji"] if kind == "kill" else TRAVEL_EMOJI


def segment_name(kind, key):
    """Return the name of a waypoint ("via"), travel ("go") or fight ("kill") segment.

    LiveSplit's subsplit syntax puts them in one group: "-" starts a subsplit and "{group}" names the group it ends.
    """
    if kind == "via":
        return f"-{WAYPOINTS[key]['label']}"
    label = ROSTER[key]["label"]
    return f"-To {label}" if kind == "go" else f"{{{label}}} Fight"


def livesplit(order, rules):
    """Return a LiveSplit file with a travel segment and a fight segment per boss, split by SoulSplitter v2.

    A boss with a waypoint gets a segment for the way to it first.

    The rules are kept in a custom variable. The category stays empty, because LiveSplit 1.8.37 can freeze at
    startup while it looks one up on speedrun.com.
    """
    segments = "".join(
        f"<Segment><Name>{escape(segment_name(kind, key))}</Name>"
        f"{icon(segment_emoji(kind, key))}"
        '<SplitTimes><SplitTime name="Personal Best" /></SplitTimes>'
        "<BestSegmentTime /><SegmentHistory /></Segment>\n"
        for key in order
        for kind in segment_kinds(key)
    )
    variables = (
        f'<CustomVariables><Variable name="{RULES_VARIABLE}">{escape(rules.text())}</Variable></CustomVariables>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<Run version="1.7.0"><GameIcon />'
        "<GameName>Sekiro: Shadows Die Twice</GameName><CategoryName></CategoryName>"
        '<LayoutPath></LayoutPath><Metadata><Run id="" /><Platform usesEmulator="False"></Platform><Region></Region>'
        f"<Variables />{variables}</Metadata>"
        "<Offset>00:00:00</Offset><AttemptCount>0</AttemptCount><AttemptHistory />\n"
        f"<Segments>\n{segments}</Segments>\n"
        f"<AutoSplitterSettings>{soulsplitter(order)}</AutoSplitterSettings></Run>\n"
    )


def compare(base, width):
    """Print the estimated time of every category, ending, levelling and skills choice under base's sword rule."""
    print(f"{'Category':28} {'Levelling':10} {'Skills':7} {'Fights':>6} {'Total':>9}")
    for bosses, ending, udb, skills in itertools.product(BOSS_SETS, ("normal", "shura"), (False, True), (True, False)):
        rules = Rules(bosses, ending, udb, skills, base.sword)
        result = Plan(rules).search(width=width)
        total = f"{result[0] / 60:5.1f} min" if result else "no route"
        fights = len(result[1]) if result else 0
        print(
            f"{rules.category():28} {'UDB' if udb else 'normal':10} {'yes' if skills else 'no':7} {fights:6} {total:>9}"
        )
    print(f"\nAll {SWORD[base.sword]}. Sword Only and Sword-Based only differ once times are recorded under both.")


@click.command(help=__doc__)
@click.option("--bosses", type=click.Choice(list(BOSS_SETS)), default="unique", show_default=True, help="Which bosses.")
@click.option("--shura", is_flag=True, help="Take the Shura ending.")
@click.option("--udb", is_flag=True, help="Keep Attack Power at 1.")
@click.option("--no-skills", is_flag=True, help="No skills, so no carps.")
@click.option("--sword-only", is_flag=True, help="No Gachiin or Bloodsmoke either.")
@click.option(
    "--route",
    "route_file",
    type=click.Path(exists=True, dir_okay=False),
    help="Take the order from this file, one boss per line, instead of searching.",
)
@click.option("--before", nargs=2, multiple=True, metavar="A B", help="Force A before B. Repeat for more.")
@click.option("--width", default=200, show_default=True, help="Search width.")
@click.option("--flags", is_flag=True, help="Show the autosplitter flags of every boss.")
@click.option("--lss", type=click.Path(dir_okay=False), help="Write LiveSplit splits for the route to this file.")
@click.option("--rules", "rules_only", is_flag=True, help="Only print what every boss needs and blocks.")
@click.option("--compare", "compare_only", is_flag=True, help="Only print the time of every category and option.")
def main(bosses, shura, udb, no_skills, sword_only, route_file, before, width, flags, lss, rules_only, compare_only):
    """Print the best route and optionally write LiveSplit splits for it."""
    rules = Rules(bosses, "shura" if shura else "normal", udb, not no_skills, "only" if sword_only else "based")
    plan = Plan(rules)
    if rules_only:
        print(rules_table(plan))
        return
    if compare_only:
        compare(rules, width)
        return
    if route_file:
        order = read_route(route_file)
        total = total_time(plan, order)
    else:
        for key in (k for pair in before for k in pair):
            if key not in ROSTER:
                message = f"unknown boss {key}. Choose from: {', '.join(ROSTER)}"
                raise click.BadParameter(message, param_hint="--before")
        result = plan.search(before, width)
        if result is None:
            raise click.ClickException("No legal route with these constraints.")
        total, order = result
    print(f"{rules.category()}: {rules.restrictions()}\n")
    print("time     AP    go  fight  boss   (* = real time, the rest are guesses)")
    last = "start"
    for key, done in steps(order):
        go, real_go = plan.travel(last, key, done)
        fight = f"{plan.cost(key, done):4.0f}{'*' if key in plan.paces else ' '}" if ROSTER[key]["npcs"] else "  -- "
        line = f"{time_of_day(key, done):8} {plan.attack_power(done):<3} {go:4.0f}{'*' if real_go else ' '} {fight}  "
        line += ROSTER[key]["name"]
        if flags:
            via = f"via {WAYPOINTS[key]['key']}, " if key in WAYPOINTS else ""
            line += f"  [{via}start {ROSTER[key]['start_flag'] or 'manual'}, kill {ROSTER[key]['kill_flag']}]"
        print(line)
        last = key
    print(f"\nTotal: {total / 60:.1f} min. Bosses with a real fight time: {len(plan.paces)}.")
    if lss:
        try:
            with open(lss, "x", newline="\n", encoding="utf-8") as f:
                f.write(livesplit(order, rules))
        except FileExistsError:
            message = f"{lss} already exists and may hold recorded times. Choose another name."
            raise click.ClickException(message) from None


if __name__ == "__main__":
    main()
