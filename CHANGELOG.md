# Changelog

## 0.4.0, 11 December 2026

Buildings can now be edited in a live 3D view, with no Blender build. Every change is one checked edit operation, and every change can be undone.

Added
- `shared/edits.py`: typed edit operations on a building spec (move a wall, add, move, resize or remove an opening, set a storey height, set an interior wall's thickness). Each edit is refused with a plain reason, or applied with the rule findings it brings. The operations are described as data by `edits.schema()`. See `docs/EDITS.md`.
- An edit log with undo and redo, kept as `edits.json` in the project folder. Undo gives back the earlier spec exactly.
- `shared/solids.py`: the building as boxes and prisms, worked out in Python from the spec, with volumes by kind. It follows the engine's geometry. Wall and slab volumes agree with the quantities within 1 percent on every starting point, 48 random designs and after every kind of edit.
- Server paths: `GET /api/projects/<id>/solids`, `GET /api/edits/schema`, `POST /api/projects/<id>/edit`, `/undo`, `/redo`, `GET /api/projects/<id>/edits`.
- Openings can carry an `id`. Older specs get `<wall id>.o<n>` and load as before. The rules give an error when two openings share an id.
- Live 3D model on the 3D model tab for buildings, drawn in the browser from the solids, with no Blender build. Pick a wall, door, window or floor slab by clicking or tapping; the panel shows its numbers in metres or feet and inches. Move a wall or an opening by dragging (snaps to 50 mm or 1 inch; Shift or the snap box for 1 mm) or by typing a number. Add, resize and remove openings, set an interior wall's thickness and a storey's height. Every change is one edit operation; refusals and new findings are shown beside the model. Edit log with undo and redo (buttons, Ctrl+Z, Ctrl+Y, Ctrl+Shift+Z). Storeys above a chosen one can be hidden with the roof. A key plan of the storey marks the picked part. "Built model" shows the Blender build as before; bridges are unchanged.
- Guideline `wall_at_opening`: an interior wall that meets another wall where a door or window is (its centre line inside the opening, or its face more than 50 mm into it). Rule of thumb.

Changed
- The phone layout no longer lets the page header run over the side rail (the page height was fixed to the window).
- When Blender is not set up, the side rail now says so as a plain note and says what still works (design, the live 3D model, drawings, quantities and checks). It used to read as a failure. The Build button and the empty Renders and Built model panes say the same.
- The Design tab's note on hand edits now names the 3D model tab too.
- The edit log keeps one copy of the current spec and, per entry, only the values that entry changed. At most 200 entries are kept; older ones are dropped and counted. Logs in the first format still load.
- A duplicated design starts with an empty edit log (it already did; now documented and tested).
- Saving a spec with PUT adds a "Spec replaced" entry to the edit log when the spec changed, so undo can step back over it.

Not covered yet
- Bridges cannot be edited this way, and have no Python solids.
- The line that describes an edit is always in metres, also when the screen shows feet and inches.
- In the live model a door or a window is one plain box. Frames, glass, sills and sunshades are only in the Blender build.
- The live model was checked in Chrome on Linux at desktop and phone sizes. It has not been tried by hand on Windows, macOS or a real phone yet.

## 0.3.0, 10 December 2026

The project has a new name: SheetZero. It was called Draftworks until this release. Nothing else about how it works has changed.

Changed
- The command is now `sheetzero.py` (was `draftworks.py`).
- The repository is now `github.com/tenthdaylabs/sheetzero`. Old links are forwarded by GitHub.
- The environment variables are now `SHEETZERO_BLENDER`, `SHEETZERO_PROJECTS` and `SHEETZERO_PORT`.
- The title block on every drawing now reads "SheetZero, Tenth Day Labs".
- Entries below this one keep the old name, because that is what those versions were called.

## 0.2.0, 8 December 2026

First public version, released by Tenth Day Labs under the MIT licence.

Added
- Quantities tab: built-up and carpet areas, wall lengths, brickwork, plaster, slab concrete, flooring, parapet, door and window schedule; for bridges deck, girders, piers, pylons, cables and truss members. CSV download. Optional unit rates for a rough cost line (no prices built in). The same numbers go into `report.json`.
- Every build measures the mesh volume of walls and slabs (buildings) or the deck (bridges) and compares it with the Python quantities, within 1 percent.
- Plot and setbacks: plot size, four setbacks, road side, optional coverage and FSI limits. Site plan drawing. New starting point "House on a 30 by 40 ft plot".
- DXF export (R12 ASCII) of every plan, the site plan and the bridge elevation, on named layers. Download buttons, and written into every build folder.
- Metres or feet and inches on the Design, Drawings and Quantities tabs. The spec stays in metres.
- "Paste a spec" on the Spec tab, with the rule check beside it. `docs/WRITING-A-SPEC.md`, with a prompt for any assistant.
- Command line: `draftworks.py templates | new | validate | quantities | draw | build | blender | serve`.
- `start_app.sh` for macOS and Linux. Blender is found on Windows, macOS and Linux, or through the `bpy` module.
- GPU set-up or render failure falls back to the CPU and says so.
- pytest suite, engine tests, a GitHub Actions workflow, and `scripts/evaluate.py`.
- Tenth Day Labs branding and palette.

Changed
- Rule numbers checked against NBC 2005 Part 3 and IRC:5-2015, with sources in `docs/RULES.md`. Parapet range is now 1.0 to 1.2 m (was 1.0 to 1.5 m). Stair flight width now warns under 1.0 m, and the message matches (was 0.9 m with a message quoting 1.0 and 1.25 m). Room areas and widths are measured inside the walls (were centre lines). New guidelines: kitchen and bathroom width, window area, bridge footpath width.
- The validator checks the structure of a spec first, so a malformed or pasted spec gets a clear error instead of a crash.
- Every drawing carries a title block with "Draftworks, Tenth Day Labs".
- Slabs are built as a grid of cells, so L, T and U footprints get stair holes. Parapets follow the real footprint (they followed its bounding box). Gable roofs have two real end walls (was one solid block). Plinth follows the footprint.
- The house layout adapts to narrow and wide plots (stair bay, bath and kitchen widths). Bedroom 1 on the ground floor now has a door from the living room (it was reached only through the bathroom).
- Default colours have no red or yellow.

Fixed
- The 3D model tab framed bridges on the river and approach roads, so the bridge showed as a sliver. It now frames the structure only.
- Side elevation renders of bridges showed a pale band behind the bridge (the river plane seen at a slight tilt). Side views now look exactly level and hide the very large ground planes.
- On L-shaped footprints, windows, sills and sunshades could face inwards.

## 0.1.0

Private first version. Not released.
