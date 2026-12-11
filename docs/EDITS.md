# Edits and the 3D model in Python

Two pieces of the core that the browser screen (and later the Android app) build on:

- `shared/edits.py`: a small, closed set of typed edit operations on a building spec, with an edit log, undo and redo.
- `shared/solids.py`: the building as plain boxes and prisms, worked out in Python from the spec. No Blender.

Both are pure Python, standard library only. Bridges are not covered yet: edits on a bridge are refused, and `solids()` raises an error for one.

## How an edit works

```python
from shared import edits
result = edits.apply(spec, {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
```

`apply` never changes `spec`. It returns one of two shapes.

**Accepted**:

```json
{
 "ok": true,
 "op": {"op": "move_wall", "wall": "GF_E", "distance": 0.3},
 "spec": {"...": "the new spec"},
 "description": "Moved wall GF_E 0.30 m outward. The same face moved on every storey: F1_E.",
 "changed": ["GF_E", "F1_E", "GF_S", "GF_N", "GF_mid", "F1_S", "F1_N", "F1_mid", "GF_N.o1", "GF_N.o2",
             "F1_N.o1", "F1_N.o2", "footprint", "room:GF:Bedroom 1", "room:GF:Bath and utility",
             "room:F1:Bedroom 3", "room:F1:Bath and utility"],
 "issues": [],
 "new_issues": [],
 "notes": ["Wrote a stable id into 26 openings that had none.",
           "acceptance.footprint is now [10.53, 9.73].",
           "Marked the spec as custom: changing a field on the Design tab would rebuild it and drop this edit."]
}
```

