"""The look of a building: colours for each part, a feature wall colour, ready palettes and the
elevation kit (sunshades, parapet, floor bands, the main door canopy and steps). Pure Python, data only.

Everything here has a default that gives the building exactly as it was built before these keys
existed. The engine (engine/building.py), the Python solids (shared/solids.py), the rules
(shared/rules.py) and the edit operations (shared/edits.py) all read the look through this module.

Where the look lives in the spec:
  finish.wall, finish.accent   the wall colour and the trim colour (the Design tab's two fields)
  finish.colours               {part: "#RRGGBB"} for any other part that has its own colour
  walls[].colour               a feature wall's own colour
  finish.sunshades             true or false, finish.sunshade_depth in metres
  finish.bands                 {"on", "height", "projection"}
  finish.canopy                {"on", "depth", "side_overhang"}
  finish.steps                 {"tread", "side_overhang"}
  roof.parapet_height          flat roofs
"""
import re

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

# The parts a person can colour, in the order a screen lists them. "follows" names the part whose
# colour is used when this one has none of its own; "default" is the colour when neither is set.
PARTS = [
    {"name": "wall", "label": "Walls", "default": "#E6E9E4", "follows": None,
     "doc": "Every wall face, the gable end walls, and the parapet unless it has its own colour. Stored as finish.wall."},
    {"name": "accent", "label": "Trim (accent)", "default": "#4F6D7A", "follows": None,
     "doc": "The trim colour: plinth, slab edges, coping, sills, sunshades, canopy and floor bands use it unless they have "
            "their own colour. Stored as finish.accent."},
    {"name": "plinth", "label": "Plinth", "default": None, "follows": "accent", "doc": "The base the building stands on."},
    {"name": "slab", "label": "Slab edges", "default": None, "follows": "accent", "doc": "The floor and roof slabs."},
    {"name": "band", "label": "Floor bands", "default": None, "follows": "accent", "doc": "The projecting bands at each upper floor."},
    {"name": "parapet", "label": "Parapet", "default": None, "follows": "wall", "doc": "The low wall round a flat roof."},
    {"name": "coping", "label": "Coping", "default": None, "follows": "accent", "doc": "The cap on top of the parapet."},
    {"name": "sill", "label": "Window sills", "default": None, "follows": "accent", "doc": "The sill under each outside window."},
    {"name": "sunshade", "label": "Sunshades", "default": None, "follows": "accent", "doc": "The shades over outside windows."},
    {"name": "frame", "label": "Window frames", "default": "#F3F3EF", "follows": None, "doc": "Window and ventilator frames."},
    {"name": "door", "label": "Doors", "default": "#4E5A63", "follows": None, "doc": "Door leaves."},
    {"name": "door_frame", "label": "Door frames", "default": None, "follows": "frame",
     "doc": "Door frames. They follow the window frames unless set."},
    {"name": "canopy", "label": "Door canopy", "default": None, "follows": "accent", "doc": "The canopy over the main door."},
    {"name": "steps", "label": "Entrance steps", "default": "#B9B9B4", "follows": None, "doc": "The steps up to the main door."},
    {"name": "roof", "label": "Roof", "default": "#55606B", "follows": None, "doc": "The roof planes of a gable roof."},
]
PART = {p["name"]: p for p in PARTS}
PART_NAMES = [p["name"] for p in PARTS]
TOP_KEYS = {"wall": "wall", "accent": "accent"}       # parts stored at the top of finish, not in finish.colours

# Fixed colours for parts a person does not colour. The same as the engine's materials (engine/core.py, MATS),
# except glass, which the live view draws opaque, so it gets a mid blue that reads as glass.
FIXED = {"stair": "#B9B9B4", "glass": "#8DB3C7", "site": "#A3A7A6"}

# Elevation kit: defaults (the sizes the engine used before they could be set) and limits.
SUNSHADE_DEPTH = 0.5
CANOPY = {"on": True, "depth": 1.2, "side_overhang": 0.5}
BANDS = {"on": False, "height": 0.3, "projection": 0.075}
STEPS = {"tread": 0.3, "side_overhang": 0.4}
CANOPY_THICKNESS = 0.1       # the slab of the canopy, 150 mm above the door head
SUNSHADE_THICKNESS = 0.08    # 80 mm above the window head
LIMITS = {
    "sunshade_depth": (0.2, 1.2),
    "parapet_height": (0.0, 5.0),        # the structure limits shared/rules.py already had
    "band_height": (0.075, 0.6),
    "band_projection": (0.025, 0.3),
    "canopy_depth": (0.3, 3.0),
    "canopy_side_overhang": (0.0, 2.0),
    "step_tread": (0.25, 0.45),
    "step_side_overhang": (0.0, 1.5),
}

