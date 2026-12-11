<p align="center"><img src="web/brand/logo-mark.svg" alt="Tenth Day Labs" height="56"></p>

# SheetZero

> **Draftworks is now SheetZero.** Same project, same code, a new name since 10 December 2026. The old address, github.com/tenthdaylabs/draftworks, forwards here. If you used it under the old name: the command is now `sheetzero.py`, and the settings are `SHEETZERO_BLENDER`, `SHEETZERO_PROJECTS` and `SHEETZERO_PORT` (the old `DRAFTWORKS_` names still work). To point an old clone at the new address: `git remote set-url origin https://github.com/tenthdaylabs/sheetzero.git`

**Concept 3D design of buildings and bridges, from a checked spec.** Type a few sizes in the browser. SheetZero checks them against building and road rules, draws dimensioned plans and elevations, works out rough quantities, then has Blender build the 3D model and renders. It measures the built model against what you asked for.

By [Tenth Day Labs](https://tenthdaylabs.com). MIT licence. Runs on your own computer, with no account and no internet. The one exception is AI options, which are off until you save an access key: then the app calls the model service, and only that.

> These are **concept models**, for explaining an idea and comparing options. They are not construction drawings, not a structural design and not a sanctioned plan. A real building or bridge needs an architect and a structural engineer, and your city's rules decide what you may build.

<table>
<tr>
<td><img src="docs/img/house_30x40-hero.jpg" alt="House on a 30 by 40 ft plot, rendered by Blender"></td>
<td><img src="docs/img/cable_stayed-hero.jpg" alt="Cable-stayed bridge, rendered by Blender"></td>
</tr>
<tr>
<td><img src="docs/img/screen-design.png" alt="Design tab with size fields and a live floor plan"></td>
<td><img src="docs/img/screen-quantities.png" alt="Quantities tab with areas, brickwork and concrete"></td>
</tr>
</table>

## Demo

[![The full walkthrough on YouTube, recorded under the old name Draftworks](docs/img/demo-cover.jpg)](https://youtu.be/7Txg27BzSYo)

The full walkthrough is on YouTube (4 min 51 s): https://youtu.be/7Txg27BzSYo . There is also a [one minute version](https://youtube.com/shorts/x88Lej3lpbY).

Both videos were recorded under the old name, Draftworks. The app in them is this one.

## Who it is for

- **Small builders, contractors and site engineers** who want a quick concept model, a dimensioned plan, a rule check and rough quantities to show a client before paying for full drawings. Plot size, setbacks, coverage and FSI are on the Design tab, and the units can be feet and inches.
- **Civil engineering and architecture students and teachers.** Change a room size, a stair bay or a span and see how the rules respond: clear room sizes, stair risers and treads, parapets, carriageway widths, girder and truss depth for a span.
- **Developers who want to drive Blender from a checked spec** instead of loose scripts. Spec in, rules, build, then the built model is measured against the spec. Everything except the engine is plain Python with no dependencies.
- **People planning a house** who want to see roughly what a plot can hold before they talk to an architect.

## Quick start

You need **Python 3.10 or newer** and **Blender 5.2 LTS** ([blender.org](https://www.blender.org/download/)). Nothing else. The app finds Blender in its usual install folder; if it does not, put the full path in `config.json` under `"blender"`.

Get the files: press **Code, Download ZIP** on [github.com/tenthdaylabs/sheetzero](https://github.com/tenthdaylabs/sheetzero) and unzip it, or

```
git clone https://github.com/tenthdaylabs/sheetzero.git
```

**Windows.** Open the folder and double-click `start_app.bat`. Your browser opens at http://127.0.0.1:8777. Keep the black window open while you work.

**macOS and Linux.** In a terminal in the folder:

```
./start_app.sh
```

(or `sh start_app.sh`). Your browser opens at http://127.0.0.1:8777. Keep the terminal open while you work.

Then press **New design** and pick a starting point. Without Blender you can still design, edit a building in the live 3D model, check, draw, export DXF and see quantities; only the renders and the built model need it.

Starting points: house (ground plus one), single-storey gable house, house on a 30 by 40 ft plot, walk-up block (ground plus three), two-lane girder flyover, steel truss river bridge, cable-stayed bridge.

<table>
<tr>
<td><img src="docs/img/screen-site-plan.png" alt="Site plan in feet and inches with setback lines"></td>
<td><img src="docs/img/screen-paste-spec.png" alt="Paste a spec, with two rule errors shown beside it"></td>
</tr>
<tr>
<td><img src="docs/img/screen-checks.png" alt="Checks tab: the built L-shaped house measured against its spec"></td>
<td><img src="docs/img/screen-3d-model.png" alt="3D model tab showing a steel truss river bridge"></td>
</tr>
</table>

More renders: [house](docs/img/house_g1-hero.jpg), [its front view](docs/img/house_g1-front.jpg), [gable house](docs/img/house_gable-hero.jpg), [walk-up block](docs/img/apartment_g3-hero.jpg), [girder flyover](docs/img/flyover-hero.jpg), [truss bridge](docs/img/truss_river-hero.jpg), [cable-stayed bridge from above](docs/img/cable_stayed-top.jpg). All rendered on 11 December 2026 at draft quality, with the render colours described below.

## What each tab does

| Tab | What you get |
|---|---|
| Design | Size fields and a live drawing. Metres or feet and inches. For buildings, an optional plot with setbacks, road side and your own coverage and FSI limits. Changes save as you make them. |
| 3D model | Buildings: a live model you can edit, with no build. Built model: orbit view of the Blender build, GLB download. |
| Renders | Hero, rear or deck, front or side, and top views. Optional turntable video. Blender file download. |
| Drawings | Floor plan per storey with clear room sizes, the four elevations of a building (in a line style and a colour style), site plan, or bridge side elevation. Every sheet has a title block. Download as SVG, or as DXF for CAD programs. |
| Quantities | Built-up and carpet areas, wall lengths, brickwork, plaster, slab concrete, flooring, parapet, a door and window schedule; for bridges deck, girders, piers, pylons, cables and truss members. CSV download. Type your own unit rates for a rough cost; none are built in. |
| Checks | Rule errors and guidelines before a build, and the built model measured against the spec after it. |
| Spec | The whole design as JSON. Edit it, or paste a spec written by hand or by any assistant: the rule check runs beside it and decides whether it is used. |
| Activity | Build progress and logs, including a note when rendering fell back from the GPU to the CPU. |

## Editing in the 3D view

For buildings, the 3D model tab shows a live model as soon as you open a design. It is worked out in Python from the spec and drawn in the browser, so it needs no Blender build. "Built model" switches to the Blender build.

<img src="docs/img/screen-live-edit.png" alt="Live 3D model: an interior wall picked and moved, with the edit's description and a new guideline finding beside the model">

- Click or tap a wall, door, window or floor slab. The panel gives its numbers in metres, or in feet and inches with the exact metres beside them.
- Drag a picked wall square to itself, or a picked door or window along its wall. The distance shows as you drag. It snaps to 50 mm, or 1 inch in feet; hold Shift, or untick the snap box on a touch screen, for 1 mm steps.
- Or type it: move a wall by a distance, set an interior wall's thickness or a storey's height, add a door or window, resize or remove one.
- Every change is one of the edit operations in [docs/EDITS.md](docs/EDITS.md). The server either refuses it with a plain reason, and nothing changes, or applies it and says what else changed and which rule findings are new.
- The line that describes a change is in the units on the screen ("Moved wall GF_E 1' 0\" outward."), and an interior wall moves to the left or right, or towards the front or back, as seen from the front of the building.
- The edit log lists every change with undo and redo (also Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z). "Show" hides the storeys above one, with the roof, so you can reach the inside walls.
- After an edit the drawings, quantities, checks and spec are the new design. Bridges are not edited this way yet.

## Colours and the elevation kit

The live model is drawn in the building's own colours, the same ones the Blender build uses. With nothing picked, the side panel has a "Look" section:

<img src="docs/img/screen-look.png" alt="Live 3D model in the Deep green and stone palette, with a blue feature wall on the front face, floor bands and a deeper door canopy, and the list of ready palettes beside it">

- Eight ready palettes, each one click and one undo step. The first is the colours every new design starts with.
- A colour for each part: walls, trim, plinth, slab edges, floor bands, parapet, coping, sills, sunshades, window frames, doors, door frames, the door canopy, entrance steps, and the roof of a gable house. Use the colour picker or type `#RRGGBB`. Most parts follow the wall or trim colour until you give them their own.
- A feature wall: pick an outside wall and give it a colour, for that wall or for the same face on every storey. "Clear" takes it back.
- The elevation kit, in metres or feet and inches: sunshades on or off and how far they project, the parapet height, projecting floor bands at each upper floor, the main door canopy's size and the entrance steps.

Each change is one edit operation, listed in the edit log and undone like any other (see [docs/EDITS.md](docs/EDITS.md#the-look)). Colours and the kit leave the walls, slabs and quantities as they were; floor bands get a quantity line of their own. The Design tab's two colour fields are the same wall and trim colours, and a rebuild from the Design tab keeps the rest of the look.

The Blender renders keep the picked colours: a wall in sunlight renders close to the colour you picked, and walls turned away from the sun read as shaded. Measured on six wall colours on 11 December 2026, the sunlit front wall came out within 10 degrees of hue and 0.04 of lightness of the picked colour (before: up to 155 degrees and 0.11).

## Elevations

The Drawings tab has the front, rear, left and right elevations of a building next to its plans. They are drawn from the same solids as the live model, so they always agree with it, and parts hidden behind others are left out exactly, not by guesswork.

<img src="docs/img/screen-elevation.png" alt="Drawings tab: the front elevation of a house in the colour style, with level marks on the right, the overall height and width, and the title block">

- Each sheet has the ground line, level marks (ground, plinth top, each floor, roof level, and the parapet or ridge top), the overall width and height, and the title block, in metres or feet and inches.
- Line style (paper and ink, like a CAD sheet) or colour style (each part in its colour from the look).
- The DXF has the elevation lines on layers of their own (walls, roof, trim, steps, openings, ground, levels), in metres, with closed outlines as closed polylines.
- Buildings only: a bridge keeps its side elevation. How the hidden parts are worked out is in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md#elevations).

## AI options

Type the look you want, for example "warm stone walls with a deep green band and a bigger canopy". An AI model (google/gemini-3.5-flash-lite by default) proposes up to three options, and SheetZero checks every change in them with its own rules before you see it.

<img src="docs/img/screen-ai-options.png" alt="Three AI options for a house, side by side over the live model, each with a small 3D picture, the list of changes in SheetZero's words and a Use this option button">

- The model may answer only with SheetZero's own edit operations. It never writes geometry or code. Every operation goes through the same checks as a mouse edit; refused ones are sent back once for a repair, and what is still refused is listed under "Left out" with the reason. A card with anything left out says so under the reason: the list of changes is what happens.
- A request that is only partly possible (a balcony, say, with new colours) gets options for the possible part, and each card says what was not done and why.
- Each option shows in 3D, with its changes and any new rule finding. "Use this option" makes it one entry in the edit log; one Undo takes it back.
- Look only by default. Changes to walls, openings and storey heights need a tick that is off by default.
- What is sent: the building's sizes and look, and the text you type. Not the design's name, and not your files.
- AI options need test credits from Tenth Day Labs: write to hello@tenthdaylabs.com.

Measured on 47 test cases on 11 December 2026 (run 3, after the changes for partly possible requests): 37 of 40 scored cases passed their checks, 6 of 7 impossible or hostile asks gave no change, and no option changed the geometry; about Rs 0.26 and 2.7 seconds a request. One sentence was added to the instruction after that run for the impossible ask that went wrong, and checked on 12 cases. Details and limits in [docs/AI-OPTIONS.md](docs/AI-OPTIONS.md).

## Command line

For people who do not want the browser. It finds Blender the same way the app does.

```
python sheetzero.py templates                      # list the starting points
python sheetzero.py new house_30x40 house.json     # write one as a spec file
python sheetzero.py validate house.json            # rule check; exit code 1 on errors
python sheetzero.py quantities house.json --csv    # concept quantities
python sheetzero.py draw house.json out/ --units ft    # SVG and DXF drawings, quantities.csv
python sheetzero.py build house.json out/ --outputs stills,glb   # build in Blender
python sheetzero.py blender                        # which Blender will be used
```

## What has been tested, with numbers

All on one Linux machine (2 CPUs, no GPU) with the Blender 5.2.5 Python module (`bpy`), on 8 December 2026. The full report is [reports/2026-12-08-evaluation.md](reports/2026-12-08-evaluation.md); run `python scripts/evaluate.py --renders` to make your own.

- **Starting points:** all 7 build through the engine and pass every acceptance check, about 1 second each without renders, with no rule warnings.
- **Random variants:** 48 random designs built and checked: 24 buildings (1 to 5 floors, 6 to 16 m wide, flat or gable roof, some on plots) and 8 each of girder, truss and cable-stayed bridges. All 48 passed every check. Of 31 random building draws, the rules stopped 7 before building, all for crossing a setback line.
- **Bad inputs:** 36 deliberately broken specs (missing fields, text where numbers belong, crossing footprints, overlapping openings, walls out of order, a building bigger than its plot, negative spans and more). The rules stopped all 36, and the engine refused all 36 when run directly.
- **Quantities against the model:** every build compares the mesh volume of walls and slabs (or the deck) with the quantities worked out in Python. They have to agree within 1 percent. Across the 94 volume checks in that run the largest gap was 0.005 cubic metres (0.0015 percent). The quantity formulas are also tested against hand arithmetic on simple shapes (`tests/test_quantities.py`).
- **Full builds with renders** (draft quality, 960 x 540, four stills and a GLB, on the CPU): all 7 starting points passed, 75 to 107 seconds each (median 99.8 s). Houses take about 100 s, bridges about 78 s.
- **Test suite:** 419 tests pass with `bpy` installed (Python 3.13), counted on 11 December 2026 after the elevations, 93 of them for the elevations and 73 for AI options. On Python 3.10 without Blender, 406 pass and the 13 engine tests are skipped. No test calls the network. (On 8 December it was 130 tests, and 119 without Blender.)
- **Elevations:** every elevation of every building starting point and the L-shaped example, in both styles, looked at as pictures. A test checks hidden parts by brute force: at points along every drawn line, no face that covers the point is nearer than the line.
- **Render colours:** six wall colours rendered and the sunlit front wall measured against the picked colour, on 11 December 2026: within 10 degrees of hue (9.5 for a near-grey stone, at most 2.3 for the other five) and 0.04 of lightness.
- **DXF:** every drawing of every starting point, elevations included, is read back with ezdxf and audited with no errors. I have not opened them in AutoCAD or LibreCAD myself.
- **Browser:** every tab looked at in Chromium at 1920 x 1080 and 1440 x 900, with no console errors.
- **On GitHub:** since the repository went public on 8 December 2026 the workflow runs on every push. The tests that need no Blender pass on Linux and on Windows for Python 3.10, 3.11, 3.12 and 3.13, and the engine tests and a 20-variant evaluation pass on Linux with `bpy` 5.2.5.

## What has not been tested

- **The app has not been run by hand on Windows or macOS.** On Windows the rules, drawings, quantities, DXF and server tests pass on GitHub, but the launcher, finding Blender and the GPU set-up have never been run there, and nothing at all has been run on macOS. They are written carefully (paths with spaces, no shell assumptions). Reports welcome.
- **The Blender program itself** (as opposed to the `bpy` module) has not been run with this version.
- **GPU rendering** has not been tested; there was no GPU. The fallback to the CPU when no GPU is found has been tested. A GPU that fails part way through a render should also fall back, but I could not make that happen here.
- **Turntable videos** (they need ffmpeg) are not part of the automated runs. One was made through the app on Linux for the demo video, and it worked.
- **Browsers other than Chromium.**

## Limits

- Concept models. No structure is designed: girder, truss and pylon sizes are proportion rules, not calculations.
- Rule numbers come from the 2005 text of the National Building Code of India (Part 3), IRC:5-2015 and textbook rules of thumb. The 2016 code was withdrawn on 30 April 2026 and replaced by the National Building Construction Standards 2026, which I have not read. City bye-laws differ. [docs/RULES.md](docs/RULES.md) gives the source of every number and marks the rules of thumb. None of it is legal compliance.
- No setback, coverage or FSI numbers are built in, because they differ by city and plot size. You type them.
- Quantities are from the model geometry: no foundations, lintels, reinforcement or wastage. Not a bill of quantities for tendering.
- The Design tab makes one fixed room layout for buildings. Other layouts (an L-shaped house, your own rooms) mean writing the spec: see [docs/WRITING-A-SPEC.md](docs/WRITING-A-SPEC.md).
- Bridges are straight, level and of three types. No arch or suspension bridges, no curves, no gradients.
- One build runs at a time.

## How it works, in six lines

1. A design is one JSON spec in metres. The form makes it from a few sizes, or you write it ([docs/SPEC.md](docs/SPEC.md)).
2. Pure Python rules check it; errors stop a build.
3. Pure Python turns it into plans, elevations, DXF and quantities, so all of that works without Blender.
4. A local server runs Blender in the background, which builds the model from the same spec with plain meshes, no booleans.
5. The built model is measured against the spec: counts, sizes, ground contact and volumes.
6. Blender renders and exports, and everything lands in a dated build folder with a `report.json`.

More in [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

## Development

```
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt        # pytest and ezdxf, for the tests only
.venv/bin/python -m pytest
```

Engine tests need the `bpy` module (`pip install -r requirements-engine.txt`, Python 3.13) and are skipped without it. See [CONTRIBUTING.md](CONTRIBUTING.md) for the house rules and [CHANGELOG.md](CHANGELOG.md) for what changed.

The app's server uses only the Python standard library. It listens on 127.0.0.1 and makes no network calls, except when AI options are turned on with an access key: then it calls the model service named in `config.json`, and nothing else. three.js is included in `web/vendor` under its MIT licence.

## Licence

MIT. Copyright (c) 2026 Tenth Day Labs. See [LICENSE](LICENSE).