- `op` is the operation as it was used, with lengths rounded to 1 mm.
- `changed` lists the ids of everything the edit changed (see [Element ids](#element-ids)).
- `issues` is the full rule check of the new spec, from `shared/rules.py`, with its levels, codes and wording.
- `new_issues` is the part of `issues` that was not there before the edit (a new finding, or the same finding with a new number).
- `notes` lists every change the edit made beyond what was asked: ids written into openings, acceptance numbers kept in step, the `custom` flag.

**Refused**:

```json
{
 "ok": false,
 "op": {"op": "move_wall", "wall": "GF_back1", "distance": 0.2},
 "error": "Wall GF_back1 would cut through the stair on GF.",
 "refusal": {"code": "stair_cut", "element": "GF_back1", "msg": "Wall GF_back1 would cut through the stair on GF."}
}
```

Nothing changes. `element` is the id the message is about.

### Refusal or finding

- **Refusal**: the operation cannot be carried out, or the new spec would fail a rule at level `error` that stops drawings, quantities or a build. The one exception is the plot setback rules (next point).
- **Accepted with findings**: the new spec is well formed, but a guideline warns, or a plot rule fails (a setback line crossed, coverage or FSI over the limit you typed). The edit is applied and the findings come back in `issues` and `new_issues`. A crossed setback keeps its level `error` from `shared/rules.py`, so a build stays blocked until it is fixed, but the edit is kept.
- If the spec already had an error before the edit, the edit is not refused for that same error.
- An interior wall that ends up standing in front of a door or window on another wall (for example after `move_wall`) is accepted, with the guideline finding `wall_at_opening` that names the wall and the opening. See docs/RULES.md.

Refusal codes (also in `edits.schema()["refusal_codes"]`):

| Code | When |
|---|---|
| `op` | Unknown operation name, missing or unknown field, wrong type, out of range, or zero after rounding. |
| `kind` | The spec is a bridge, or not a building. |
| `spec` | The spec fails the structure checks, or two walls, storeys or openings share an id. |
| `no_change` | The operation would not change anything. |
| `wall_missing`, `opening_missing`, `storey_missing` | No element with that id or name. |
| `wall_not_on_footprint` | An exterior wall that is not on a footprint edge cannot be moved. |
| `collinear_wall` | Another wall continues the moved wall in a straight line. |
| `outline_straight` | A room outline or the footprint runs along the moved wall and on past its end. |
| `corner_angle` | Walls meet at one point at two different angles, so the point cannot follow. |
| `wall_detached` | A wall would no longer meet the wall it ended on. |
| `wall_too_short` | A stretched wall would be under 0.3 m or turn round. |
| `opening_fit` | An opening needs 50 mm of wall at each end. |
| `opening_height` | An opening must stay 50 mm under the slab. |
| `opening_overlap` | Openings on one wall must be at least 50 mm apart. |
| `door_sill` | A door's sill must be 0. |
| `main_not_door` | Only a door can be the main door. |
| `stair_cut` | A wall would cut through a stair. |
| `stair_outside` | A stair would end up outside the footprint. |
| `ext_thickness` | Exterior walls stay 230 mm. |
| `rules` | Anything else the rules stop. The message is the rule's own. |

### Snapping

Every length in an operation is rounded to 1 mm before it is used. Nothing else is rounded. Points that move are kept to 1 micrometre, so a hand-written spec with finer numbers is not changed where the edit does not reach.

### Opening ids

Older specs have no id on openings. `rules.opening_ids(spec)` (also `edits.opening_ids`) gives each opening an id:

- its `id` field, if it has one;
- otherwise `<wall id>.o<n>`, where `n` counts the openings on that wall in list order, from 1. The first opening on `GF_S` is `GF_S.o1`.

Every accepted edit writes these ids into the spec it returns (and says so in `notes`), so the ids stay the same after later edits, including after an opening before them is removed. A new opening gets the first free `<wall id>.o<n>`. The rules give an error when two openings share an id. Old specs load and check exactly as before.

### Element ids

| Element | Id |
|---|---|
| Wall | its `id` |
| Opening | its id, as above |
| Storey (and its slab) | its `name` |
| Footprint (and plinth) | `footprint` |
| Room | `room:<storey>:<name>` |
| Stair | `stair:<storey>:<n>`, n counts the stairs on that storey from 1 |
| Roof (parapet, coping, gable end walls, roof planes) | `roof` |
| Paved apron | `site` |

## The operations

`edits.schema()` returns the full description as data: names, fields, types, units, limits, refusal codes, and the same thing as a JSON Schema under `json_schema`. That is the description to give any later tool. The examples below are run on the starting point "House, ground plus one".

### move_wall

| Field | Type | Meaning |
|---|---|---|
| `wall` | wall id | The wall to move. |
| `distance` | m, -20 to 20, not 0 | Square to the wall. Exterior walls: positive is outward. Interior walls: positive moves a wall that runs along y towards +x, and a wall that runs along x towards +y. |

- An **exterior** wall moves the whole face of the building: the footprint edge it sits on, and every wall on that edge on every storey. The footprint is shared by all storeys, so moving one storey's wall alone would leave the slabs out of step.
- An **interior** wall moves on its own storey only.
- Walls that meet the moved line at one end stretch or shrink: their end slides along their own line to the new line, so every corner stays closed and exterior walls stay in loop order. A moved wall whose end sits on another wall slides along that wall and must still meet it.
- Openings on a moved wall keep their offset. Openings on a stretched wall keep their place in space (their offset changes if the wall's start moved). If one no longer fits, the edit is refused.
- Room outlines and the footprint edge along the wall move with it.
- Stairs do not move. If a moved or stretched wall would cut through a stair, or a stair would be outside the footprint, the edit is refused.
- `acceptance.footprint` is updated when the footprint changes.

```json
{"op": "move_wall", "wall": "GF_E", "distance": 0.3}
```

"Moved wall GF_E 0.30 m outward. The same face moved on every storey: F1_E."

### add_opening

| Field | Type | Meaning |
|---|---|---|
| `wall` | wall id | |
| `offset` | m, 0 to 200 | From the wall's start point to the near edge. |
| `width`, `height` | m, 0.1 to 10 | Clear size. |
| `sill` | m, 0 to 10 | Bottom of the opening above the floor. 0 for a door. |
| `fill` | `door`, `window`, `vent`, `arch` | `arch` is an opening with no shutter. |
| `main` | true or false, optional | Doors only. |

Refused if it does not fit along the wall, is taller than the wall allows, or comes within 50 mm of another opening. `acceptance.window_count` or `door_count` goes up by one when present.

```json
{"op": "add_opening", "wall": "GF_back1", "offset": 0.2, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door"}
```

"Added a door 0.90 x 2.10 m on wall GF_back1, 0.20 m from its start (id GF_back1.o1)."

### move_opening

| Field | Type | Meaning |
|---|---|---|
| `opening` | opening id | |
| `offset` | m, 0 to 200 | New offset. Same fit rules as add_opening. |

```json
{"op": "move_opening", "opening": "GF_S.o2", "offset": 0.6}
```

"Moved opening GF_S.o2 to 0.60 m from the start of wall GF_S (was 0.50 m)."

### resize_opening

| Field | Type | Meaning |
|---|---|---|
| `opening` | opening id | |
| `width`, `height`, `sill` | m, optional | Give at least one. The near edge (offset) stays put. A door's sill stays 0. |

```json
{"op": "resize_opening", "opening": "GF_S.o3", "width": 1.8}
```

"Resized opening GF_S.o3 on wall GF_S: width 1.80 m (was 1.50 m)."

### remove_opening

| Field | Type | Meaning |
|---|---|---|
| `opening` | opening id | |

The wall is closed up. Acceptance counts go down by one when present.

```json
{"op": "remove_opening", "opening": "GF_E.o2"}
```

"Removed opening GF_E.o2 from wall GF_E."

### set_storey_height

| Field | Type | Meaning |
|---|---|---|
| `storey` | storey name | |
| `height` | m, 0.5 to 20 | Floor to floor. The slab keeps its thickness. |

Storeys above move up or down by the same amount. Refused if an opening on that storey would be taller than the new wall allows. Stairs on that storey are checked again by the rules (riser, tread, risers per flight) and come back as findings. `acceptance.height` moves with it when present.

```json
{"op": "set_storey_height", "storey": "GF", "height": 3.2}
```

"Set storey GF to 3.20 m floor to floor (was 3.00 m). Storeys above moved up 0.20 m."

### set_wall_thickness

| Field | Type | Meaning |
|---|---|---|
| `wall` | wall id | An interior wall. |
| `thickness` | m, 0.05 to 1.0 | |

Exterior walls are refused: the corners, the footprint offset and the slab edges are all worked out from the 230 mm exterior wall, in the engine and in the quantities. There is no operation to change a wall's type: an exterior wall must sit in its storey's loop.

```json
{"op": "set_wall_thickness", "wall": "GF_mid", "thickness": 0.23}
```

"Set wall GF_mid to 0.23 m thick (was 0.115 m)."

## The edit log

The log is plain JSON, kept by the server as `projects/<id>/edits.json`:

```json
{"format": "sheetzero-edit-log", "version": 2, "position": 1, "dropped": 0,
 "head": {"...": "the spec at the current position"},
 "entries": [{"n": 1, "kind": "edit", "op": {"...": "..."}, "description": "...", "changed": ["..."],
              "time": 1796960757.673,
              "patch": [{"path": ["walls", 1, "start", 0], "old": 10.0, "new": 10.3}, "..."]}]}
```

- `entries[:position]` are applied; the rest can be redone. A new edit drops the entries that could be redone.
- `head` is the one full copy of the spec, as it is at `position`.
- Each entry keeps only what it changed, in `patch`: the path to each changed value, with its value before (`old`) and after (`new`). A key or list item that did not exist on one side has no `old` or no `new`. Undo puts the `old` values back into `head`, redo the `new` ones, so both give back the earlier spec exactly (the same JSON, key for key and number for number, compared with `stable_dump`). A move of an exterior wall on "House, ground plus one" is about 1.3 KB; the first edit on a spec also writes the opening ids, about 3.5 KB.
- At most 200 entries are kept (`edits.MAX_ENTRIES`). When a new entry would make 201, the oldest is dropped and `dropped` counts it. Undo stops at the oldest entry still kept. The log view and the 3D model tab say when older entries were dropped.
- `kind` is `edit` for an operation, or `replace` when the spec was replaced in another way.
- Version 1 logs, written before 11 December 2026, kept the whole spec before and after each entry. They still load: they are turned into version 2 the first time they are read, and written back in version 2 on the next change.

Functions: `new_log()`, `log_apply(log, spec, op)` returns `(log, result)`, `undo(log, spec)`, `redo(log, spec)`, `sync(log, spec)`, `record(...)`, `log_view(log)` (the log without the stored spec and patches, for a screen; it also gives `limit` and `dropped`), `stable_dump(spec)` (the form specs are compared in), `diff(before, after)` and `patch(spec, changes, side)`.

`undo` and `redo` refuse when the spec is not the one the log expects. `sync` first records such an outside change as a `replace` entry, so it can be undone like any edit.

**Duplicating a design** copies its spec only. The copy starts with an empty edit log: its history begins at the spec it was copied from. The original keeps its own log.

## The 3D model in Python

```python
from shared import solids
sl = solids.solids(spec)          # list of solids
solids.volumes(sl)                # {"wall": 58.92, "slab": 28.35, ...}, cubic metres by kind
solids.bounds(sl)                 # [[min x, y, z], [max x, y, z]], scenery left out
```

Each solid:

```json
{"kind": "wall", "element": "GF_S", "storey": "GF", "shape": "box", "min": [-0.115, -0.115, 0.45], "max": [0.5, 0.115, 3.3]}
{"kind": "plinth", "element": "footprint", "shape": "prism",
 "base": [[-0.165, -0.165, 0.0], [10.165, -0.165, 0.0], [10.165, 9.665, 0.0], [-0.165, 9.665, 0.0]], "extrude": [0.0, 0.0, 0.45]}
```

A box is axis-aligned. A prism is a flat polygon `base` swept along `extrude`; it is used for walls that do not run along x or y, slabs on footprints that are not orthogonal, the plinth, parapet and coping strips, gable end walls and roof planes. Metres, Z up, in the spec's coordinates.

It follows `engine/building.py` exactly for walls (cells cut at every jamb, sill and head line, the loop-order corner rule), slabs (the same grid of cells, stair holes out), plinth, stairs, parapet, coping, gable end walls, roof planes and the paved apron. Wall cells are merged into larger boxes where they line up, so there are fewer solids than cells. Windows and doors are one box each, the opening's size at the frame depth (80 mm). The engine also builds frames, glass, sills, sunshades, the main door canopy and steps: those are not in this model.

## Server paths

| Method and path | Body | Returns |
|---|---|---|
| `GET /api/edits/schema` (also `/api/projects/<id>/edits/schema`) | | `edits.schema()` |
| `GET /api/projects/<id>/solids` | | `{"solids", "volumes", "bounds"}`. 400 for a bridge, or when the structure checks fail (as for quantities). |
| `POST /api/projects/<id>/edit` | one operation | 200: the accepted result without `spec`, plus `spec`, `log` (as `log_view`) and `model` (solids, volumes, bounds). 400: the refusal, plus `log`. |
| `POST /api/projects/<id>/undo` | | 200: `{"ok", "description", "entry", "issues", "spec", "log", "model"}`. 400: `{"ok": false, "error": "Nothing to undo.", "log"}`. |
| `POST /api/projects/<id>/redo` | | The same as undo. |
| `GET /api/projects/<id>/edits` | | `log_view` of the log. |

The spec and the log are written together, under the server lock.

**What a PUT does to the log.** Saving a spec with `PUT /api/projects/<id>` still works as before. When it changes the spec, the server adds a `replace` entry, "Spec replaced", that undo can step back over. A PUT that changes nothing adds nothing. If `spec.json` was changed on disk (for example by "Reload from disk" after a hand edit), the next edit, undo, redo or PUT first records that as "Spec changed outside the edit log".

## Measured against the quantities

`tests/test_solids.py` compares the wall and slab volumes from `solids.volumes()` with the same lines in `shared/quantities.py`, within 1 percent, on every building starting point, the hand-written L-shape, 48 random valid designs, and after each kind of edit. `tests/test_edits.py` does the same after random edits on random designs.

One known gap: an opening on an exterior wall that ends less than 115 mm (half the wall) from the wall's end. The rules allow 50 mm. The engine then builds wall cells past the wall's own end, above and below the opening, and the quantities take the whole opening out. Solids follow the engine. On a 10 by 9.5 m single-storey house, a 0.6 m vent 50 mm from the end gives 0.043 cubic metres (0.14 percent) more wall in the model than in the quantities.
