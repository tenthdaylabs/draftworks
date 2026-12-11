# The spec

Every design is one JSON file, `projects/<id>/spec.json`. The browser form, the Spec tab, the command line and the engine all read and write this same file.

- Units are **metres** and degrees, always. The feet-and-inches switch in the app only changes what you see and type.
- **Z is up.** A building's front is its `y = 0` side. A bridge runs along `+x`, centred on `y = 0`.
- Fields marked *optional* can be left out. Unknown fields are kept and ignored.
- The rules in [RULES.md](RULES.md) check every field before a build. A spec with errors is saved but not built.

## Building

```json
{
 "kind": "building",
 "name": "House, ground plus one",
 "units": "m",
 "footprint": [[0, 0], [10, 0], [10, 9.5], [0, 9.5]],
 "storeys": [
  {"name": "GF", "elevation": 0.45, "height": 3.0, "slab_thickness": 0.15},
  {"name": "F1", "elevation": 3.45, "height": 3.0, "slab_thickness": 0.15}
 ],
 "walls": [
  {"id": "GF_S", "storey": "GF", "start": [0, 0], "end": [10, 0], "type": "ext"},
  {"id": "GF_E", "storey": "GF", "start": [10, 0], "end": [10, 9.5], "type": "ext"},
  {"id": "GF_N", "storey": "GF", "start": [10, 9.5], "end": [0, 9.5], "type": "ext"},
  {"id": "GF_W", "storey": "GF", "start": [0, 9.5], "end": [0, 0], "type": "ext"},
  {"id": "GF_mid", "storey": "GF", "start": [0, 4.56], "end": [10, 4.56], "type": "int"}
 ],
 "openings": [
  {"wall": "GF_S", "offset": 2.5, "width": 1.0, "height": 2.1, "sill": 0, "fill": {"type": "door", "main": true}},
  {"wall": "GF_S", "offset": 0.5, "width": 1.5, "height": 1.2, "sill": 0.9, "fill": {"type": "window"}}
 ],
 "rooms": [
  {"storey": "GF", "name": "Living", "usage": "habitable", "polygon": [[0, 0], [6, 0], [6, 4.56], [0, 4.56]]}
 ],
 "stairs": [
  {"storey": "GF", "type": "dogleg", "origin": [3.6, 5.76], "size": [2.8, 3.59]}
 ],
 "roof": {"type": "flat", "parapet_height": 1.0, "overhang": 0.5, "pitch": 25},
 "finish": {"wall": "#E6E9E4", "accent": "#4F6D7A", "sunshades": true},
 "plot": {"width": 13, "depth": 15, "origin": [-1.5, -2.115],
          "setbacks": {"front": 2, "rear": 1.5, "left": 1, "right": 1},
          "road": "front", "limits": {"coverage": null, "fsi": null}},
 "acceptance": {"storey_count": 2, "window_count": 17, "door_count": 8,
                "footprint": [10.23, 9.73], "ground_contact": true}
}
```

This is cut down to fit, so it gives one guideline warning (window area: most windows were left out). Run `python sheetzero.py new house_g1 house.json` for the full spec of a starting point, or look at [`examples/l-shaped-house.json`](../examples/l-shaped-house.json), which was written by hand.

### Top level

| Field | Type | Meaning |
|---|---|---|
| `kind` | `"building"` | Required. |
| `name` | text | Shown in the app and in the title block of every drawing. |
| `units` | `"m"` | Always metres. Kept for readers. |
| `params` | object, *optional* | The size fields the form used. Written by the app. When you change a field on the Design tab, the whole spec is made again from `params`, so hand edits are lost (the app warns you). |
| `custom` | true, *optional* | Set when the spec was edited or pasted on the Spec tab. |
| `footprint` | list of `[x, y]` | Outline of the building on **wall centre lines**, at least three corners, edges must not cross. Exterior walls of 230 mm sit on this line, so the outer face is 115 mm outside it. Any simple polygon works for the walls; slabs get stair holes only when every edge runs along x or y (rectangles, L, T and U shapes). |
| `storeys` | list | From the ground up. |
| `walls` | list | Every wall on every storey. |
| `openings` | list, *optional* | Doors, windows, ventilators and plain openings, each on one wall. |
| `rooms` | list, *optional* | Used for names and areas on plans, carpet areas and room rules. |
| `stairs` | list, *optional* | Dog-leg stairs. |
| `roof` | object, *optional* | Flat with parapet (default) or gable. |
| `finish` | object, *optional* | Colours and the elevation kit: sunshades, floor bands, the door canopy and steps. |
| `plot` | object, *optional* | Plot, setbacks and limits. Gives the site plan and the plot checks. |
| `acceptance` | object, *optional* | What the built model is measured against. |

### `storeys[]`

