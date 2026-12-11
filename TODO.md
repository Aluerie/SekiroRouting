# 📝 TODO

## ⏱️ Autosplits

Start splits that would misfire are now Position splits around where the boss stands (`route.py`, `positions.csv`). Check them in the next run:

- [ ] Position boxes (8 m): Yamauchi, Tenzen, Juzou 1, Juzou 2, Shizu. Does each fire when the real fight starts, and not when you first see the boss? Tune `BOX` in `route.py`, or give a boss its own spot.
- [ ] Waypoint `-Window` (5 m box at Kuro's window, on the black screen): does it fire, and Yamauchi's box only on the way back with the sword? Yamauchi's box fired on the first pass in attempt 2 of `Sekiro ABMB+E Sword.lss`. Do Tenzen, Juzou 1 and Shizu need a waypoint too?
- [ ] Flags never tested: Seven Spears `9202`, Yashariku `9204`, the deathblow kill flags of the memory bosses, and the Reflection flags.
- [ ] Ako's kill split and Sword Saint Isshin's kill split stayed empty in the first All Bosses run, although their flags look right in the event scripts. Find out why.

## 🧮 Routing items

Teach `route.py` the item supply, so a route that runs out of Confetti or Gachiin's Sugar pays for the pick-ups or the backtracking.

- [ ] Confetti: 2 per Headless, 2 per Shichimen, none for O'Rin (her barrier only slows HP damage, and she dies to posture). Never on Demon of Hatred, who has no barrier. Supply: pick-ups, and the merchant after True Monk at 300 each.
- [ ] Gachiin's Sugar needed: Elite 1 stealth deathblow (with both stealth skills), Gun Fort (1–2), Shirahagi's gunner, Mibu nightjars in the evening (2 spots), Juzou 2, Seven Spears 2, Yashariku, Shigekichi.
- [ ] Gachiin's Sugar to save time: Ogre deathblow, Middle Hirata Skip for Enshin (can fail and need a retry), Matsumoto, Front Dojo skip before Genichiro and again for Owl, Folding Screen Monkeys, Shirafuji's first phase, the way to Shizu without Lake Skip. Measure how many seconds each saves.
- [ ] Gachiin's Sugar unsure: Tokujiro, Masanaga 1 (the dogs), Seven Spears 1.
- [ ] Gachiin's Spiritfall after killing Gachiin replaces the pick-ups, which may make Gachiin the best Headless to choose.
- [ ] Check the walking lines in `data/lines.csv` and the guessed walks in it (Ogre → Gyoubu 120 s, Tenzen → Gyoubu 90 s), and the order inside Mibu.
