# 🧮 Routing calculator

Searches for the fastest **All Unique Bosses** order in Sekiro: NG+0, charmless, Demon Bell, Sword-Based, no hit. It picks both the order and which version of each repeated boss to fight (which Headless, which Shichimen, and so on).

Only the Python standard library is needed. Nothing here is published on the website.

## 📜 Rules of the run

> Boss damage comes from the sword, deflects and Mikiri. Tools are only for stealth, setup and shutting down annoying moves.

- Allowed: Mikiri, carps, Gachiin, Suppress Presence/Sound, ceramic shards, Bloodsmoke, snap seeds.
- Confetti only against apparitions.
- Not allowed: Ako, Yashariku, damage prosthetics, combat arts.

## 🚀 Usage

Print the best route:

```sh
uv run routing/route.py
```

Force an order, to see what it costs:

```sh
uv run routing/route.py --before owl butterfly
```

Print what every boss needs, what it blocks and when it disappears, as a Markdown table:

```sh
uv run routing/route.py --rules
```

Show the autosplitter flags for the start and the end of every fight:

```sh
uv run routing/route.py --flags
```

Write LiveSplit splits for the route, then read the times back:

```sh
uv run routing/route.py --lss "C:/_GAMES/Sekiro Helpers/Sekiro AUB.lss"
uv run routing/times.py "C:/_GAMES/Sekiro Helpers/Sekiro AUB.lss"
```

`route.py` never overwrites an existing splits file, because it may hold recorded times. `times.py` replaces `measured.csv` and `travel.csv`.

## ⏱️ Autosplits

The splits file has a group of subsplits for every boss, with a travel segment (`-To Gyoubu`) and a fight segment (`{Gyoubu} Fight`). The *Subsplits* component shows one row per boss and opens the current group. Every segment has an emoji as the icon, and the file contains settings for SoulSplitter v2. Don't rename the segments, because `times.py` finds the bosses by name. After opening it in LiveSplit, choose *Edit Splits* and press *Activate* so that LiveSplit downloads SoulSplitter. The timer starts on a new save.

- Memory bosses have their own start flag.
- Minibosses share three flags, which the game sets when a miniboss health bar appears: `9201` for humans, `9203` for beasts and ogres, `9204` for apparitions. Any miniboss with the same flag ends the travel segment, so one that notices you on the way splits too early. Undo the split and split by hand when the real fight starts, because SoulSplitter disables an undone split for the rest of the run.
- A shared flag stays set after the kill until you teleport. When the next boss in the same place has the same flag, its travel segment would end at once, so `route.py` gives it a manual start split (Enshin → Juzou, Longswordsman → Seven Spears in the first route). `times.py` leaves out a travel segment shorter than 2 seconds and the fight after it.
- The kill flag of a miniboss is set 2 to 3 seconds after the deathblow.
- Headless Yashariku has no known start flag and needs a manual split.

Leave the category name in LiveSplit empty. With one, LiveSplit 1.8.37 looks it up on speedrun.com and freezes in about half of its starts, with a dark window and no text.

The start flags come from the game's event scripts. Except for Giraffe's, none of them has been tested in game.

## 😵 Hits

`hits.py` copies the hits from AutoHitCounter to LiveSplit, as the custom variables `Hits` (current split) and `Total Hits` (current run). A *Text* component in the layout with *Custom Variable* checked shows them. AutoHitCounter has to be running, but its profile doesn't matter.

```sh
uv run routing/hits.py --run "path/to/LiveSplit.exe" -s "splits.lss" -l "layout.lsl"
```

Without `--run`, it connects to a LiveSplit that is already open. It stops when LiveSplit closes.

## 🗂️ Files

| File | What |
|---|---|
| `extract.py` | Reads the game's params into `bosses.csv`, `scaling.csv` and `attack_power.csv`, through `gamedata/` |
| `model.py` | Fight time from HP, posture, posture recovery, time of day and Attack Power |
| `route.py` | Searches the legal orders and prints the fastest one it finds |
| `times.py` | Reads fight and travel times from LiveSplit splits |
| `hits.py` | Shows AutoHitCounter's hits in LiveSplit |
| `icons.py` | Draws the emojis of `roster.csv` into `icons/`. Run it after changing one |
| `data/roster.csv` | Bosses, groups, places, unlock rules and event flags. Written by hand |
| `data/measured.csv` | Real fight times, used to calibrate the model |
| `data/travel.csv` | Real travel times between bosses |

In `roster.csv`, `emoji` and `label` are the icon and the name in LiveSplit. `npcs` lists the param rows of the fight. `x2` overrides the number of health bars and `@7120` overrides the scaling area. Bosses that share a `group` are alternatives: the route needs one of them. `after` lists the bosses that must be dead first, and `gone_after` the bosses that make this one disappear once all of them are dead.

Every memory boss is required, and so is everything its `after` leads back to: those are the road-blocks, and their `gone_after` never matters. Groups without a required boss leave a choice.

## 🧷 How a fight is calculated

1. HP, posture and posture recovery are multiplied by the area's time-of-day scaling, and by 1.125 for charmless minibosses.
2. Damage to HP and posture is multiplied by Attack Power.
3. The fight repeats a 4-second rhythm: two deflects, one clean R1, one guarded R1, and 1.5 seconds in which the boss recovers posture.
4. Recovery slows down at HP thresholds. For most bosses it is 60% below 80% HP, 30% below 60% and 10% below 40%.
5. The bar ends when either HP or posture runs out.

The rhythm is a guess. A boss with a time in `measured.csv` gets its own pace, so that the model reproduces that time and only has to predict how it changes with time of day and Attack Power.

## 🏃 How travel is calculated

A trip is 30 seconds within the same place, plus 13 for the teleport when the place changes. A measured trip in `travel.csv` replaces the guess. If only a trip to the same boss from another place is measured, that time is used, because both start with a teleport.

## ⚠️ Known gaps

- Pickups, dialogues, idol unlocks, confetti supply, skill points and stealth deathblows are not modelled.
- Monkeys, Armored Warrior and Divine Dragon are gimmick fights and count as zero seconds.
- Unlock rules in `roster.csv` come from glitchless community routes and guesses, and need checking.
- The search keeps only the best partial routes. A higher `--width` can still find a slightly faster one.
- Guardian Ape's second phase uses the stats of the first.
