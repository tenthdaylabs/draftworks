# Contributing

Thanks for looking. SheetZero is small on purpose, and I would like to keep it that way. Issues and pull requests are welcome.

## Set up

```
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt      # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest
```

For the engine tests you need the Blender Python module, which needs Python 3.13 for version 5.2.5:

```
python3.13 -m venv .venv-bpy
.venv-bpy/bin/pip install -r requirements-engine.txt
.venv-bpy/bin/python -m pytest tests/test_engine.py
```

`python scripts/evaluate.py` builds every starting point and a set of random and broken designs through the engine. Run it before a pull request that touches `engine/`, `shared/rules.py` or `shared/generate.py`.

## How the code is laid out

See [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md). The short version: `server/` (standard library HTTP), `web/` (plain JavaScript modules), `shared/` (pure Python), `engine/` (runs inside Blender 5.2).

## House rules

- **Units are metres, Z is up.** A building's front is its `y = 0` side. Bridges run along `+x`, centred on `y = 0`.
- **To design something, write or edit a spec**, not raw Blender Python. A one-off script in a pull request will be sent back.
- **A new need becomes a tested helper in `engine/`, a rule in `shared/rules.py`, and an acceptance check in `engine/checks.py`.** If the model can have a new kind of part, the build must be able to measure it.
- **Every built object carries a custom property `kind`.** Checks, export and the viewer rely on it.
- **Exterior walls are listed in loop order** (each starts where the previous one ended) so corners close without overlap.
- **No booleans.** Walls with openings are a grid of cells with explicit faces (`core.grid_solid`); slabs likewise (`core.grid_slab`).
- **`shared/` stays free of `bpy`**, so the server can validate, draw and count without Blender.
- **The server stays standard library only**, and three.js stays vendored. The app makes no network calls, except AI options when a person has saved an access key: then the server calls the model service in `config.json`, and nothing else. A change that would add any other call, or another paid service, needs an issue and a discussion first.
- **The AI model proposes, SheetZero decides.** AI options may only return edit operations from `shared/edits.py`, checked by `check_op` and `apply` like any edit. No test may call the network: use `assist.FakeClient` with recorded answers. `python scripts/evaluate_assist.py` measures a model on `tests/assist_cases.json` and costs money; it prints an estimate first and stops at its cap.
- **Every number in a rule needs a source in [docs/RULES.md](docs/RULES.md)**, or the label "rule of thumb". Do not present a rule as legal compliance.
- **No red and no yellow** in the UI, the drawings or the default model colours. `tests/test_palette.py` checks this. Show a failure with ink, a heavy border, a symbol and the word.
- **Never delete a project.** "Archive" moves it to `projects/_archive`.
- Plain, short sentences in the UI and docs.

## What is tested where

Linux only, so far. Windows and macOS have not been run. If you try either, an issue with what happened (even "it worked") helps a lot.
