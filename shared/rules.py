"""Spec validation. Pure Python, no Blender.

Errors block a build. Warnings ("guidelines") are shown but do not block.
Every number below is listed in docs/RULES.md with where it comes from. Where a number is
from a code, the clause is named next to it. The rest are rules of thumb for concept work.
None of this is legal compliance: local bye-laws differ by city and plot size.
"""
import math

from . import look
from .geom import (is_orthogonal, offset_polygon, on_segment, poly_area, poly_bbox,  # noqa: F401
                   simple_polygon)

WALL_T = {"ext": 0.23, "int": 0.115}
USAGES = ("habitable", "kitchen", "wet", "circulation", "other")
FILLS = ("door", "window", "vent", "arch")
BRIDGE_TYPES = ("girder", "truss", "cable_stayed")
CROSSINGS = ("road", "river", "rail")
PIERS = ("hammerhead", "twin", "wall")
SIDES = ("front", "rear", "left", "right")

# Guideline numbers. Source for each is in docs/RULES.md.
G = {
    "habitable_height": 2.75,   # NBC Part 3, 12.2.1
    "plinth": 0.45,             # NBC Part 3, 12.1.1
    "habitable_area": 9.5,      # NBC Part 3, 12.2.2
    "habitable_width": 2.4,     # NBC Part 3, 12.2.2
    "kitchen_area": 5.0,        # NBC Part 3, 12.3.2 (with a separate dining area)
    "kitchen_width": 1.8,       # NBC Part 3, 12.3.2
    "bath_area": 1.8,           # NBC Part 3, 12.4.2
    "bath_width": 1.2,          # NBC Part 3, 12.4.2
    "parapet_min": 1.0,         # NBC Part 3, 12.11
    "parapet_max": 1.2,         # NBC Part 3, 12.11
    "stair_width": 1.0,         # NBC Part 3, 12.18.1.1 (a), residential dwellings
    "riser_max": 0.19,          # NBC Part 3, 12.18.1.3
    "tread_min": 0.25,          # NBC Part 3, 12.18.1.2
    "risers_per_flight": 12,    # NBC Part 3, 12.18.1.3
    "main_door_width": 0.9,     # NBC Part 3, Annex D, D-3.3.1 (accessible door clear width)
    "door_width": 0.75,         # rule of thumb (bathroom doors)
    "door_height": 2.0,         # Model Building Bye-laws summary, Table 4.2 (2.2 m on plots over 50 sq m)
    "window_ratio": 0.10,       # NBC Part 3, 15.1.2 (a), the lowest of its climate figures
    "window_ratio_kitchen": 0.125,  # NBC Part 3, 15.1.2 Note 3: 25 percent more for a kitchen
    "footpath_min": 1.5,        # IRC:5-2015, 104.3.6
    "clear_road": 5.5,          # IRC:5-2015, 104.4.2.1 (urban; 5.0 m non-urban)
    "clear_rail": 6.5,          # rule of thumb, see docs/RULES.md
    "wall_into_opening": 0.05,  # rule of thumb, see docs/RULES.md
    "clear_river": 1.5,         # IRC:5-2015, 106.8.2 top row, but measured from the ground here
}


def _issue(out, level, code, msg, where=""):
    out.append({"level": level, "code": code, "msg": msg, "where": where})


def wall_len(w):
    return math.dist(w["start"], w["end"])


def wall_t(w):
    return float(w.get("thickness") or WALL_T.get(w.get("type", "int"), 0.115))


def validate(spec):
    """Returns a list of issues: {level: error|warn, code, msg, where}."""
    out = []
    if not isinstance(spec, dict):
        _issue(out, "error", "spec", "The spec must be a JSON object.")
        return out
    kind = spec.get("kind")
    if kind == "building":
        if _structure_building(spec, out):
            _building(spec, out)
            _plot(spec, out)
    elif kind == "bridge":
        if _structure_bridge(spec, out):
            _bridge(spec, out)
    else:
        _issue(out, "error", "kind", "The design needs a kind: building or bridge.")
    return out


def errors(spec):
    return [i for i in validate(spec) if i["level"] == "error"]


# ---------------------------------------------------------------- structure
def _num(v, lo=None, hi=None, integer=False):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return False
    if integer and int(v) != v:
        return False
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _pt(v):
    return isinstance(v, (list, tuple)) and len(v) == 2 and all(_num(c, -1e4, 1e4) for c in v)


def _list_of_dicts(s, key, out, need=False):
    v = s.get(key, [] if not need else None)
    if not isinstance(v, list) or any(not isinstance(x, dict) for x in v):
        _issue(out, "error", "structure", "\"%s\" must be a list of objects." % key, key)
        return None
    return v