# Ready palettes. Plain data. No red and no yellow (tests/test_palette.py checks every colour here).
PALETTES = [
    {"id": "standard", "name": "Pale grey and slate",
     "description": "The colours every new design starts with.",
     "colours": {"wall": "#E6E9E4", "accent": "#4F6D7A", "frame": "#F3F3EF", "door": "#4E5A63", "steps": "#B9B9B4", "roof": "#55606B"}},
    {"id": "slate_white", "name": "Slate and white",
     "description": "Near white walls with dark slate trim and doors.",
     "colours": {"wall": "#F2F3F1", "accent": "#3F4C57", "frame": "#FAFAF8", "door": "#36424C", "steps": "#BCBFBC", "roof": "#3F4A54"}},
    {"id": "green_stone", "name": "Deep green and stone",
     "description": "Stone walls, deep green trim, doors and roof.",
     "colours": {"wall": "#E2DFD6", "accent": "#2F5545", "frame": "#F1F0EA", "door": "#2B4237", "steps": "#B3B0A7", "roof": "#3B5045"}},
    {"id": "sand_charcoal", "name": "Sand and charcoal",
     "description": "Soft sand walls with charcoal trim and doors.",
     "colours": {"wall": "#DDD8CE", "accent": "#3A3D40", "frame": "#EEECE6", "door": "#313437", "steps": "#B2ADA4", "roof": "#3E4246"}},
    {"id": "sea_blue", "name": "Sea blue and white",
     "description": "Cool white walls with a clear blue trim.",
     "colours": {"wall": "#EDF1F3", "accent": "#2D6688", "frame": "#FAFBFB", "door": "#24506A", "steps": "#BAC1C5", "roof": "#335670"}},
    {"id": "sage_grey", "name": "Sage and pale grey",
     "description": "Quiet sage trim on pale grey green walls.",
     "colours": {"wall": "#E3E8E1", "accent": "#748C7B", "frame": "#F4F6F2", "door": "#4B5F52", "steps": "#B7BCB5", "roof": "#56685C"}},
    {"id": "teal_concrete", "name": "Teal and concrete",
     "description": "Concrete grey walls with a deep teal trim.",
     "colours": {"wall": "#D5D8D5", "accent": "#1F6A66", "frame": "#ECEEEC", "door": "#1E4B48", "steps": "#A8ABA8", "roof": "#2E5351"}},
    {"id": "graphite_mist", "name": "Graphite and mist",
     "description": "Misty blue grey walls with graphite trim, for a darker look.",
     "colours": {"wall": "#CDD3D7", "accent": "#2E3338", "frame": "#E9ECEE", "door": "#2A2F34", "steps": "#A6ACB0", "roof": "#33393F"}},
]
PALETTE = {p["id"]: p for p in PALETTES}


def is_colour(v):
    return isinstance(v, str) and bool(HEX.match(v))


def norm(v):
    """A colour as the spec keeps it: #RRGGBB in capitals."""
    return v.upper()


def finish_of(spec):
    f = spec.get("finish")
    return f if isinstance(f, dict) else {}


def own(spec, part):
    """The colour set on this part in the spec, or None."""
    f = finish_of(spec)
    if part in TOP_KEYS:
        v = f.get(TOP_KEYS[part])
    else:
        c = f.get("colours")
        v = c.get(part) if isinstance(c, dict) else None
    return norm(v) if is_colour(v) else None


def colour(spec, part):
    """The colour a part is drawn in: its own, else the part it follows, else its default."""
    seen = 0
    while part and seen < 5:
        v = own(spec, part)
        if v:
            return v
        p = PART[part]
        if p["default"]:
            return p["default"]
        part = p["follows"]
        seen += 1
    raise ValueError("no colour for %s" % part)


def colours(spec):
    """Every part's resolved colour."""
    return {p: colour(spec, p) for p in PART_NAMES}


def wall_colour(spec, w):
    """The colour of one wall: its own (a feature wall), else the wall colour."""
    v = w.get("colour")
    return norm(v) if is_colour(v) else colour(spec, "wall")