| Field | Type | Meaning |
|---|---|---|
| `name` | text | Unique, for example `GF`, `F1`. Walls, rooms and stairs refer to it. |
| `elevation` | m | Floor level above ground. The first storey's elevation is the plinth height. Each next storey must start at `elevation + height` of the one below. |
| `height` | m | Floor to floor, 0.5 to 20. |
| `slab_thickness` | m, *optional* | Default 0.15. The slab sits at the top of the storey, so clear height is `height - slab_thickness`. |

### `walls[]`

| Field | Type | Meaning |
|---|---|---|
| `id` | text | Unique across the whole spec. |
| `storey` | text | Name of a storey. |
| `start`, `end` | `[x, y]` | Centre line, at least 0.3 m long. |
| `type` | `"ext"` or `"int"` | Exterior walls are 230 mm, interior 115 mm, unless `thickness` is given. **Exterior walls on a storey must be listed in loop order**: each starts where the one before it ended, and the last ends where the first starts. That is how corners close with no overlap. |
| `thickness` | m, *optional* | 0.05 to 1.0. |
| `colour` | colour, *optional* | A feature wall: this wall's own colour, `#RRGGBB`. Without it the wall takes `finish.wall`. The edit operation only gives exterior walls a colour. |

### `openings[]`

| Field | Type | Meaning |
|---|---|---|
| `id` | text, *optional* | Unique. When left out, the opening's id is `<wall id>.o<n>`, where n counts the openings on that wall in list order, from 1. Edits write these ids in. See [EDITS.md](EDITS.md). |
| `wall` | text | Wall id. |
| `offset` | m | From the wall's `start` along the wall to the near edge of the opening. Leave at least 50 mm at each end. |
| `width`, `height` | m | Clear opening. |
| `sill` | m, *optional* | Height of the bottom above the floor. 0 for doors. |
| `fill.type` | `door`, `window`, `vent`, `arch` | `arch` is an opening with no shutter. |
| `fill.main` | true, *optional* | The main door: wider guideline, a canopy and steps down to the ground. |

### `rooms[]`

| Field | Type | Meaning |
|---|---|---|
| `storey` | text | Storey name. |
| `name` | text | Shown on the plan. |
| `usage` | `habitable`, `kitchen`, `wet`, `circulation`, `other` | Picks the room rules. `wet` is a bathroom or toilet. |
| `polygon` | list of `[x, y]` | On wall centre lines. The app works out the clear area inside the walls. |

### `stairs[]`

| Field | Type | Meaning |
|---|---|---|
| `storey` | text | The storey the stair starts on. It climbs that storey's height. |
| `type` | `"dogleg"` | Two flights side by side with a landing at the far end. |
| `origin` | `[x, y]` | Corner of the stair box with the smallest x and y. The first flight starts here and climbs towards +y. |
| `size` | `[width, depth]` | The stair box. Each flight is `(width - 0.1) / 2` wide. The slab above gets a hole this size. |
| `riser` | m, *optional* | Target riser, default 0.165. The count is rounded to an even number. |

### `roof`

| Field | Type | Meaning |
|---|---|---|
| `type` | `flat` or `gable` | Gable needs a rectangular footprint. The ridge runs along the longer side. |
| `parapet_height` | m | Flat roofs, 0 to 5. 0 for no parapet. Default 1.0. The parapet is 150 mm thick, built on the outer edge, with a 60 mm coping on top. |
| `overhang` | m | Gable eaves overhang, default 0.5. |
| `pitch` | degrees | Gable pitch, 5 to 60, default 25. |

### `finish`