def _structure_building(s, out):
    n0 = len(out)
    st = _list_of_dicts(s, "storeys", out, need=True)
    if st is not None:
        if not st:
            _issue(out, "error", "storeys", "Add at least one storey.")
        if len(st) > 60:
            _issue(out, "error", "storeys", "%d storeys is more than this tool handles (60)." % len(st))
        for i, x in enumerate(st):
            where = "storey %d" % (i + 1)
            if not isinstance(x.get("name"), str) or not x.get("name"):
                _issue(out, "error", "structure", "Every storey needs a name, like GF or F1.", where)
            for k, lo, hi in (("elevation", -10, 400), ("height", 0.5, 20)):
                if not _num(x.get(k), lo, hi):
                    _issue(out, "error", "storey_" + k, "Storey %s must be a number from %g to %g m." % (k, lo, hi), x.get("name") or where)
            if "slab_thickness" in x and not _num(x["slab_thickness"], 0.05, 1.0):
                _issue(out, "error", "structure", "Slab thickness must be a number from 0.05 to 1.0 m.", x.get("name") or where)
    fp = s.get("footprint")
    if not isinstance(fp, list) or len(fp) < 3 or not all(_pt(q) for q in fp):
        _issue(out, "error", "footprint", "The footprint needs at least three corners, each [x, y] in metres.")
    elif not simple_polygon(fp):
        _issue(out, "error", "footprint", "The footprint edges cross each other or enclose no area.")
    else:
        x0, y0, x1, y1 = poly_bbox(fp)
        if x1 - x0 > 200 or y1 - y0 > 200:
            _issue(out, "error", "footprint", "The footprint is over 200 m across. This tool is for houses and small blocks.")
        if x1 - x0 < 2 or y1 - y0 < 2:
            _issue(out, "error", "footprint", "The footprint is under 2 m across.")
    walls = _list_of_dicts(s, "walls", out)
    for i, w in enumerate(walls or []):
        where = str(w.get("id") or "wall %d" % (i + 1))
        if not isinstance(w.get("id"), str) or not isinstance(w.get("storey"), str):
            _issue(out, "error", "structure", "Every wall needs an id and a storey name.", where)
        if not _pt(w.get("start")) or not _pt(w.get("end")):
            _issue(out, "error", "structure", "Wall start and end must be [x, y] in metres.", where)
        if w.get("type", "int") not in ("ext", "int"):
            _issue(out, "error", "structure", "Wall type must be ext or int.", where)
        if "thickness" in w and not _num(w["thickness"], 0.05, 1.0):
            _issue(out, "error", "structure", "Wall thickness must be from 0.05 to 1.0 m.", where)
        if "colour" in w and not look.is_colour(w["colour"]):
            _issue(out, "error", "colour", "Wall colour must be written #RRGGBB, for example #E6E9E4. Got %s." % _shown(w["colour"]), where)
    ops = _list_of_dicts(s, "openings", out)
    for i, o in enumerate(ops or []):
        where = "opening %d" % (i + 1)
        if not isinstance(o.get("wall"), str):
            _issue(out, "error", "structure", "Every opening needs the id of its wall.", where)
        for k, lo in (("offset", -100), ("width", 0.05), ("height", 0.05)):
            if not _num(o.get(k), lo, 100):
                _issue(out, "error", "structure", "Opening %s must be a number in metres." % k, where)
        if "sill" in o and not _num(o["sill"], 0, 50):
            _issue(out, "error", "structure", "Opening sill must be zero or more.", where)
        if "id" in o and (not isinstance(o["id"], str) or not o["id"]):
            _issue(out, "error", "structure", "An opening id must be a non-empty text.", where)
        f = o.get("fill", {"type": "window"})
        if not isinstance(f, dict) or f.get("type", "window") not in FILLS:
            _issue(out, "error", "structure", "Opening fill type must be one of: %s." % ", ".join(FILLS), where)
    rooms = _list_of_dicts(s, "rooms", out)
    for i, r in enumerate(rooms or []):
        where = str(r.get("name") or "room %d" % (i + 1))
        p = r.get("polygon")
        if not isinstance(p, list) or len(p) < 3 or not all(_pt(q) for q in p):
            _issue(out, "error", "structure", "A room polygon needs at least three [x, y] corners.", where)
        if r.get("usage", "habitable") not in USAGES:
            _issue(out, "error", "structure", "Room usage must be one of: %s." % ", ".join(USAGES), where)
    stairs = _list_of_dicts(s, "stairs", out)
    for i, x in enumerate(stairs or []):
        if not _pt(x.get("origin")) or not (isinstance(x.get("size"), list) and len(x["size"]) == 2 and all(_num(c, 0.5, 30) for c in x["size"])):
            _issue(out, "error", "structure", "A stair needs origin [x, y] and size [width, depth] in metres (each 0.5 to 30).", "stair %d" % (i + 1))
        if "riser" in x and not _num(x["riser"], 0.1, 0.3):
            _issue(out, "error", "structure", "Stair riser must be from 0.10 to 0.30 m.", "stair %d" % (i + 1))
    roof = s.get("roof", {})
    if not isinstance(roof, dict) or roof.get("type", "flat") not in ("flat", "gable"):
        _issue(out, "error", "structure", "Roof type must be flat or gable.", "roof")
    else:
        if "parapet_height" in roof and not _num(roof["parapet_height"], 0, 5):
            _issue(out, "error", "structure", "Parapet height must be from 0 to 5 m.", "roof")
        if "pitch" in roof and not _num(roof["pitch"], 5, 60):
            _issue(out, "error", "structure", "Roof pitch must be from 5 to 60 degrees.", "roof")
        if "overhang" in roof and not _num(roof["overhang"], 0, 3):
            _issue(out, "error", "structure", "Roof overhang must be from 0 to 3 m.", "roof")
    _structure_finish(s, out)
    if "plot" in s and s["plot"] is not None:
        pl = s["plot"]
        if not isinstance(pl, dict) or not _num(pl.get("width"), 1, 2000) or not _num(pl.get("depth"), 1, 2000):
            _issue(out, "error", "structure", "Plot needs width and depth in metres.", "plot")
        else:
            if "origin" in pl and not _pt(pl["origin"]):
                _issue(out, "error", "structure", "Plot origin must be [x, y].", "plot")
            sb = pl.get("setbacks", {})
            if not isinstance(sb, dict) or any(not _num(sb.get(k, 0), 0, 500) for k in SIDES):
                _issue(out, "error", "structure", "Setbacks must be numbers of zero or more.", "plot")
            if pl.get("road", "front") not in SIDES:
                _issue(out, "error", "structure", "Road side must be front, rear, left or right.", "plot")
            lim = pl.get("limits") or {}
            if not isinstance(lim, dict) or any(lim.get(k) is not None and not _num(lim[k], 0, 100000) for k in ("coverage", "fsi")):
                _issue(out, "error", "structure", "Coverage and FSI limits must be numbers, or left out.", "plot")
    return len(out) == n0


