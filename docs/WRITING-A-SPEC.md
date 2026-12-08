# Writing a spec without the form

The size fields on the Design tab cover the usual cases: a rectangular house with a fixed room layout, or a straight bridge. For anything else, such as an L-shaped house, your own room layout or odd window sizes, write the spec yourself. It is one JSON file. [SPEC.md](SPEC.md) lists every field.

Whichever way you write it, **the app's own rule check decides whether it is accepted.** A spec with errors is never built.

## Three ways in

1. **Start from a starting point.** `python draftworks.py new house_g1 my-house.json` writes a full spec. Edit it in any text editor, then check it with `python draftworks.py validate my-house.json`.
2. **Edit in the app.** Open a design, go to the Spec tab, press "Edit this spec", change the JSON and press Save spec. The rule check on the right updates as you type.
3. **Paste one.** On the Spec tab press "Paste a spec" and paste the JSON. The rule check runs as you paste. When there are no errors you can "Replace this design" or "Save as a new design". Code fences (three backticks) around the JSON are fine; the app strips them.

## Tips for writing one by hand

- Draw it on squared paper first, in metres, with the front of the building along the bottom (`y = 0`).
- Walls go on **centre lines**. Rooms are drawn on the same centre lines; the app works out the clear size inside the walls.
- List the exterior walls of each storey **in loop order**, going round the building. Each wall starts where the last one ended. Going anticlockwise (front, right side, back, left side) is the usual way.
- An opening's `offset` is measured from the wall's `start` point. If a wall runs from right to left, the offset counts from the right.
- Every storey needs its own walls. Copy the ground floor walls and change the storey name and the ids.
- Give every wall a unique id. A pattern like `GF_e1`, `F1_e1` keeps them apart.
- Put the stair on the lower storey of the two it joins. The slab above gets a hole the size of the stair box.
- Check often. `python draftworks.py validate` prints every error with the wall or room it is about.

[`examples/l-shaped-house.json`](../examples/l-shaped-house.json) is a two-storey L-shaped house written this way. It passes every rule and builds.

## A prompt you can give any assistant

The app does not call any model or online service. If you use a chat assistant, copy the prompt below, fill in the last part, and paste the answer into "Paste a spec". The assistant can get things wrong. The rule check, not the assistant, decides whether the spec is used, and you should still look at the plan before you trust it.

```text
Write a design spec for Draftworks, a concept 3D design tool. Reply with one JSON object only, no explanation.

Format rules:
- Units are metres. Z is up. The building front is the y = 0 side. All coordinates are [x, y].
- Top level for a building: "kind": "building", "name", "units": "m", "footprint", "storeys", "walls",
  "openings", "rooms", "stairs", "roof", "finish", "acceptance".
- "footprint": the building outline on wall centre lines, a simple polygon, corners in order.
- "storeys": from the ground up. Each {"name", "elevation", "height", "slab_thickness": 0.15}.
  The first elevation is the plinth (0.45). Each next storey starts at the previous elevation + height.
- "walls": every wall of every storey. Each {"id" (unique), "storey", "start": [x, y], "end": [x, y],
  "type": "ext" or "int"}. Exterior walls are 0.23 m, interior 0.115 m, centred on the line.
  The exterior walls of each storey must be listed in loop order around the footprint:
  each wall starts exactly where the previous one ended, and the last ends where the first starts.
  Interior walls start and end on another wall's centre line.
- "openings": each {"wall": wall id, "offset": distance from the wall's start to the near edge,
  "width", "height", "sill", "fill": {"type": "door" | "window" | "vent" | "arch"}}.
  The main entrance door also has "main": true. Keep 0.05 m of wall at each end and between openings.
  Doors: sill 0, height 2.1. Windows: sill 0.9, height 1.2. The opening must be at least 0.05 m
  lower than the storey height minus the slab thickness.
- "rooms": each {"storey", "name", "usage": "habitable" | "kitchen" | "wet" | "circulation" | "other",
  "polygon": corners on wall centre lines}.
- "stairs": each {"storey": the lower storey, "type": "dogleg", "origin": [x, y] (smallest x and y corner),
  "size": [width, depth]}. Width about 2.3 m or more, depth about 3.5 m or more for a 3 m storey.
  No stair on the top storey.
- "roof": {"type": "flat", "parapet_height": 1.0} or {"type": "gable", "pitch": 25, "overhang": 0.5}
  (gable only on a rectangle).
- "finish": {"wall": "#E6E9E4", "accent": "#4F6D7A", "sunshades": true}.
- Optional "plot": {"width", "depth", "origin": [x, y] of the plot's front-left corner,
  "setbacks": {"front", "rear", "left", "right"}, "road": "front", "limits": {"coverage": null, "fsi": null}}.
  The outer face of the walls (0.115 m outside the footprint) must stay inside the setback lines.
- "acceptance": {"storey_count": number of storeys, "window_count": number of window and vent openings,
  "door_count": number of door openings, "ground_contact": true}.

Guidelines to follow where you can (the tool warns otherwise): habitable rooms at least 9.5 sq m and
2.4 m wide inside the walls, kitchen at least 5.0 sq m and 1.8 m wide, bathroom at least 1.8 sq m and
1.2 m wide, clear storey height at least 2.75 m, windows at least one tenth of each habitable room's
floor area, stair flights at least 1.0 m wide.

For a bridge instead, use: {"kind": "bridge", "name", "units": "m", "type": "girder" | "truss" |
"cable_stayed", "spans": [metres...], "lanes", "carriageway" (7.5 for two lanes, plus 3.5 per extra
lane, 4.25 for one), "footpath": 1.5, "barrier": 0.45, "clearance", "crossing": "road" | "river" |
"rail", "deck": {"thickness": 0.25}, "piers": {"type": "hammerhead" | "twin" | "wall"},
"girders": {"count", "depth", "width": 0.5} for girder and cable_stayed, "truss": {"depth", "panel",
"pattern": "warren"} for truss, "cable": {"pylon_height", "cables_per_side"} for cable_stayed
(exactly three spans), "acceptance": {"total_length", "deck_width", "span_count", "min_clearance",
"ground_contact": true}}.

What I want:
<describe it here: kind, overall size, floors, rooms and their rough sizes, where the entrance is,
plot size and setbacks if you know them>
```

If the rule check shows errors, paste them back to the assistant and ask it to fix only those. Most first attempts fail on walls that are not in loop order or openings that do not fit their wall.