def previous_wall(spec, w):
    """The exterior wall before w in its storey's loop (the one that ends where w starts), or None. Exterior walls own the
    corner at their start, so the end of that corner shows on the previous wall's face."""
    if w.get("type") != "ext":
        return None
    a = w.get("start")
    for x in spec.get("walls", []):
        if x is not w and x.get("type") == "ext" and x.get("storey") == w.get("storey") and isinstance(x.get("end"), list) \
                and abs(x["end"][0] - a[0]) <= 1e-3 and abs(x["end"][1] - a[1]) <= 1e-3:
            return x
    return None


def sunshades(spec):
    """(on, depth)."""
    f = finish_of(spec)
    d = f.get("sunshade_depth")
    return bool(f.get("sunshades", True)), float(d) if _n(d) else SUNSHADE_DEPTH


def _merged(spec, key, base):
    v = finish_of(spec).get(key)
    out = dict(base)
    if isinstance(v, dict):
        for k in base:
            if k in v and (isinstance(v[k], bool) if isinstance(base[k], bool) else _n(v[k])):
                out[k] = v[k]
    return out


def bands(spec):
    return _merged(spec, "bands", BANDS)


def canopy(spec):
    return _merged(spec, "canopy", CANOPY)


def steps(spec):
    return _merged(spec, "steps", STEPS)


def _n(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and v == v


def band_levels(spec):
    """(storey name, z0, z1) of each floor band: one at each upper floor, centred on the edge of the slab under that floor.
    The band carries the name of the storey whose slab it wraps (the storey below the floor), as the slab does."""
    b = bands(spec)
    if not b["on"]:
        return []
    out = []
    st = spec["storeys"]
    for below, x in zip(st, st[1:]):
        th = below.get("slab_thickness", 0.15)
        zc = x["elevation"] - th / 2
        out.append((below["name"], zc - b["height"] / 2, zc + b["height"] / 2))
    return out


def carry(old, new):
    """Keep the look of `old` on a spec `new` that the Design tab rebuilt from its fields. The fields already hold the
    wall and trim colours, sunshades on or off and the parapet height; this keeps the rest: part colours, sunshade
    depth, bands, canopy, steps, and feature wall colours on walls whose id is still there. Changes `new` in place
    and returns it."""
    if not isinstance(old, dict) or not isinstance(new, dict) or new.get("kind") != "building":
        return new
    fo = finish_of(old)
    if fo:
        fn = new.setdefault("finish", {})
        for k in ("colours", "sunshade_depth", "bands", "canopy", "steps"):
            if k in fo:
                fn[k] = fo[k]
    feature = {w.get("id"): w["colour"] for w in old.get("walls", []) if isinstance(w, dict) and "colour" in w}
    for w in new.get("walls", []):
        if w.get("id") in feature:
            w["colour"] = feature[w["id"]]
    return new


def summary(spec):
    """Everything a screen needs to show and change the look, worked out here so the screen needs no colour rules."""
    roof = spec.get("roof") if isinstance(spec.get("roof"), dict) else {}
    flat = roof.get("type", "flat") != "gable"
    walls = {o.get("wall") for o in spec.get("openings", []) if (o.get("fill") or {}).get("type") == "door" and (o.get("fill") or {}).get("main")}
    main = any(w.get("type") == "ext" and w.get("id") in walls for w in spec.get("walls", []))
    on, depth = sunshades(spec)
    def has_own(p):          # a colour of its own that "back to default" would change
        v = own(spec, p["name"])
        return v is not None and not (p["name"] in TOP_KEYS and v == p["default"])

    return {"parts": [{"name": p["name"], "label": p["label"], "doc": p["doc"], "colour": colour(spec, p["name"]),
                       "own": has_own(p), "follows": p["follows"],
                       "shown": flat is False or p["name"] != "roof"} for p in PARTS],
            "palettes": [{"id": p["id"], "name": p["name"], "description": p["description"], "colours": dict(p["colours"])} for p in PALETTES],
            "walls": {w["id"]: wall_colour(spec, w) for w in spec.get("walls", []) if isinstance(w, dict) and "id" in w},
            "feature_walls": sorted(w["id"] for w in spec.get("walls", []) if isinstance(w, dict) and is_colour(w.get("colour"))),
            "sunshades": {"on": on, "depth": depth},
            "parapet": {"flat": flat, "height": roof.get("parapet_height", 1.0) if flat else None},
            "bands": dict(bands(spec), upper_floors=max(0, len(spec.get("storeys", [])) - 1)),
            "canopy": dict(canopy(spec), main_door=main),
            "steps": dict(steps(spec), main_door=main),
            "limits": {k: list(v) for k, v in LIMITS.items()}}