def _shown(v):
    t = repr(v) if not isinstance(v, str) else '"%s"' % v
    return t if len(t) <= 40 else t[:37] + "..."


def _range(out, v, key, label, where):
    lo, hi = look.LIMITS[key]
    if not _num(v, lo, hi):
        _issue(out, "error", "finish", "%s must be a number from %g to %g m." % (label, lo, hi), where)


def _structure_finish(s, out):
    """The look: colours and the elevation kit. Limits are in shared/look.py and docs/RULES.md."""
    if "finish" not in s or s["finish"] is None:
        return
    f = s["finish"]
    if not isinstance(f, dict):
        _issue(out, "error", "finish", "\"finish\" must be an object.", "finish")
        return
    for k in ("wall", "accent"):
        if k in f and not look.is_colour(f[k]):
            _issue(out, "error", "colour", "The %s colour must be written #RRGGBB, for example #E6E9E4. Got %s."
                   % ("wall" if k == "wall" else "trim (accent)", _shown(f[k])), "finish")
    c = f.get("colours")
    if c is not None:
        if not isinstance(c, dict):
            _issue(out, "error", "finish", "finish.colours must be an object of part names and colours.", "finish")
        else:
            for k, v in c.items():
                if k not in look.PART or k in look.TOP_KEYS:
                    _issue(out, "error", "finish", "finish.colours has an unknown part %s. Parts: %s." % (_shown(k), ", ".join(
                        p for p in look.PART_NAMES if p not in look.TOP_KEYS)), "finish")
                elif not look.is_colour(v):
                    _issue(out, "error", "colour", "The colour of %s must be written #RRGGBB, for example #E6E9E4. Got %s."
                           % (look.PART[k]["label"].lower(), _shown(v)), "finish")
    if "sunshades" in f and not isinstance(f["sunshades"], bool):
        _issue(out, "error", "finish", "finish.sunshades must be true or false.", "finish")
    if "sunshade_depth" in f:
        _range(out, f["sunshade_depth"], "sunshade_depth", "Sunshade depth", "finish")
    for key, fields in (("bands", (("height", "band_height", "Band height"), ("projection", "band_projection", "Band projection"))),
                        ("canopy", (("depth", "canopy_depth", "Canopy depth"), ("side_overhang", "canopy_side_overhang", "Canopy side overhang"))),
                        ("steps", (("tread", "step_tread", "Step tread"), ("side_overhang", "step_side_overhang", "Step side overhang")))):
        if key not in f:
            continue
        v = f[key]
        if not isinstance(v, dict):
            _issue(out, "error", "finish", "finish.%s must be an object." % key, "finish")
            continue
        if "on" in v and not isinstance(v["on"], bool):
            _issue(out, "error", "finish", "finish.%s.on must be true or false." % key, "finish")
        for k, lk, label in fields:
            if k in v:
                _range(out, v[k], lk, label, "finish")


