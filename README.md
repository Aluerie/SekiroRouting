# 🧮 SekiroRouting

Searches for the fastest order of a no-hit boss run in Sekiro, NG+0, charmless, with the Demon Bell. It picks both the order and which version of each repeated boss to fight (which Headless, which Shichimen, and so on).

It also writes LiveSplit splits for the route, with autosplits, and reads the times back to calibrate itself.

Besides the standard library, the scripts only need click for their command lines. `extract.py` also needs the game-file readers of [SekiroBossAI](https://github.com/Aluerie/SekiroBossAI) (see [Reading the game files](#-reading-the-game-files)).

## 📜 Rules of the run

> Boss damage comes from the sword, deflects and Mikiri. Tools are only for stealth, setup and shutting down annoying moves.

Every run allows Confetti only against apparitions, and bans Ako, Yashariku, damage prosthetics and combat arts. The rest is a choice:

| Option | Choices |
|---|---|
| `--bosses` | `memories` (All Memories), `unique` (All Unique Bosses, the default) or `all` (All Bosses) |
| `--shura` | The Shura ending: the run ends with Emma and Isshin Ashina, and loses everything after the castle Owl |
| `--udb` | Attack Power stays at 1, because no memory is spent |
| `--no-skills` | No skills, so no Mikiri and no carps |
| `--sword-only` | No Gachiin, Bloodsmoke, shards or snap seeds either. Without it the run is Sword-Based |

Apparitions are the bosses the game gives an apparition barrier, which Confetti removes: the Headless on land (Ako, Gokan, Gachiin) take 10% damage without it, the Shichimen Warriors 33% and O'Rin 67%. The underwater Headless, Corrupted Monk and Demon of Hatred have no barrier.

Splits written by `route.py` keep their rules in the LiveSplit custom variable `Rules`, for example `All Unique Bosses; Sword-Based, NKC + DB, No Hit`. `times.py` records every time with them, so a fight time keeps the carps it was played with, and each sword rule uses its own times when it has some.

## 🚀 Usage

Print the best route:

```sh
uv run route.py
```

Pick other rules:

```sh
uv run route.py --bosses all --no-skills --sword-only
```

Compare the estimated time of every category, ending, levelling and skills choice (takes about a minute):

```sh
uv run route.py --compare
```

Force an order, to see what it costs:

```sh
uv run route.py --before owl butterfly
```

Print what every boss needs, what it blocks and when it disappears, as a Markdown table:

```sh
uv run route.py --rules
```

Show the autosplitter flags for the start and the end of every fight:

```sh
uv run route.py --flags
```

Write LiveSplit splits for the route, then read the times back:

```sh
uv run route.py --lss "C:/_GAMES/Sekiro Helpers/Sekiro AUB.lss"
uv run times.py "C:/_GAMES/Sekiro Helpers/Sekiro AUB.lss"
```

Write splits for a route of your own instead of the searched one:

```sh
uv run route.py --bosses all --route "my route.txt" --lss "C:/_GAMES/Sekiro Helpers/Sekiro AB.lss"
```

The route file lists one boss per line, by its key, name or LiveSplit label (`--rules` lists them all). Blank lines and anything after a `#` are ignored. Nothing checks the order. The rule options only set the `Rules` variable of the splits, so `times.py` files the times under the right category.

`route.py` never overwrites an existing splits file, because it may hold recorded times. `times.py` takes any number of splits files, with any rules, and replaces `measured.csv` and `travel.csv` with what they hold together. A file without the `Rules` variable counts as All Unique Bosses, Sword-Based, with skills.

To keep a segment that doesn't show the real pace out of the times, such as a trip with a break in it, add the file name, the attempt id and the segment name to `data/excluded.csv`.

## ⏱️ Autosplits

The splits file has a group of subsplits for every boss, with a travel segment (`-To Gyoubu`) and a fight segment (`{Gyoubu} Fight`). The *Subsplits* component shows one row per boss and opens the current group. Every segment has an emoji as the icon, and the file contains settings for SoulSplitter v2. Don't rename the segments, because `times.py` finds the bosses by name. After opening it in LiveSplit, choose *Edit Splits* and press *Activate* so that LiveSplit downloads SoulSplitter. The timer starts on a new save.

SoulSplitter v2 only watches the current split: a split that never fires holds back every split after it, and a manual split waits until you split by hand. So `route.py` writes no manual splits where it can avoid them.

- Memory bosses have their own start flag, set when the fight starts. Their kill flag is the one the game sets at the final deathblow, a few seconds before the memory flag (`93xx`).
- Minibosses share four flags, which the game sets while a miniboss health bar is up: `9201` for humans, `9202` for the Seven Spears, `9203` for beasts and ogres, `9204` for apparitions. `9204` turns off at the kill, the others only when the fight music ends. Any miniboss with the same flag ends the travel segment, so one that notices you on the way splits too early. Undo the split and split by hand when the real fight starts, because SoulSplitter disables an undone split for the rest of the run.
- A start split becomes a *Position* split, a box of 8 metres on every side around where the boss stands, when the roster's `start_flag` is `box` (bosses that you see once before the fight: Yamauchi, Tenzen, Juzou 1, and Shizu, who has no health bar flag), when the boss has no start flag, or when a boss since the last teleport already set its shared flag along a line (Masanaga 2 → Juzou 2). The positions come from the map files, through `entity` in the roster and `extract.py`. A boss without an `entity` gets a manual split instead.
- A boss in `waypoints.csv` gets a split at a waypoint first, in its own segment (`-Window`), because the way there passes the boss before the fight. The waypoint is a Position split, or a Flag split when it has a `flag`. The new game starts west of Yamauchi and Kuro sits east of him, so without the sword you walk past Yamauchi, who notices you and sets `9201`. The `-Window` split fires at the black screen after you climb through Kuro's window, and only the split after it ends the travel. Tenzen stands between Ogre 1 and the Underbridge Valley idol, so `-Underbridge Valley` splits when you light the idol (flag `11100003`). SoulSplitter only watches the current split, so the boss's box can't fire on the first pass. That makes a bigger box safe, which the waypoint's `box` sets (20 m for Yamauchi, 15 m for Tenzen), because these bosses walk out to meet you and the fight can start before you reach the spot they stand on. `times.py` adds the waypoint segment to the travel after it. `times.py` leaves out a travel segment shorter than 2 seconds and the fight after it.
- The kill flag of a miniboss is set 2 to 3 seconds after the deathblow.
- Refights in the Reflection of Strength (Inner Genichiro, Inner Isshin, Inner Father, and Emma and Isshin Ashina without Shura) have `ending` `reflection`, so the search never picks them, but a `--route` can. The start flags of a boss fight are reset on every map load, so the same ones work inside the Reflection.

Leave the category name in LiveSplit empty. With one, LiveSplit 1.8.37 looks it up on speedrun.com and freezes in about half of its starts, with a dark window and no text.

The flags come from the game's event scripts. The Seven Spears' `9202`, Yashariku's `9204`, the deathblow kill flags, the Reflection flags and the position boxes have not been tested in game yet.

## 😵 Hits

Hits per split come from AutoHitCounter, through [LiveSplit.AutoHitCounter](https://github.com/Aluerie/LiveSplit.AutoHitCounter). It works with any splits, these included.

## 🎮 Reading the game files

`extract.py` reads boss stats, time-of-day scaling and boss positions from the game files, with `gamedata` from SekiroBossAI. The game and Smithbox paths are set in SekiroBossAI's `gamedata/paths.py`, so change them there. Run it after changing `npcs` or `entity` in `roster.csv`:

```sh
uv run --group extract extract.py
```

## 🗂️ Files

| File | What |
|---|---|
| `extract.py` | Reads the game's params and maps into `bosses.csv`, `scaling.csv`, `attack_power.csv` and `positions.csv`, through SekiroBossAI's `gamedata` |
| `model.py` | Fight time from HP, posture, posture recovery, time of day and Attack Power |
| `route.py` | Searches the legal orders and prints the fastest one it finds |
| `times.py` | Reads fight and travel times from LiveSplit splits |
| `icons.py` | Draws the emojis of `roster.csv` and `waypoints.csv` into `icons/`. Run it after changing one |
| `data/roster.csv` | Bosses, groups, places, idol runs, unlock rules and event flags. Written by hand |
| `data/lines.csv` | Trips walked from one boss to the next without a teleport. Written by hand |
| `data/places.csv` | How long the first run through each place takes. Written by hand |
| `data/waypoints.csv` | Spots or flags to reach before a boss, with the icon, the box and timing of a position split, and the size of the boss's box after it. Written by hand |
| `data/positions.csv` | Where each boss with an `entity` stands, for position splits. Written by `extract.py` |
| `data/excluded.csv` | Recorded segments that `times.py` leaves out. Written by hand |
| `data/measured.csv` | Real fight times with the rules they were played under, used to calibrate the model |
| `data/travel.csv` | Real travel times between bosses, with the sword rule |

In `roster.csv`, `emoji` and `label` are the icon and the name in LiveSplit. `place` is a part of the world in one state: the castle is `castle` by day, `castle_owl` during the Owl invasion and `ministry` during the Interior Ministry's, and the burning Outskirts are `burning`. `idol` is the run in seconds from the boss's own idol, left empty when no idol near it is lit before you get there. `npcs` lists the param rows of the fight, and `entity` is the boss's id in the map, for its position. `x2` overrides the number of health bars and `@7120` overrides the scaling area. Bosses that share a `group` are alternatives: All Unique Bosses needs one of them. `after` lists the bosses that must be dead first, and `gone_after` the bosses that make this one disappear once all of them are dead. `ending` marks a boss that only one ending has: the castle Owl is `normal`, Emma and Isshin Ashina are `shura`, and the Reflection refights `reflection`. A boss that needs one of the other ending's bosses first is left out too.

Every memory boss of the ending is required, and so is everything its `after` leads back to: those are the road-blocks, and their `gone_after` never matters. On Shura, Emma and Isshin Ashina come last, because choosing Shura ends the game. All Unique Bosses adds a choice for every group without a required boss, and All Bosses requires every boss of the ending.

## 🧷 How a fight is calculated

1. HP, posture and posture recovery are multiplied by the area's time-of-day scaling, and by 1.125 for charmless minibosses.
2. Damage to HP and posture is multiplied by Attack Power, which is 1 for UDB.
3. The fight repeats a 4-second rhythm: two deflects, one clean R1, one guarded R1, and 1.5 seconds in which the boss recovers posture. With skills, the carps add 25% to the deflects and the clean R1. Against apparitions, Confetti adds magic damage.
4. Recovery slows down at HP thresholds. For most bosses it is 60% below 80% HP, 30% below 60% and 10% below 40%.
5. The bar ends when either HP or posture runs out.

The rhythm is a guess. A boss with a time in `measured.csv` gets its own pace, so that the model reproduces that time and only has to predict how it changes with time of day, Attack Power and carps. UDB times are a long way from any measured Attack Power, so treat them as rough until a UDB run is recorded.

## 🏃 How travel is calculated

A measured trip in `travel.csv` comes first, from the same sword rule if there is one. Otherwise:

1. A trip along a line in `lines.csv` is a walk: its seconds there, or 30. From Blazing Bull, the lines lead on foot into every place the Ashina Castle idol opens.
2. Any other trip is a teleport: 15 seconds for the idol, the menu and the loading screen, plus the run from the boss's idol (`idol` in the roster, or 30).
3. A boss without its own idol time is reached by teleporting to a dead boss whose line leads to it and walking on, so leaving a line and coming back costs a teleport and the run again.
4. The first trip into a place, walked or teleported, adds its `entry` time from `places.csv`, for running through it before its idols are lit.

The entry times, and most idol times, come from one run's trips minus a guessed teleport and run, so they are rough.

## ⚠️ Known gaps

- Pickups, dialogues, Confetti and Gachiin's Sugar supply, skill points and stealth deathblows are not modelled, so Sword Only and Sword-Based give the same times until both have recorded runs.
- No skills only removes the carps. Losing Mikiri slows fights down more than that.
- Shura assumes every boss that needs only the four memories before the castle Owl (Masanaga, Vilehand, Ungo) is still there before you choose Shura. That has not been checked.
- Monkeys, Armored Warrior and Divine Dragon are gimmick fights and count as zero seconds. So do the Reflection refights, until their maps are unpacked and their `npcs` filled in, and their `after` is a guess.
- Unlock rules in `roster.csv` come from glitchless community routes and guesses, and need checking.
- The search keeps only the best partial routes. A higher `--width` can still find a slightly faster one.
- Guardian Ape's second phase uses the stats of the first.
