# 🧮 SekiroRouting

Searches for the fastest no-hit boss route in Sekiro, writes LiveSplit splits with SoulSplitter autosplits for it, and reads the recorded times back to calibrate the model. `README.md` explains the rules, the data files and how fights and travel are calculated.

## 🔧 Checking changes

- `uv run ruff check`, `uv run ruff format --check` and `uv run ty check` must pass. Dependencies live in `pyproject.toml` (`uv add`), locked in `uv.lock`.
- The scripts run from the repo root (`uv run route.py`) and import each other by module name (`from model import ...`).

## 🎮 Game files

`extract.py` is the only script that reads the game: it imports `gamedata` from the SekiroBossAI repo (`D:\CODE\SekiroBossAI`), installed by the `extract` dependency group from its git URL. Game and tool paths live in SekiroBossAI's `gamedata/paths.py`. A fix to `gamedata` goes into SekiroBossAI; then `uv lock --upgrade-package sekirobossai` here.

## ⏱️ Splits

- `route.py` never overwrites a splits file, because it may hold recorded times.
- `times.py` finds bosses by segment name, so segment names must stay stable.
- Hits per split come from the separate LiveSplit.AutoHitCounter component (`D:\CODE\LiveSplit.AutoHitCounter`).