def _structure_bridge(s, out):
    n0 = len(out)
    spans = s.get("spans")
    if not isinstance(spans, list) or not spans or not all(_num(x) and x > 0 for x in spans):
        _issue(out, "error", "spans", "Give at least one span, each longer than zero.")
    elif len(spans) > 30 or max(spans) > 1000:
        _issue(out, "error", "spans", "Keep to 30 spans or fewer, each up to 1000 m.")
    elif min(spans) < 3:
        _issue(out, "error", "spans", "A span under 3 m is a culvert, not a bridge.")
    if s.get("type", "girder") not in BRIDGE_TYPES:
        _issue(out, "error", "type", "Bridge type must be girder, truss or cable_stayed.")
    if not _num(s.get("lanes", 2), 1, 12, integer=True):
        _issue(out, "error", "lanes", "Lanes must be a whole number from 1 to 12.")
    for k, lo, hi in (("carriageway", 2.0, 60), ("footpath", 0, 6), ("barrier", 0.2, 1.5), ("clearance", 0.5, 80)):
        if k in s and not _num(s[k], lo, hi):
            _issue(out, "error", "structure", "%s must be a number from %g to %g m." % (k.capitalize(), lo, hi), k)
    if s.get("crossing", "road") not in CROSSINGS:
        _issue(out, "error", "structure", "Crossing must be road, river or rail.", "crossing")
    if (s.get("piers") or {}).get("type", "hammerhead") not in PIERS:
        _issue(out, "error", "structure", "Pier type must be hammerhead, twin or wall.", "piers")
    dk = (s.get("deck") or {}).get("thickness", 0.25)
    if not _num(dk, 0.1, 2):
        _issue(out, "error", "structure", "Deck thickness must be from 0.1 to 2 m.", "deck")
    t = s.get("type", "girder")
    if t in ("girder", "cable_stayed"):
        g = s.get("girders")
        if not isinstance(g, dict) or not _num(g.get("count"), 1, 30, integer=True) or not _num(g.get("depth"), 0.2, 15) \
                or not _num(g.get("width", 0.5), 0.1, 5):
            _issue(out, "error", "structure", "Girders need count (1 to 30), depth and width in metres.", "girders")
    if t == "truss":
        tr = s.get("truss")
        if not isinstance(tr, dict) or not _num(tr.get("depth"), 1, 40) or not _num(tr.get("panel"), 1, 50):
            _issue(out, "error", "structure", "A truss needs depth (1 to 40 m) and panel length (1 to 50 m).", "truss")
    if t == "cable_stayed":
        c = s.get("cable")
        if not isinstance(c, dict) or not _num(c.get("pylon_height"), 5, 400) or not _num(c.get("cables_per_side"), 1, 60, integer=True):
            _issue(out, "error", "structure", "A cable-stayed bridge needs pylon_height and cables_per_side.", "cable")
    return len(out) == n0


# ---------------------------------------------------------------- building rules
def wall_on_edge(spec, storey, a, b):
    """Half thickness of the thickest wall whose centre line covers the room edge a..b on this storey."""
    best = 0.0
    for w in spec.get("walls", []):
        if w.get("storey") != storey:
            continue
        if on_segment(a, w["start"], w["end"], 1e-3) and on_segment(b, w["start"], w["end"], 1e-3):
            best = max(best, wall_t(w) / 2)
    return best


def room_clear(spec, r):
    """Clear (carpet) polygon of a room: its polygon pulled in by half the thickness of each wall it sits on.
    Room polygons are drawn on wall centre lines."""
    p = r["polygon"]
    n = len(p)
    ds = [-wall_on_edge(spec, r.get("storey"), p[i], p[(i + 1) % n]) for i in range(n)]
    return offset_polygon(p, ds)


def room_clear_size(spec, r):
    c = room_clear(spec, r)
    x0, y0, x1, y1 = poly_bbox(c)
    return poly_area(c), min(x1 - x0, y1 - y0)


def opening_ids(spec):
    """One id per opening, in list order: its "id" field if it has one, else <wall id>.o<n>,
    where n counts the openings on that wall in list order, from 1. Older specs have no ids."""
    out = []
    count = {}
    for o in (spec.get("openings") or []) if isinstance(spec, dict) else []:
        w = o.get("wall") if isinstance(o, dict) else None
        count[w] = count.get(w, 0) + 1
        if isinstance(o, dict) and isinstance(o.get("id"), str) and o["id"]:
            out.append(o["id"])
        else:
            out.append("%s.o%d" % (w, count[w]))
    return out