The look of the building. Every field is optional, and a spec without them builds, draws and counts as it always did. The edit operations in [EDITS.md](EDITS.md#the-look) change all of it, one checked step at a time.

| Field | Type | Meaning |
|---|---|---|
| `wall` | colour | The walls, gable end walls and the parapet. Default `#E6E9E4`. |
| `accent` | colour | The trim: plinth, slabs, coping, sills, sunshades, the door canopy and floor bands. Default `#4F6D7A`. |
| `colours` | object | A colour for any other part, by part name: `plinth`, `slab`, `band`, `parapet`, `coping`, `sill`, `sunshade`, `frame` (window frames), `door`, `door_frame`, `canopy`, `steps`, `roof` (gable roof planes). A part left out follows the wall or trim colour, or has its own default. The list, with what each part covers, is `look.PARTS` in `shared/look.py` and `parts` in `edits.schema()`. |
| `sunshades` | true or false | Sunshades over outside windows (not ventilators). Default true. |
| `sunshade_depth` | m, 0.2 to 1.2 | How far a sunshade projects from the wall face. Default 0.5. |
| `bands` | object | Projecting floor bands: `{"on", "height", "projection"}`. Off by default; height 0.3 m (0.075 to 0.6), projection 0.075 m (0.025 to 0.3). One band runs round the outer wall face at each upper floor, centred on the slab edge below that floor. |
| `canopy` | object | The canopy over the main door: `{"on", "depth", "side_overhang"}`. On by default; depth 1.2 m (0.3 to 3), 0.5 m past the door at each side (0 to 2). 100 mm thick, 150 mm above the door head. |
| `steps` | object | The entrance steps down from the main door: `{"tread", "side_overhang"}`. Tread 0.3 m (0.25 to 0.45) below a 0.6 m landing, 0.4 m past the door at each side (0 to 1.5). The number of steps comes from the plinth height, at most 160 mm a step. |

Colours are written `#RRGGBB`, for example `#2F5545`. The rules refuse anything else. Glass, interior stairs and the paving round the building keep fixed colours.

```json
"finish": {"wall": "#E2DFD6", "accent": "#2F5545", "sunshades": true, "sunshade_depth": 0.6,
           "colours": {"frame": "#F1F0EA", "door": "#2B4237"},
           "bands": {"on": true, "height": 0.3, "projection": 0.075},
           "canopy": {"on": true, "depth": 1.8, "side_overhang": 0.5}}
```

### `plot`

| Field | Type | Meaning |
|---|---|---|
| `width`, `depth` | m | Plot size along x and y. |
| `origin` | `[x, y]` | The plot's front-left corner in building coordinates. The form places the building on the front setback line, centred between the side setbacks. |
| `setbacks` | `{front, rear, left, right}` | In metres. **No numbers are built in.** Type your city's. |
| `road` | `front`, `rear`, `left`, `right` | Where the road is drawn on the site plan. |
| `limits` | `{coverage, fsi}` | Optional. Coverage in percent, FSI as a ratio. Left as `null`, they are computed and shown but not checked. |

### `acceptance`

What the built model is measured against. The form fills it in. All fields are optional.

| Field | Checked against |
|---|---|
| `storey_count` | Storeys with a slab in the model. |
| `window_count`, `door_count` | Window and door objects in the model. Vents count as windows. |
| `footprint` | `[x, y]` size of the walls, outer face to outer face, within 50 mm. |
| `height` | Overall height, within 100 mm. |
| `ground_contact` | The lowest point is within 350 mm of ground level. |

Every building build also compares the mesh volume of the walls and of the slabs (and of the floor bands, when they are on) with the quantities worked out in Python, within 1 percent. You do not need to ask for that.

## Bridge

```json
{
 "kind": "bridge",
 "name": "Two-lane girder flyover",
 "units": "m",
 "type": "girder",
 "spans": [25, 30, 25],
 "lanes": 2,
 "carriageway": 7.5,
 "footpath": 1.5,
 "barrier": 0.45,
 "clearance": 5.5,
 "crossing": "road",
 "deck": {"thickness": 0.25},
 "piers": {"type": "hammerhead"},
 "girders": {"count": 5, "depth": 1.2, "width": 0.5},
 "acceptance": {"total_length": 80, "deck_width": 11.4, "span_count": 3, "min_clearance": 5.5, "ground_contact": true}
}
```

| Field | Type | Meaning |
|---|---|---|
| `kind` | `"bridge"` | Required. |
| `name` | text | As for buildings. |
| `type` | `girder`, `truss`, `cable_stayed` | |
| `spans` | list of m | Each from 3 to 1000 m, at most 30. A cable-stayed bridge needs exactly three: side, main, side. |
| `lanes` | whole number | 1 to 12. |
| `carriageway` | m | Kerb to kerb. The form uses the IRC:5 width for the lane count. |
| `footpath` | m | Each side. 0 for none. |
| `barrier` | m | Crash barrier width each side, default 0.45. Deck width is `carriageway + 2 x footpath + 2 x barrier`. |
| `clearance` | m | Ground (or river bed) to the underside of the deck structure. |
| `crossing` | `road`, `river`, `rail` | Picks the clearance guideline and what is drawn underneath. |
| `deck.thickness` | m | Deck slab, default 0.25. |
| `piers.type` | `hammerhead`, `twin`, `wall` | Single column with a cap, two columns with a cap, or a wall pier. Not used on cable-stayed bridges, which stand on their pylons. |
| `girders` | `{count, depth, width}` | Girder and cable-stayed types. Count 1 to 30. |
| `truss` | `{depth, panel, pattern}` | Truss type. Warren pattern, panel length 1 to 50 m and at most half the span. |
| `cable` | `{pylon_height, cables_per_side}` | Cable-stayed type. Pylon height above the deck. Each pylon carries `cables_per_side` stays on each side, in two planes. |
| `acceptance` | object | `total_length`, `deck_width`, `span_count`, `min_clearance`, `ground_contact`. Every bridge build also compares the deck mesh volume with the Python quantity, within 1 percent. |
