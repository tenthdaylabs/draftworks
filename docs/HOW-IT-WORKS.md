# How it works

## In six lines

1. A design is one JSON spec in metres (`projects/<id>/spec.json`). The form makes it from a few size fields, or you write it.
2. `shared/rules.py` checks it. Errors stop a build; guidelines warn.
3. `shared/drawings.py`, `shared/dxf.py` and `shared/quantities.py` turn the spec into plans, a site plan or an elevation (SVG and DXF) and concept quantities. Pure Python, so this is instant and needs no Blender.
4. The local server starts Blender in the background with `engine/build.py`, which builds the model from the same spec with plain meshes (no booleans).
5. `engine/checks.py` measures the built model and compares it with the spec: counts, sizes, ground contact, and the mesh volume of walls, slabs or deck against the Python quantities.
6. Blender renders stills, exports GLB, and writes everything into a dated build folder with `report.json`.

## Parts

```
server/server.py     local web server and build queue. Standard library only. Listens on 127.0.0.1.
web/                 the browser app. Plain JavaScript modules, no build step. three.js is in web/vendor.
shared/              pure Python, no Blender:
  rules.py             validation (structure first, then the rules in docs/RULES.md)
  generate.py          size fields -> full spec, and the starting points
  geom.py              polygon helpers (offsets, point in polygon, grid cells for slabs)
  drawings.py          SVG plans, site plan, bridge elevation, title block
  dxf.py               the same drawings as ASCII DXF (R12)
  quantities.py        concept quantities, door and window schedule, rough cost, CSV
  solids.py            the building as plain boxes and prisms, the same geometry the engine builds
  edits.py             typed edit operations, the edit log, undo and redo (see docs/EDITS.md)
  look.py              the look: part colours, ready palettes, the elevation kit sizes and their defaults
  units.py             metres and feet-and-inches
  blender.py           finds Blender on Windows, macOS and Linux
  outputs.py           writes drawings and quantities into a folder
engine/              runs inside Blender 5.2:
  build.py             entry point: build, check, export, render, write report.json
  building.py          storeys, walls with openings, slabs, stairs, roof
  bridge.py            deck, girders, truss, pylons and cables, piers, abutments
  core.py              mesh helpers, materials, lights, camera, render, GPU set-up and fallback
  checks.py            acceptance checks on the built scene
sheetzero.py        command line
scripts/evaluate.py  builds many designs through the real engine and writes a dated report
tests/               pytest. Engine tests run only where bpy can be imported.
```

## Why the model and the quantities agree

The quantities are not measured from the model; they are worked out in Python from the spec, the same way the engine builds it. Then every build measures the model and compares:

- **Walls.** Each wall is a grid of cells cut at every jamb, sill and head line, with the cells inside openings left out (`core.grid_solid`). Exterior walls run from half a wall thickness before their start point to half a thickness before their end, so the loop closes with no overlap at the corners. Python works out the same volume: length x clear height x thickness, minus each opening. Interior walls run into the walls they meet; that overlap is counted in the wall-by-wall volume and taken out again for the net brickwork figure.
- **Slabs.** The footprint, offset to the outer face of the walls, is split into a grid of cells, with the stair holes left out (`geom.grid_cells`, `core.grid_slab`). Python adds up the same cells.
- **Deck.** Deck slab, wearing course on the carriageway and raised footpaths.

Blender's `bmesh.calc_volume` gives the volume of each closed mesh. The check passes when the two agree within 1 percent. In the evaluation run of 8 December 2026 the largest gap over 94 checks was 0.005 cubic metres.

Things the quantities leave out: plinth fill, foundations, lintels, sunshades, stair concrete, reinforcement, wastage. Plaster is both faces of every wall on the centre-line length, with openings out and no jambs.

## Coordinates and conventions

- Metres, Z up. Building front at `y = 0`. Bridges along `+x`, centred on `y = 0`.
- Every Blender object carries a custom property `kind` (wall, slab, window, door, plinth, parapet, coping, stair, roof, deck, barrier, marking, girder, pier, pylon, cable, truss, abutment, context, ground). Checks, export and the 3D viewer rely on it. `context` is scenery (river, approach roads, paved apron) and is not counted in sizes or in where the viewer points the camera.
- The GLB export leaves out the ground plane. The viewer draws its own.

## Rendering and the GPU

Cycles renders on the GPU when one is found (OptiX, CUDA, HIP, oneAPI or Metal, in that order). If none is found, or GPU set-up throws, or a GPU render fails part way, the build switches to the CPU and says so in `report.json` (`render.note`), on the Renders tab and in the Activity log. Set `"gpu": false` in `config.json` to always use the CPU.

Draft quality is 960 x 540 at 24 samples; standard 1600 x 900 at 64; final 1920 x 1080 at 160. A turntable video needs ffmpeg on the PATH (or its path in `config.json`).

## Finding Blender

In this order: the `SHEETZERO_BLENDER` environment variable, `"blender"` in `config.json`, the usual install folders (`Program Files\Blender Foundation\*` on Windows, `/Applications/Blender.app` on macOS, `/opt`, `/snap/bin`, `/usr/bin` and Flatpak on Linux), the PATH, and last the `bpy` module in the Python that runs the app. `python sheetzero.py blender` shows what was found.

## The build folder

```
projects/<id>/builds/<yyyymmdd-hhmmss>/
  spec.json          the spec as it was built
  report.json        checks, stats, quantities, render settings, timings, any error
  model.glb          the 3D model
  model.blend        Blender file (when asked for)
  render_*.png       stills
  turntable.mp4      when asked for
  drawings/*.svg     plans, site plan or elevation
  drawings/*.dxf     the same as DXF
  quantities.csv     concept quantities
  quantities.json
```