def opening_centre(w, o):
    L = wall_len(w) or 1.0
    t = (o["offset"] + o["width"] / 2) / L
    return [w["start"][0] + (w["end"][0] - w["start"][0]) * t, w["start"][1] + (w["end"][1] - w["start"][1]) * t]


def room_window_area(spec, r):
    """Total window and vent area on the walls that bound this room (opening centre on a room edge)."""
    walls = {w["id"]: w for w in spec.get("walls", []) if w.get("storey") == r.get("storey")}
    p = r["polygon"]
    total = 0.0
    for o in spec.get("openings", []):
        w = walls.get(o.get("wall"))
        if not w or (o.get("fill") or {}).get("type", "window") not in ("window", "vent"):
            continue
        c = opening_centre(w, o)
        if any(on_segment(c, p[i], p[(i + 1) % len(p)], 1e-3) for i in range(len(p))):
            total += o["width"] * o["height"]
    return total


def walls_of_opening(spec):
    """Opening id -> the id of the wall it is on."""
    return {oid: o.get("wall") for oid, o in zip(opening_ids(spec), spec.get("openings") or [])}


def walls_at_openings(spec):
    """(interior wall id, opening id) for every interior wall that meets or crosses another wall on its storey
    inside the span of an opening on that wall. The span of the interior wall along the other wall is its own
    thickness, widened for a wall that meets at a slant. A wall face that reaches 50 mm or less into the opening
    is left alone (a door frame beside a partition); its centre line inside the opening always counts. Exterior walls are left out: they meet at the corners,
    and an opening needs 50 mm of wall there anyway."""
    walls = [w for w in spec.get("walls", []) if isinstance(w, dict)]
    found = []
    for oid, o in zip(opening_ids(spec), spec.get("openings") or []):
        X = next((w for w in walls if w.get("id") == o.get("wall")), None)
        if X is None:
            continue
        L = wall_len(X)
        if L <= 0:
            continue
        ux, uy = (X["end"][0] - X["start"][0]) / L, (X["end"][1] - X["start"][1]) / L
        a, b = o["offset"], o["offset"] + o["width"]
        for W in walls:
            if W is X or W.get("type") == "ext" or W.get("storey") != X.get("storey"):
                continue
            Lw = wall_len(W)
            if Lw <= 0:
                continue
            vx, vy = (W["end"][0] - W["start"][0]) / Lw, (W["end"][1] - W["start"][1]) / Lw
            sin = ux * vy - uy * vx
            if abs(sin) < 1e-6:
                continue                                    # parallel: never crosses
            dx, dy = W["start"][0] - X["start"][0], W["start"][1] - X["start"][1]
            t = (dx * vy - dy * vx) / sin                   # along X, from its start
            s_ = (dx * uy - dy * ux) / sin                  # along W, from its start
            if not (-1e-3 <= t <= L + 1e-3 and -1e-3 <= s_ <= Lw + 1e-3):
                continue
            half = wall_t(W) / 2 / abs(sin)
            overlap = min(b, t + half) - max(a, t - half)
            if a + 1e-3 < t < b - 1e-3 or overlap > G["wall_into_opening"] + 1e-6:
                found.append((W["id"], oid))
    return found


def outer_footprint(spec):
    """Footprint at the outer face of the exterior walls (walls are centred on the footprint line)."""
    return offset_polygon(spec["footprint"], WALL_T["ext"] / 2)


