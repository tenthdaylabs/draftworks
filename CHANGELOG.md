# Changelog

## 0.5.0, 11 December 2026

The look of a building. Colours for each part, a feature wall, ready palettes and a small elevation kit, all by hand. AI options: an AI model proposes looks, and may answer only with the same checked edit operations. The four elevation drawings. Renders that match the picked colours. The notes below are in three groups, newest first.

The new name
- Draftworks became SheetZero on 10 December 2026 (version 0.3.0). The README now says so in its first lines, with what changed for someone who used the old name, and the app's side rail says "earlier called Draftworks".
- Settings made under the old names (`DRAFTWORKS_BLENDER`, `DRAFTWORKS_PROJECTS`, `DRAFTWORKS_PORT`) work again. They had stopped working at 0.3.0. The new names win when both are set (`shared/settings.py`).

Elevation drawings, render colours that match the picked colours, and fixes to AI options and to edit descriptions.

Added (elevations)
- The four elevations of a building (front, rear, left and right) on the Drawings tab next to the plans, in the export bundle and in the DXF. `shared/elevation.py` works them out from the Python solids: only faces that point at the viewer, coplanar faces of one kind of part joined so a wall shows its outline and its openings, each outline segment clipped exactly against every face in front of it, and lines that lie on top of each other drawn once. The colour style also paints faces far to near.
- Each sheet: ground line, level marks (ground, plinth top, each floor, roof level, parapet or ridge top), overall width and height (the building's bounds), title block and notes, in metres or feet and inches. Two styles: line (the default, paper and ink) and colour (each part in its colour from the look). Views are named `elevation:front` and so on; the drawing path takes `style=colour`.
- DXF layers `A-ELEV-WALL`, `A-ELEV-ROOF`, `A-ELEV-TRIM`, `A-ELEV-STEP`, `A-ELEV-OPEN`, `A-ELEV-GRND` and `A-ELEV-LEVEL`, in metres, closed outlines as closed polylines.
- The export bundle writes each elevation as SVG in both styles (`-colour.svg`) and as DXF.
- `tests/test_elevations.py`: bounds for every starting point and the L-shape, every outside opening once with its size and level, a brute-force check that no line is drawn through a nearer face, the far wing of the L-shape and the far gable wall hidden, the gable drawn from the right side, styles, units, the bundle and the DXF.
- Bridges are not covered: a bridge keeps its one side elevation.

Changed (render colours)
- The Blender render used the Filmic view transform (a check meant to pick AgX always failed) and lit the building mostly with a strongly blue sky, so a wall picked as #E2DFD6 rendered near #C1CBD0. Now: the Standard view transform, a stronger sun with a touch of warmth (2.7, was 2.2), the sky's light taken mostly grey and weaker (0.085), and a plain pale backdrop where the camera sees no ground. Measured on six wall colours on the sunlit front wall of the hero view, before and after: #E2DFD6 to #C1CBD0 and now #E1E0D6; #4A6B5A to #598682 and now #527061; #2D6688 to #4081A8 and now #3C6C8B; #CFD8D2 to #B8C8CF and now #CFD9D2; #3F4C57 to #4F6980 and now #49555E; #8A7FA8 to #8F96BC and now #8C83AA. Hue now within 2.3 degrees (9.5 for the near-grey stone), lightness within 0.035. Every render looks different from before; the engine's acceptance checks are unchanged and pass. No test pinned render colours.

Changed (AI options)
- A request that is only partly possible gets options for the possible part, and the model says in one sentence (`left_out`) what it left out and why; every card shows it after "Not done:". Before, the whole request came back as "cannot".
- A card whose option lost any operation says under the reason: "Part of this was left out. The list of changes below is what happens." Options carry `partial`.
- The model is told never to send an operation that changes nothing, and that when it leaves part of a request out the options do only the rest of what was asked.
- Three cases for partly possible requests (47 in all) and a `left_out` check in `scripts/evaluate_assist.py`. Run 3 of the evaluation on the default model is in the report, with the numbers that went down.

Changed (edits)
- A colour set to the colour a part already shows reads as pinned, with no visible change, not as "#X (was #X)".
- The line that describes an edit is in the project's units: the edit request carries them (`?units=ft`), and `edits.apply`, `apply_many`, `log_apply`, `log_apply_many` and `assist.propose` take `units`. The log keeps the sentence as written.
- Interior walls move "to the left", "to the right", "towards the front" or "towards the back", as seen from the front, in descriptions and in the panel, where they said "towards +x" or "right (+x)".
- The live view draws the outline of a wall's or a slab's boxes, not the seams between its cells. In the colour elevations a run of faces in one colour is one path, for the same reason.
- README pictures retaken: all renders, and every screenshot of the app (not the cover of the demo video, which is a frame of that video). New picture of an elevation on the Drawings tab.

AI options: type the look you want and an AI model proposes up to three options. The model may answer only with SheetZero's edit operations, and SheetZero's rules check every one before you see it. One option is one entry in the edit log and one undo step. Off until an access key is saved; test credits come from Tenth Day Labs.

Added (AI options)
- `shared/assist.py`, standard library only: a compact description of the building for the model (no design name), the request with the operation list, a strict answer format, a small client for an OpenAI-style chat completions service (OpenRouter by default) and a recorded-answer client for tests. `propose()` checks and applies each option on copies, with one repair round for refused operations, and returns each option's accepted and refused operations, its spec and its new rule findings. Limits: 500 characters, 3 options, 12 operations an option, 60 seconds, 3000 answer tokens. Look operations only unless geometry is allowed.
- `edits.apply_many()` (several operations, all or nothing) and `edits.log_apply_many()`, which records one log entry of kind `assist` with the option's title and the model id.
- Server paths: `GET /api/assist/status`, `POST /api/assist/key`, `POST /api/projects/<id>/assist`, `POST /api/projects/<id>/assist/use`. The access key is kept in `assist.key` (ignored by git), never in `config.json`, and never sent back to the browser. These paths answer only to requests that name this computer. Errors are in plain words by cause: no key, credits used up, busy, no connection, timeout, unreadable answer.
- `config.json` has an `assist` entry: endpoint, model (google/gemini-3.5-flash-lite), reasoning effort and data collection setting.
- The Look section of the live model starts with "AI options": a text box, 1 to 3 options, a tick for geometry changes (off), and cards over the model with a small 3D picture each (one camera for all), the changes, anything left out and why, new findings and "Use this option". Without a key it says how to ask for test credits.
- `tests/assist_cases.json` (44 cases with checks that code can decide), `scripts/evaluate_assist.py` and the report `reports/2026-12-11-assist-evaluation.md`. `docs/AI-OPTIONS.md`.

Changed (AI options)
- The app makes no network calls unless AI options are turned on with an access key; then only to the model service. README and CONTRIBUTING say so.
- The edit log shows an "AI option" tag on `assist` entries.

The look of a building can now be set by hand: a colour for each part, a feature wall, eight ready palettes, and a small elevation kit. Every change is a checked edit operation that can be undone. A spec without the new fields builds, draws and counts exactly as before.

Added
- `shared/look.py`: the colour parts and their defaults, eight ready palettes as plain data with a one-line description each, the elevation kit's defaults and limits, and `look.summary()` for a screen.
- Spec fields (all optional): `finish.colours` (a colour per part), `walls[].colour` (a feature wall), `finish.sunshade_depth`, `finish.bands`, `finish.canopy`, `finish.steps`. See `docs/SPEC.md`.
- Eight edit operations: `set_colour`, `set_wall_colour`, `apply_palette`, `set_sunshades`, `set_parapet`, `set_bands`, `set_canopy`, `set_steps`, with the refusal codes `wall_interior`, `roof_not_flat`, `no_upper_floor` and `no_main_door`. `edits.schema()` (now version 2) also lists the parts and the palettes. They do not mark the spec as custom, and they keep the Design tab's fields in step.
- Projecting floor bands at each upper floor: new geometry in the engine (objects of kind `band`), in the solids, and a quantity line "Floor bands" with its own acceptance check of mesh volume against the quantities.
- The rules check the look: colours must be `#RRGGBB`, part names must be known, and the kit's sizes stay in ranges listed in `docs/RULES.md` as rules of thumb.
- The solids now include window and door frames, glass, door leaves, sills, sunshades, the main door canopy, entrance steps and floor bands, and every solid carries its `part` and resolved `colour`. Measured against the Blender build on 58 designs, the largest gap was 3.3e-5 of a part's volume and 2.1 micrometres.
- The live model draws these parts in the building's colours. With nothing picked, the side panel has a "Look" section: the palettes, a colour picker and hex field for each part, and the elevation kit. A picked outside wall has "Wall colour" for this wall or this face on every storey, and "Clear". A sill, sunshade, canopy or step picks its window or door; a band picks its floor.

Changed
- The live model's default colours are now the build's colours: slabs, plinth and coping show the trim colour, doors the door colour and the paving its own grey, where 0.4.0 drew them in its own pale greys. The camera and framing are the same as before.
- A picked part that is already close to mint is tinted towards ink instead, so the pick shows on any colour.
- Changing a field on the Design tab keeps the part colours, feature walls and the elevation kit set in the 3D model tab.
- The engine builds each window with four material slots (frame, glass, sill, sunshade) and each door with four (frame, leaf, canopy, steps). The geometry, faces, object count and colours of a spec without the new fields are unchanged.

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
- The line that describes an edit is always in metres, also when the screen shows feet and inches. (Fixed after 0.4.0, see 0.5.0.)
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