def _building(s, out):
    storeys = s["storeys"]
    fp = s["footprint"]
    names = {}
    for i, st in enumerate(storeys):
        if st["name"] in names:
            _issue(out, "error", "storey_name", "Two storeys share the name %s." % st["name"], st["name"])
        names[st["name"]] = st
        clear = st["height"] - st.get("slab_thickness", 0.15)
        if clear <= 0.5:
            _issue(out, "error", "storey_height", "The slab is thicker than the storey is high.", st["name"])
        elif clear < G["habitable_height"] - 1e-6:
            _issue(out, "warn", "storey_height", "Clear height %.2f m is under the %.2f m guideline for habitable rooms."
                   % (clear, G["habitable_height"]), st["name"])
        if i:
            prev = storeys[i - 1]
            top = prev["elevation"] + prev["height"]
            if st["elevation"] < top - 1e-3:
                _issue(out, "error", "storey_order", "Storey %s starts below the top of %s. List storeys from the ground up, stacked."
                       % (st["name"], prev["name"]), st["name"])
            elif st["elevation"] > top + 1e-3:
                _issue(out, "warn", "storey_gap", "There is a %.2f m gap between %s and %s." % (st["elevation"] - top, prev["name"], st["name"]), st["name"])
    if storeys[0]["elevation"] < G["plinth"] - 1e-6:
        _issue(out, "warn", "plinth", "Plinth is %.2f m. The guideline minimum is %.2f m above ground."
               % (storeys[0]["elevation"], G["plinth"]), storeys[0]["name"])
    if storeys[0]["elevation"] < 0:
        _issue(out, "error", "plinth", "The ground floor is below ground level. Basements are not supported.", storeys[0]["name"])
    walls = {}
    for w in s.get("walls", []):
        if w["id"] in walls:
            _issue(out, "error", "wall_id", "Two walls share the id %s." % w["id"], w["id"])
        walls[w["id"]] = w
        if w["storey"] not in names:
            _issue(out, "error", "wall_storey", "Wall %s points at a storey that does not exist." % w["id"], w["id"])
        if wall_len(w) < 0.3:
            _issue(out, "error", "wall_len", "Wall %s is shorter than 0.3 m." % w["id"], w["id"])
    for st in storeys:
        ext = [w for w in s.get("walls", []) if w["storey"] == st["name"] and w.get("type") == "ext"]
        for k, w in enumerate(ext):
            nxt = ext[(k + 1) % len(ext)]
            if math.dist(w["end"], nxt["start"]) > 1e-3:
                _issue(out, "error", "wall_loop", "Exterior walls on %s must run in loop order: wall %s ends where %s starts."
                       % (st["name"], w["id"], nxt["id"]), st["name"])
                break
    seen = set()
    for oid in opening_ids(s):
        if oid in seen:
            _issue(out, "error", "opening_id", "Two openings share the id %s." % oid, oid)
        seen.add(oid)
    per_wall = {}
    for i, o in enumerate(s.get("openings", [])):
        w = walls.get(o["wall"])
        tag = "opening %d on %s" % (i + 1, o["wall"])
        if not w:
            _issue(out, "error", "opening_wall", "An opening points at wall %s, which does not exist." % o["wall"], tag)
            continue
        L = wall_len(w)
        st = names.get(w["storey"], {})
        H = st.get("height", 3.0) - st.get("slab_thickness", 0.15)
        if o["offset"] < 0.05 or o["offset"] + o["width"] > L - 0.05:
            _issue(out, "error", "opening_fit", "The opening does not fit in wall %s (wall is %.2f m long)." % (o["wall"], L), tag)
        if o.get("sill", 0) + o["height"] > H - 0.05:
            _issue(out, "error", "opening_height", "The opening is taller than wall %s allows." % o["wall"], tag)
        for a, b in per_wall.get(o["wall"], []):
            if o["offset"] < b + 0.05 and o["offset"] + o["width"] > a - 0.05:
                _issue(out, "error", "opening_overlap", "Two openings overlap on wall %s." % o["wall"], tag)
        per_wall.setdefault(o["wall"], []).append((o["offset"], o["offset"] + o["width"]))
        f = (o.get("fill") or {}).get("type", "window")
        if f == "door":
            main = (o.get("fill") or {}).get("main")
            mn = G["main_door_width"] if main else G["door_width"]
            if o["width"] < mn - 1e-6:
                _issue(out, "warn", "door_width", "%s is %.2f m wide. Guideline minimum is %.2f m."
                       % ("Main door" if main else "Door", o["width"], mn), tag)
            if o["height"] < G["door_height"] - 1e-6:
                _issue(out, "warn", "door_height", "Door is %.2f m high. Guideline minimum is %.1f m." % (o["height"], G["door_height"]), tag)
    for wid, oid in walls_at_openings(s):
        _issue(out, "warn", "wall_at_opening", "Interior wall %s meets wall %s where opening %s is, so it stands in front of that opening."
               % (wid, walls_of_opening(s)[oid], oid), oid)
    for r in s.get("rooms", []):
        tag = "%s (%s)" % (r.get("name", "room"), r.get("storey", ""))
        if r.get("storey") not in names:
            _issue(out, "error", "room_storey", "Room %s points at a storey that does not exist." % r.get("name", ""), tag)
            continue
        if not simple_polygon(r["polygon"]):
            _issue(out, "error", "room_polygon", "The room outline crosses itself or has no area.", tag)
            continue
        a, wmin = room_clear_size(s, r)
        u = r.get("usage", "habitable")
        if u in ("habitable", "kitchen") and a > 0:
            need = G["window_ratio_kitchen" if u == "kitchen" else "window_ratio"]
            win = room_window_area(s, r)
            if win < need * a - 1e-6:
                _issue(out, "warn", "window_area", "Windows give %.2f sq m, which is %.0f%% of the floor. Guideline is at least %.1f%% (%.2f sq m)."
                       % (win, 100 * win / a, 100 * need, need * a), tag)
        if u == "habitable":
            if a < G["habitable_area"] - 1e-6:
                _issue(out, "warn", "room_area", "%.1f sq m clear is under the %.1f sq m guideline for a habitable room." % (a, G["habitable_area"]), tag)
            if wmin < G["habitable_width"] - 1e-6:
                _issue(out, "warn", "room_width", "%.2f m clear width is under the %.1f m guideline." % (wmin, G["habitable_width"]), tag)
        elif u == "kitchen":
            if a < G["kitchen_area"] - 1e-6:
                _issue(out, "warn", "kitchen_area", "%.1f sq m clear is under the %.1f sq m guideline for a kitchen." % (a, G["kitchen_area"]), tag)
            if wmin < G["kitchen_width"] - 1e-6:
                _issue(out, "warn", "kitchen_width", "%.2f m clear width is under the %.1f m guideline for a kitchen." % (wmin, G["kitchen_width"]), tag)
        elif u == "wet":
            if a < G["bath_area"] - 1e-6:
                _issue(out, "warn", "bath_area", "%.1f sq m clear is under the %.1f sq m guideline for a bathroom." % (a, G["bath_area"]), tag)
            if wmin < G["bath_width"] - 1e-6:
                _issue(out, "warn", "bath_width", "%.2f m clear width is under the %.1f m guideline for a bathroom." % (wmin, G["bath_width"]), tag)
    ofp = outer_footprint(s)
    x0, y0, x1, y1 = poly_bbox(ofp)
    for st in s.get("stairs", []):
        sto = names.get(st.get("storey"))
        if not sto:
            _issue(out, "error", "stair_storey", "A stair points at a storey that does not exist.")
            continue
        tag = "stair (%s)" % st.get("storey")
        ox, oy = st["origin"]
        w, d = st["size"]
        if ox < x0 or oy < y0 or ox + w > x1 or oy + d > y1:
            _issue(out, "error", "stair_fit", "The stair sits outside the footprint.", tag)
        if sto is storeys[-1]:
            _issue(out, "warn", "stair_top", "A stair on the top storey leads to the roof. It cuts a hole in the roof slab.", tag)
        g = stair_geometry(st, sto["height"])
        if g["flight_width"] < G["stair_width"] - 1e-6:
            _issue(out, "warn", "stair_width", "Flight is %.2f m wide. Guideline for houses and flats is %.1f m." % (g["flight_width"], G["stair_width"]), tag)
        if g["riser"] > G["riser_max"] + 1e-6:
            _issue(out, "warn", "stair_riser", "Riser is %.0f mm. Keep it at or under %.0f mm." % (g["riser"] * 1000, G["riser_max"] * 1000), tag)
        if g["tread"] < G["tread_min"] - 1e-6:
            _issue(out, "warn", "stair_tread", "Tread is %.0f mm. Guideline minimum is %.0f mm. Make the stair bay deeper."
                   % (g["tread"] * 1000, G["tread_min"] * 1000), tag)
        if g["per_flight"] > G["risers_per_flight"]:
            _issue(out, "warn", "stair_flight", "%d risers in one flight. Guideline is at most %d before a landing."
                   % (g["per_flight"], G["risers_per_flight"]), tag)
    roof = s.get("roof") or {}
    if roof.get("type", "flat") == "flat":
        ph = roof.get("parapet_height", 1.0)
        if ph and not (G["parapet_min"] - 1e-6 <= ph <= G["parapet_max"] + 1e-6):
            _issue(out, "warn", "parapet", "Parapet is %.2f m. Guideline is %.1f to %.1f m on a terrace."
                   % (ph, G["parapet_min"], G["parapet_max"]), "roof")
    elif len(fp) != 4 or not is_orthogonal(fp):
        _issue(out, "error", "gable", "A gable roof needs a rectangular footprint.", "roof")


def stair_geometry(st, storey_h):
    """Dog-leg stair inside a rectangle size [w, d]: two flights side by side with a landing at the far end."""
    w, d = st["size"]
    n = max(2, int(round(storey_h / st.get("riser", 0.165))))
    if n % 2:
        n += 1
    per = n // 2
    fw = (w - 0.1) / 2.0
    landing = min(fw, max(0.9, d * 0.28))
    treads = per - 1
    tread = min(0.28, (d - landing) / max(treads, 1))
    return {"risers": n, "per_flight": per, "riser": storey_h / n, "tread": tread,
            "flight_width": fw, "landing": landing, "run": tread * treads}


# ---------------------------------------------------------------- plot rules
def plot_numbers(s):
    """Plot rectangle, buildable rectangle, coverage and FSI. None when the spec has no plot."""
    pl = s.get("plot")
    if not pl:
        return None
    W, D = float(pl["width"]), float(pl["depth"])
    ox, oy = pl.get("origin") or [0.0, 0.0]
    sb = {k: float((pl.get("setbacks") or {}).get(k, 0) or 0) for k in SIDES}
    ofp = outer_footprint(s)
    ground = poly_area(ofp)
    floors = len(s.get("storeys", []))
    area = W * D
    bx0, by0, bx1, by1 = ox + sb["left"], oy + sb["front"], ox + W - sb["right"], oy + D - sb["rear"]
    x0, y0, x1, y1 = poly_bbox(ofp)
    over = {"left": bx0 - x0, "right": x1 - bx1, "front": by0 - y0, "rear": y1 - by1}
    return {"plot": [ox, oy, ox + W, oy + D], "buildable": [bx0, by0, bx1, by1], "setbacks": sb,
            "plot_area": area, "ground_area": ground, "total_area": ground * floors,
            "coverage_pct": 100.0 * ground / area if area else 0.0,
            "fsi": ground * floors / area if area else 0.0,
            "over": {k: v for k, v in over.items() if v > 1e-3}, "road": pl.get("road", "front"),
            "limits": pl.get("limits") or {}}


def _plot(s, out):
    n = plot_numbers(s)
    if not n:
        return
    b = n["buildable"]
    if b[2] - b[0] <= 0 or b[3] - b[1] <= 0:
        _issue(out, "error", "setbacks", "The setbacks leave no room to build on this plot.", "plot")
        return
    for side, by in n["over"].items():
        _issue(out, "error", "setback_" + side, "The building crosses the %s setback line by %.2f m." % (side, by), "plot")
    lim = n["limits"]
    if lim.get("coverage") is not None and n["coverage_pct"] > lim["coverage"] + 1e-6:
        _issue(out, "warn", "coverage", "Ground coverage is %.1f%%. The limit you typed is %.1f%%." % (n["coverage_pct"], lim["coverage"]), "plot")
    if lim.get("fsi") is not None and n["fsi"] > lim["fsi"] + 1e-6:
        _issue(out, "warn", "fsi", "FSI is %.2f. The limit you typed is %.2f." % (n["fsi"], lim["fsi"]), "plot")


# ---------------------------------------------------------------- bridge rules
def carriageway_min(lanes):
    """IRC:5-2015, 104.3.1: 4.25 m for one lane, 7.5 m for two, plus 3.5 m for each extra lane."""
    return 4.25 if lanes <= 1 else 7.5 + 3.5 * (lanes - 2)


def _bridge(s, out):
    spans = s["spans"]
    t = s.get("type", "girder")
    lanes = int(s.get("lanes", 2))
    cw = s.get("carriageway", carriageway_min(lanes))
    if cw < carriageway_min(lanes) - 1e-6:
        _issue(out, "warn", "carriageway", "Carriageway is %.2f m. IRC:5 asks for at least %.2f m for %d lane%s."
               % (cw, carriageway_min(lanes), lanes, "s" if lanes > 1 else ""), "deck")
    fp = s.get("footpath", 0)
    if 0 < fp < G["footpath_min"] - 1e-6:
        _issue(out, "warn", "footpath", "Footpath is %.2f m. IRC:5 asks for at least %.1f m clear when there is one." % (fp, G["footpath_min"]), "deck")
    cl = s.get("clearance", 5.5)
    cr = s.get("crossing", "road")
    need = G["clear_" + cr]
    if cl < need - 1e-6:
        _issue(out, "warn", "clearance", "Clearance is %.2f m. Guideline over a %s is %.1f m." % (cl, cr, need), "piers")
    L = max(spans)
    if t == "girder":
        g = s["girders"]
        ratio = 0.040 if len(spans) == 1 else 0.032
        if g["depth"] < ratio * L - 1e-6:
            _issue(out, "warn", "girder_depth", "Girder depth %.2f m is shallow for a %.0f m span. Rule of thumb is %.2f m."
                   % (g["depth"], L, ratio * L), "girders")
        if L > 45:
            _issue(out, "warn", "girder_span", "A %.0f m span is long for plain girders. Consider a truss or cable-stayed type." % L, "spans")
    elif t == "truss":
        tr = s["truss"]
        if tr["depth"] < L / 10.0 - 1e-6:
            _issue(out, "warn", "truss_depth", "Truss depth %.2f m is under span/10 (%.2f m)." % (tr["depth"], L / 10.0), "truss")
        if tr["panel"] > L / 2:
            _issue(out, "error", "truss_panel", "A truss panel cannot be longer than half the span.", "truss")
    elif t == "cable_stayed":
        if len(spans) != 3:
            _issue(out, "error", "cable_spans", "A cable-stayed bridge here needs exactly three spans: side, main, side.")
            return
        c = s["cable"]
        r = c["pylon_height"] / spans[1]
        if not (0.18 <= r <= 0.27):
            _issue(out, "warn", "pylon", "Pylon height is %.2f of the main span. The usual range is 0.20 to 0.25." % r, "pylons")
        if min(spans[0], spans[2]) < 0.3 * spans[1]:
            _issue(out, "warn", "side_span", "Side spans are short. They are usually 0.35 to 0.45 of the main span.", "spans")
