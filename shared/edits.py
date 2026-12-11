"""Typed edit operations on a building spec, and an edit log with undo and redo. Pure Python.

One small, closed set of operations. A drag in the browser and any later request go through
the same door: apply(spec, op). It never changes its input.

Two kinds of bad outcome are kept apart:
- Refusal: the operation cannot be carried out, or the new spec would fail the checks that
  stop drawings, quantities or a build (shared/rules.py, level "error", except the plot
  setback checks). Nothing changes. The result says which element and why.
- Accepted with findings: the new spec is well formed, but a guideline or plot rule fails or
  warns. The edit is applied and every finding is returned, with the levels and wording of
  shared/rules.py.

Lengths are in metres and are rounded to 1 mm. Nothing else is changed silently: every extra
change (stable opening ids, the "custom" flag, acceptance counts) is listed in "notes".

Openings have no id in older specs. opening_ids() gives each one "<wall id>.o<n>", where n
counts the openings on that wall in list order, from 1. An explicit "id" field wins. Every
edit writes the ids into the spec it returns, so they stay the same after later edits.
"""
import copy
import json
import math
import time

from . import rules
from .geom import on_segment, signed_area
from .rules import FILLS, opening_ids, wall_len

TOL = 1e-3                      # the same tolerance rules.py uses for points on lines
EDGE = 0.05                     # rules.py: 50 mm of wall at each end of an opening, 50 mm between openings
PLOT_CODES = ("setbacks", "setback_front", "setback_rear", "setback_left", "setback_right")
LOG_FORMAT = "sheetzero-edit-log"


class Refusal(Exception):
    def __init__(self, code, element, msg):
        super().__init__(msg)
        self.code, self.element, self.msg = code, element, msg


# ---------------------------------------------------------------- the operations, as data
def _f(name, type_, doc, required=True, **kw):
    d = {"name": name, "type": type_, "required": required, "doc": doc}
    d.update(kw)
    return d


OPERATIONS = [
    {"name": "move_wall",
     "summary": "Move a wall sideways, square to its own line. Walls that meet it stretch or shrink so every corner stays closed.",
     "fields": [
         _f("wall", "wall_id", "Id of the wall to move."),
         _f("distance", "length", "Signed distance in metres, square to the wall. Exterior walls: positive moves the wall outward "
            "(the building grows). Interior walls: positive moves a wall that runs along y towards +x, and a wall that runs along x "
            "towards +y. Not zero.", unit="m", min=-20.0, max=20.0, not_zero=True)],
     "details": ["An exterior wall moves the whole face of the building: the footprint edge it sits on and every wall on that edge, "
                 "on every storey.",
                 "An interior wall moves on its own storey only.",
                 "Openings on a moved wall keep their offset. Openings on a stretched wall stay where they are in space; "
                 "if one no longer fits, the edit is refused.",
                 "Room outlines along the wall move with it. Stairs do not move: if a wall would cut through a stair, "
                 "or a stair would end up outside the footprint, the edit is refused."],
     "example": {"op": "move_wall", "wall": "GF_E", "distance": 0.3}},
    {"name": "add_opening",
     "summary": "Add a door, window, ventilator or plain opening to a wall.",
     "fields": [
         _f("wall", "wall_id", "Id of the wall."),
         _f("offset", "length", "From the wall's start point along the wall to the near edge of the opening.", unit="m", min=0.0, max=200.0),
         _f("width", "length", "Clear width.", unit="m", min=0.1, max=10.0),
         _f("height", "length", "Clear height.", unit="m", min=0.1, max=10.0),
         _f("sill", "length", "Height of the bottom of the opening above the floor. Must be 0 for a door.", unit="m", min=0.0, max=10.0),
         _f("fill", "enum", "What fills the opening. arch is an opening with no shutter.", values=list(FILLS)),
         _f("main", "boolean", "Doors only: the main door (wider guideline, canopy and steps).", required=False)],
     "details": ["Refused if it does not fit on the wall (50 mm of wall at each end), is taller than the wall allows "
                 "(50 mm under the slab), or comes within 50 mm of another opening.",
                 "The new opening gets the id <wall id>.o<n>, the first free n."],
     "example": {"op": "add_opening", "wall": "GF_back1", "offset": 0.2, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door"}},
    {"name": "move_opening",
     "summary": "Slide an opening along its wall.",
     "fields": [
         _f("opening", "opening_id", "Id of the opening."),
         _f("offset", "length", "New offset from the wall's start point to the near edge of the opening.", unit="m", min=0.0, max=200.0)],
     "details": ["Same fit rules as add_opening."],
     "example": {"op": "move_opening", "opening": "GF_S.o2", "offset": 0.6}},
    {"name": "resize_opening",
     "summary": "Change the width, height or sill of an opening. Its near edge (offset) stays put.",
     "fields": [
         _f("opening", "opening_id", "Id of the opening."),
         _f("width", "length", "New clear width.", required=False, unit="m", min=0.1, max=10.0),
         _f("height", "length", "New clear height.", required=False, unit="m", min=0.1, max=10.0),
         _f("sill", "length", "New sill height. Must stay 0 for a door.", required=False, unit="m", min=0.0, max=10.0)],
     "details": ["Give at least one of width, height and sill. Same fit rules as add_opening."],
     "example": {"op": "resize_opening", "opening": "GF_S.o3", "width": 1.8}},
    {"name": "remove_opening",
     "summary": "Remove an opening. The wall is closed up.",
     "fields": [_f("opening", "opening_id", "Id of the opening.")],
     "details": [],
     "example": {"op": "remove_opening", "opening": "GF_E.o2"}},
    {"name": "set_storey_height",
     "summary": "Change the floor-to-floor height of a storey. Storeys above move up or down with it.",
     "fields": [
         _f("storey", "storey_name", "Name of the storey, for example GF or F1."),
         _f("height", "length", "New floor-to-floor height. The slab stays the same thickness, so the clear height changes by the same amount.",
            unit="m", min=0.5, max=20.0)],
     "details": ["Refused if an opening on that storey would be taller than the new wall allows.",
                 "Stairs on that storey are checked again by the rules: riser, tread and flight length come back as findings."],
     "example": {"op": "set_storey_height", "storey": "GF", "height": 3.2}},
    {"name": "set_wall_thickness",
     "summary": "Change the thickness of an interior wall.",
     "fields": [
         _f("wall", "wall_id", "Id of an interior wall."),
         _f("thickness", "length", "New thickness.", unit="m", min=0.05, max=1.0)],
     "details": ["Exterior walls are refused: the corners, the footprint offset and the slab edges are all worked out from the "
                 "230 mm exterior wall, in the engine and in the quantities.",
                 "Room clear areas change with the wall, and come back as findings when a guideline is crossed."],
     "example": {"op": "set_wall_thickness", "wall": "GF_mid", "thickness": 0.23}},
]
OPS = {o["name"]: o for o in OPERATIONS}

REFUSALS = {
    "op": "The operation is not one of the known names, or a field is missing, unknown, of the wrong type or out of range.",
    "kind": "Only buildings can be edited. Bridges are not covered yet.",
    "spec": "The spec fails the structure checks, has two walls or storeys with the same id or name, "
            "or two openings with the same id. Fix that first.",
    "no_change": "The operation would not change anything.",
    "wall_missing": "No wall has that id.",
    "opening_missing": "No opening has that id.",
    "storey_missing": "No storey has that name.",
    "wall_not_on_footprint": "An exterior wall that does not sit on an edge of the footprint cannot be moved.",
    "collinear_wall": "Another wall continues the moved wall in a straight line, or runs along the same line past its end.",
    "outline_straight": "A room outline or the footprint runs along the moved wall and on past its end.",
    "corner_angle": "Walls meet at a point at two different angles, so the point cannot follow the moved wall.",
    "wall_detached": "A wall that ended on the moved wall, or that the moved wall ended on, would no longer meet it.",
    "wall_too_short": "A stretched wall would become shorter than 0.3 m, or turn round.",
    "opening_fit": "An opening does not fit along its wall.",
    "opening_height": "An opening is taller than its wall allows.",
    "opening_overlap": "Two openings would overlap or come within 50 mm.",
    "door_sill": "A door starts at the floor: its sill must be 0.",
    "main_not_door": "Only a door can be the main door.",
    "stair_cut": "A wall would cut through a stair.",
    "stair_outside": "A stair would end up outside the footprint.",
    "ext_thickness": "Exterior wall thickness is fixed at 230 mm.",
    "rules": "The new spec fails a rule that stops drawings, quantities or a build. The message is the rule's own.",
}

JSON_TYPES = {"wall_id": "string", "opening_id": "string", "storey_name": "string", "length": "number",
              "enum": "string", "boolean": "boolean"}


def json_schema():
    """The operations as one JSON Schema (draft 2020-12): one object shape per operation."""
    shapes = []
    for o in OPERATIONS:
        props = {"op": {"const": o["name"]}}
        req = ["op"]
        for f in o["fields"]:
            p = {"type": JSON_TYPES[f["type"]], "description": f["doc"]}
            if f["type"] == "length":
                p["minimum"], p["maximum"] = f["min"], f["max"]
                if f.get("not_zero"):
                    p["not"] = {"const": 0}
            if f["type"] == "enum":
                p["enum"] = list(f["values"])
            if f["type"] in ("wall_id", "opening_id", "storey_name"):
                p["minLength"] = 1
            props[f["name"]] = p
            if f["required"]:
                req.append(f["name"])
        shape = {"type": "object", "title": o["name"], "description": o["summary"], "properties": props,
                 "required": req, "additionalProperties": False}
        if o["name"] == "resize_opening":
            shape["anyOf"] = [{"required": ["width"]}, {"required": ["height"]}, {"required": ["sill"]}]
        shapes.append(shape)
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "SheetZero edit operation", "oneOf": shapes}


def schema():
    """Everything a caller needs to form an operation: names, fields, types, units, limits, refusal codes."""
    return {"version": 1, "units": "metres", "op_field": "op",
            "rounding": "Every length is rounded to 1 mm (3 decimals) before it is used.",
            "applies_to": "building",
            "types": {"wall_id": "The id of a wall in spec.walls.",
                      "opening_id": "The id of an opening: its \"id\" field, or <wall id>.o<n> (n counts the openings on that wall in list order, from 1).",
                      "storey_name": "The name of a storey in spec.storeys.",
                      "length": "A number in metres.", "enum": "One of the listed values.", "boolean": "true or false."},
            "operations": copy.deepcopy(OPERATIONS), "refusal_codes": dict(REFUSALS), "json_schema": json_schema()}


def _num(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)


def _mm(x):
    return round(float(x), 3) + 0.0


def check_op(op):
    """Check an operation against the schema. Returns a clean copy with lengths rounded to 1 mm, or raises Refusal."""
    if not isinstance(op, dict):
        raise Refusal("op", "", "The operation must be a JSON object with an \"op\" field.")
    name = op.get("op")
    if name not in OPS:
        raise Refusal("op", "", "Unknown operation %r. Use one of: %s." % (name, ", ".join(OPS)))
    spec = OPS[name]
    known = {f["name"]: f for f in spec["fields"]}
    extra = sorted(k for k in op if k != "op" and k not in known)
    if extra:
        raise Refusal("op", "", "%s does not take the field%s %s." % (name, "s" if len(extra) > 1 else "", ", ".join(extra)))
    out = {"op": name}
    for f in spec["fields"]:
        k = f["name"]
        if k not in op:
            if f["required"]:
                raise Refusal("op", "", "%s needs the field %s." % (name, k))
            continue
        v = op[k]
        t = f["type"]
        if t in ("wall_id", "opening_id", "storey_name"):
            if not isinstance(v, str) or not v:
                raise Refusal("op", "", "%s must be a non-empty text id." % k)
        elif t == "length":
            if not _num(v):
                raise Refusal("op", "", "%s must be a number in metres." % k)
            v = _mm(v)
            if v < f["min"] or v > f["max"]:
                raise Refusal("op", "", "%s must be from %g to %g m." % (k, f["min"], f["max"]))
            if f.get("not_zero") and v == 0:
                raise Refusal("op", "", "%s cannot be zero (after rounding to 1 mm)." % k)
        elif t == "enum":
            if v not in f["values"]:
                raise Refusal("op", "", "%s must be one of: %s." % (k, ", ".join(f["values"])))
        elif t == "boolean":
            if not isinstance(v, bool):
                raise Refusal("op", "", "%s must be true or false." % k)
        out[k] = v
    if name == "resize_opening" and not any(k in out for k in ("width", "height", "sill")):
        raise Refusal("op", "", "resize_opening needs at least one of width, height and sill.")
    return out


# ---------------------------------------------------------------- opening ids
def _write_ids(spec):
    """Write the ids into openings that have none. Returns how many were written."""
    ids = opening_ids(spec)
    n = 0
    for i, (o, oid) in enumerate(zip(spec.get("openings", []), ids)):
        if o.get("id") != oid:
            spec["openings"][i] = {"id": oid, **{k: v for k, v in o.items() if k != "id"}}
            n += 1
    return n


# ---------------------------------------------------------------- small helpers
def _r6(x):
    return round(x + 0.0, 6) + 0.0


def _p6(p):
    return [_r6(p[0]), _r6(p[1])]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _dot(u, v):
    return u[0] * v[0] + u[1] * v[1]


def _unit(a, b):
    L = math.dist(a, b)
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def _meet(p, v, q, w):
    """Where line p + s v meets line q + t w. None when they are parallel."""
    den = _cross(v, w)
    if abs(den) < 1e-9:
        return None
    s = _cross(_sub(q, p), w) / den
    return (p[0] + v[0] * s, p[1] + v[1] * s)


def _m(x):
    """A length for a message: two decimals, three when the millimetre matters."""
    x = round(x + 0.0, 3)
    return ("%.2f" % x) if abs(x * 100 - round(x * 100)) < 1e-6 else ("%.3f" % x)


def _storey(spec, name):
    for s in spec["storeys"]:
        if s["name"] == name:
            return s
    return None


def _wall(spec, wid):
    for w in spec.get("walls", []):
        if w["id"] == wid:
            return w
    raise Refusal("wall_missing", wid, "There is no wall %s." % wid)


def _opening(spec, oid):
    for i, x in enumerate(opening_ids(spec)):
        if x == oid:
            return i, spec["openings"][i]
    raise Refusal("opening_missing", oid, "There is no opening %s." % oid)


def _clear_height(spec, w):
    st = _storey(spec, w["storey"]) or {}
    return st.get("height", 3.0) - st.get("slab_thickness", 0.15)


def _fit(spec, w, o, oid, skip_index=None):
    """The fit rules of shared/rules.py for one opening, with a message that names it."""
    L = wall_len(w)
    H = _clear_height(spec, w)
    a, b = o["offset"], o["offset"] + o["width"]
    if a < EDGE - 1e-9 or b > L - EDGE + 1e-9:
        raise Refusal("opening_fit", oid, "Opening %s does not fit on wall %s. It would run from %s to %s m along a wall %s m long, "
                      "and needs 50 mm of wall at each end." % (oid, w["id"], _m(a), _m(b), _m(L)))
    top = o.get("sill", 0) + o["height"]
    if top > H - EDGE + 1e-9:
        raise Refusal("opening_height", oid, "Opening %s would reach %s m above the floor. Wall %s is %s m high, so openings can reach %s m."
                      % (oid, _m(top), w["id"], _m(H), _m(H - EDGE)))
    ids = opening_ids(spec)
    for i, x in enumerate(spec.get("openings", [])):
        if i == skip_index or x.get("wall") != w["id"]:
            continue
        if a < x["offset"] + x["width"] + EDGE - 1e-9 and b > x["offset"] - EDGE + 1e-9:
            raise Refusal("opening_overlap", oid, "Opening %s would overlap opening %s on wall %s, or come within 50 mm of it."
                          % (oid, ids[i], w["id"]))


def _acc_count(spec, fill, delta):
    """Keep acceptance window and door counts in step. Returns a note, or None."""
    acc = spec.get("acceptance")
    key = "door_count" if fill == "door" else ("window_count" if fill in ("window", "vent") else None)
    if not isinstance(acc, dict) or key not in acc or not isinstance(acc[key], int):
        return None
    acc[key] += delta
    return "acceptance.%s is now %d." % (key, acc[key])


# ---------------------------------------------------------------- operations
def _move_wall(s, op, notes):
    W = _wall(s, op["wall"])
    d = op["distance"]
    a, b = W["start"], W["end"]
    if W.get("type") == "ext":
        fp = s["footprint"]
        n = len(fp)
        k = next((i for i in range(n) if on_segment(a, fp[i], fp[(i + 1) % n], TOL) and on_segment(b, fp[i], fp[(i + 1) % n], TOL)), None)
        if k is None:
            raise Refusal("wall_not_on_footprint", W["id"], "Exterior wall %s does not sit on an edge of the footprint, so moving it "
                          "would leave the footprint and the slabs out of step with the walls." % W["id"])
        p0, p1 = fp[k], fp[(k + 1) % n]
        ud = _unit(p0, p1)
        nrm = (ud[1], -ud[0]) if signed_area(fp) > 0 else (-ud[1], ud[0])      # outward
        scope = {st["name"] for st in s["storeys"]}
        word = "outward" if d > 0 else "inward"
    else:
        p0, p1 = a, b
        ud = _unit(a, b)
        nrm = (-ud[1], ud[0])
        if (nrm[0] if abs(nrm[0]) > abs(nrm[1]) + 1e-9 else nrm[1]) < 0:
            nrm = (-nrm[0], -nrm[1])
        scope = {W["storey"]}
        ax = "x" if abs(nrm[0]) > abs(nrm[1]) + 1e-9 else "y"
        word = "towards %s%s" % ("+" if d > 0 else "-", ax)
    ext_len = math.dist(p0, p1)
    sv = (nrm[0] * d, nrm[1] * d)
    q0 = (p0[0] + sv[0], p0[1] + sv[1])                                        # a point on the new line

    def on_line(p):
        return abs(_cross(ud, _sub(p, p0))) <= TOL

    def t_of(p):
        return _dot(_sub(p, p0), ud)

    def in_ext(p):
        return -TOL <= t_of(p) <= ext_len + TOL

    walls = [w for w in s["walls"] if w["storey"] in scope]
    moving, stretch = [], []
    for w in walls:
        sa, sb = on_line(w["start"]), on_line(w["end"])
        if sa and sb:
            ta, tb = sorted((t_of(w["start"]), t_of(w["end"])))
            if ta >= -TOL and tb <= ext_len + TOL:
                moving.append(w)
            elif tb < -TOL or ta > ext_len + TOL:
                pass                                                           # on the same line, further along: not touched
            else:
                raise Refusal("collinear_wall", w["id"], "Wall %s continues wall %s in a straight line. Moving %s alone would bend it."
                              % (w["id"], W["id"], W["id"]))
        else:
            for end, on in (("start", sa), ("end", sb)):
                if on and in_ext(w[end]):
                    stretch.append((w, end))
    moving_ids = {id(w) for w in moving}
    frozen = [(w, tuple(w["start"]), tuple(w["end"])) for w in walls if id(w) not in moving_ids]

    def wall_guides(p):
        """Walls that stay on their line and pass through p (as they were before the edit): the point slides along them."""
        return [(w, sa, sb, _unit(sa, sb)) for w, sa, sb in frozen if on_segment(p, sa, sb, TOL)]

    def slide(p, extra=()):
        dirs = [g for _, _, _, g in wall_guides(p)] + list(extra)
        uniq = []
        for g in dirs:
            if abs(_cross(g, ud)) < 1e-9:
                continue
            if not any(abs(_cross(g, h)) < 1e-6 for h in uniq):
                uniq.append(g)
        if not uniq:
            return (p[0] + sv[0], p[1] + sv[1])
        if len(uniq) > 1:
            raise Refusal("corner_angle", W["id"], "At (%s, %s) walls meet at two different angles, so that corner cannot follow wall %s."
                          % (_m(p[0]), _m(p[1]), W["id"]))
        return _meet(p, uniq[0], q0, ud)

    # work out every new point first, then change the walls
    moves = []
    for w in moving:
        for end in ("start", "end"):
            p = tuple(w[end])
            np_ = slide(p)
            for x, xa, xb, _ in wall_guides(p):
                if math.dist(p, xa) > TOL and math.dist(p, xb) > TOL and not on_segment(np_, xa, xb, TOL):
                    raise Refusal("wall_detached", w["id"], "Wall %s ends on wall %s. Moved %s m it would no longer meet it."
                                  % (w["id"], x["id"], _m(abs(d))))
            moves.append((w, end, p, np_))
    for w, end in stretch:
        p = tuple(w[end])
        moves.append((w, end, p, slide(p)))
    changed = []
    shift = {}
    for w, end, p, np_ in moves:
        u_old = _unit(w["start"], w["end"]) if id(w) not in moving_ids else None
        w[end] = _p6(np_)
        if u_old is not None:
            L = wall_len(w)
            if L < 0.3 or _dot(_unit(w["start"], w["end"]), u_old) <= 0:
                raise Refusal("wall_too_short", w["id"], "Wall %s would be shorter than 0.3 m." % w["id"])
            if end == "start":
                shift[w["id"]] = _dot(_sub(np_, p), u_old)
        if w["id"] not in changed:
            changed.append(w["id"])
    # openings: on stretched walls they keep their place in space; on moved walls their offset
    ids = opening_ids(s)
    walls_by_id = {w["id"]: w for w in s["walls"]}
    touched = set(changed)
    for i, o in enumerate(s.get("openings", [])):
        if o["wall"] not in touched:
            continue
        if shift.get(o["wall"]):
            new_off = _r6(o["offset"] - shift[o["wall"]])
            if new_off != o["offset"]:
                o["offset"] = new_off
                changed.append(ids[i])
    for i, o in enumerate(s.get("openings", [])):
        if o["wall"] in touched:
            _fit(s, walls_by_id[o["wall"]], o, ids[i], skip_index=i)
    # footprint and room outlines along the line
    polys = []
    if W.get("type") == "ext":
        polys.append(("footprint", "footprint", s["footprint"]))
    for r in s.get("rooms", []):
        if r.get("storey") in scope:
            polys.append(("room:%s:%s" % (r.get("storey"), r.get("name", "")), "room %s on %s" % (r.get("name", ""), r.get("storey")), r["polygon"]))
    for pid, label, poly in polys:
        n = len(poly)
        mv = set()
        for i in range(n):
            pa, pb = poly[i], poly[(i + 1) % n]
            if on_line(pa) and on_line(pb):
                ta, tb = sorted((t_of(pa), t_of(pb)))
                if ta >= -TOL and tb <= ext_len + TOL:
                    mv.add(i)
                elif not (tb < TOL or ta > ext_len - TOL):
                    raise Refusal("outline_straight", W["id"], "The outline of the %s runs along wall %s and on past its end. "
                                  "Moving the wall would break that outline." % (label, W["id"]))
        if not mv:
            continue
        new = [list(p) for p in poly]
        for i in range(n):
            prev, nxt = (i - 1) % n, i
            if prev not in mv and nxt not in mv:
                continue
            extra = []
            for e in (prev, nxt):
                if e in mv:
                    continue
                pa, pb = poly[e], poly[(e + 1) % n]
                g = _unit(pa, pb)
                if abs(_cross(g, ud)) < 1e-9:
                    raise Refusal("outline_straight", W["id"], "The outline of the %s runs along wall %s and on past its end. "
                                  "Moving the wall would break that outline." % (label, W["id"]))
                extra.append(g)
            new[i] = _p6(slide(poly[i], extra))
        poly[:] = new
        changed.append(pid)
    # stairs do not move: refuse if a changed wall cuts one or it leaves the footprint
    cw = [walls_by_id[c] for c in changed if c in walls_by_id]
    k_by = {}
    for st in s.get("stairs", []):
        k_by[st.get("storey")] = k_by.get(st.get("storey"), 0) + 1
        if st.get("storey") not in scope:
            continue
        sid = "stair:%s:%d" % (st["storey"], k_by[st["storey"]])
        x0, y0 = st["origin"]
        x1, y1 = x0 + st["size"][0], y0 + st["size"][1]
        for w in cw:
            if w["storey"] == st["storey"] and _segment_in_box(w["start"], w["end"], x0, y0, x1, y1):
                raise Refusal("stair_cut", w["id"], "Wall %s would cut through the stair on %s." % (w["id"], st["storey"]))
    if W.get("type") == "ext":
        ofp = rules.outer_footprint(s)
        fx0, fy0, fx1, fy1 = min(p[0] for p in ofp), min(p[1] for p in ofp), max(p[0] for p in ofp), max(p[1] for p in ofp)
        k_by = {}
        for st in s.get("stairs", []):
            k_by[st.get("storey")] = k_by.get(st.get("storey"), 0) + 1
            ox, oy = st["origin"]
            if ox < fx0 or oy < fy0 or ox + st["size"][0] > fx1 or oy + st["size"][1] > fy1:
                raise Refusal("stair_outside", "stair:%s:%d" % (st["storey"], k_by[st["storey"]]),
                              "The stair on %s would be outside the footprint." % st["storey"])
        acc = s.get("acceptance")
        if isinstance(acc, dict) and isinstance(acc.get("footprint"), list):
            # the form writes the wall size, outer face to outer face; the engine measures the same
            acc["footprint"] = [round(fx1 - fx0, 3), round(fy1 - fy0, 3)]
            notes.append("acceptance.footprint is now [%s, %s]." % (_m(fx1 - fx0), _m(fy1 - fy0)))
    others = [c for c in changed if c in walls_by_id and c != W["id"] and any(c == w["id"] for w in moving)]
    desc = "Moved wall %s %s m %s." % (W["id"], _m(abs(d)), word)
    if others:
        desc += " The same face moved on every storey: %s." % ", ".join(others)
    return desc, changed


def _segment_in_box(a, b, x0, y0, x1, y1):
    """True when the segment a..b passes through the inside of the box (touching an edge does not count)."""
    e = TOL
    x0, y0, x1, y1 = x0 + e, y0 + e, x1 - e, y1 - e
    if x0 >= x1 or y0 >= y1:
        return False
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    return t0 < t1


def _add_opening(s, op, notes):
    w = _wall(s, op["wall"])
    fill = op["fill"]
    if fill == "door" and op["sill"] != 0:
        raise Refusal("door_sill", w["id"], "A door starts at the floor, so its sill must be 0.")
    if op.get("main") and fill != "door":
        raise Refusal("main_not_door", w["id"], "Only a door can be the main door.")
    used = set(opening_ids(s))
    n = sum(1 for o in s.get("openings", []) if o.get("wall") == w["id"]) + 1
    while "%s.o%d" % (w["id"], n) in used:
        n += 1
    oid = "%s.o%d" % (w["id"], n)
    f = {"type": fill}
    if op.get("main"):
        f["main"] = True
    o = {"id": oid, "wall": w["id"], "offset": op["offset"], "sill": op["sill"], "width": op["width"], "height": op["height"], "fill": f}
    _fit(s, w, o, oid)
    s.setdefault("openings", []).append(o)
    note = _acc_count(s, fill, 1)
    if note:
        notes.append(note)
    names = {"door": "door", "window": "window", "vent": "ventilator", "arch": "plain opening"}
    return ("Added a %s%s %s x %s m on wall %s, %s m from its start (id %s)."
            % ("main " if op.get("main") else "", names[fill], _m(op["width"]), _m(op["height"]), w["id"], _m(op["offset"]), oid)), [oid]


def _move_opening(s, op, notes):
    i, o = _opening(s, op["opening"])
    w = _wall(s, o["wall"])
    if o["offset"] == op["offset"]:
        raise Refusal("no_change", op["opening"], "Opening %s is already %s m from the start of wall %s." % (op["opening"], _m(o["offset"]), w["id"]))
    old = o["offset"]
    o["offset"] = op["offset"]
    _fit(s, w, o, op["opening"], skip_index=i)
    return "Moved opening %s to %s m from the start of wall %s (was %s m)." % (op["opening"], _m(op["offset"]), w["id"], _m(old)), [op["opening"]]


def _resize_opening(s, op, notes):
    i, o = _opening(s, op["opening"])
    w = _wall(s, o["wall"])
    parts = []
    for k in ("width", "height", "sill"):
        if k in op and op[k] != o.get(k, 0):
            parts.append("%s %s m (was %s m)" % (k, _m(op[k]), _m(o.get(k, 0))))
            o[k] = op[k]
    if not parts:
        raise Refusal("no_change", op["opening"], "Opening %s already has that size." % op["opening"])
    if (o.get("fill") or {}).get("type", "window") == "door" and o.get("sill", 0) != 0:
        raise Refusal("door_sill", op["opening"], "A door starts at the floor, so its sill must be 0.")
    _fit(s, w, o, op["opening"], skip_index=i)
    return "Resized opening %s on wall %s: %s." % (op["opening"], w["id"], ", ".join(parts)), [op["opening"]]


def _remove_opening(s, op, notes):
    i, o = _opening(s, op["opening"])
    s["openings"].pop(i)
    fill = (o.get("fill") or {}).get("type", "window")
    note = _acc_count(s, fill, -1)
    if note:
        notes.append(note)
    return "Removed opening %s from wall %s." % (op["opening"], o["wall"]), [op["opening"]]


def _set_storey_height(s, op, notes):
    st = _storey(s, op["storey"])
    if st is None:
        raise Refusal("storey_missing", op["storey"], "There is no storey %s." % op["storey"])
    old = st["height"]
    h = op["height"]
    delta = _r6(h - old)
    if abs(delta) < 0.0005:
        raise Refusal("no_change", st["name"], "Storey %s is already %s m high." % (st["name"], _m(old)))
    st["height"] = h
    changed = [st["name"]]
    above = s["storeys"][s["storeys"].index(st) + 1:]
    for x in above:
        x["elevation"] = _r6(x["elevation"] + delta)
        changed.append(x["name"])
    H = h - st.get("slab_thickness", 0.15)
    if H <= 0.5:
        raise Refusal("rules", st["name"], "The slab would be thicker than storey %s is high." % st["name"])
    ids = opening_ids(s)
    walls = {w["id"]: w for w in s.get("walls", [])}
    for i, o in enumerate(s.get("openings", [])):
        w = walls.get(o.get("wall"))
        if w and w["storey"] == st["name"]:
            top = o.get("sill", 0) + o["height"]
            if top > H - EDGE + 1e-9:
                raise Refusal("opening_height", ids[i], "Opening %s reaches %s m above the floor. With storey %s at %s m the wall is %s m high, "
                              "so openings can reach %s m." % (ids[i], _m(top), st["name"], _m(h), _m(H), _m(H - EDGE)))
    acc = s.get("acceptance")
    if isinstance(acc, dict) and _num(acc.get("height")):
        acc["height"] = round(acc["height"] + delta, 3)
        notes.append("acceptance.height is now %s." % _m(acc["height"]))
    desc = "Set storey %s to %s m floor to floor (was %s m)." % (st["name"], _m(h), _m(old))
    if above:
        desc += " Storeys above moved %s %s m." % ("up" if delta > 0 else "down", _m(abs(delta)))
    return desc, changed


def _set_wall_thickness(s, op, notes):
    w = _wall(s, op["wall"])
    if w.get("type") == "ext":
        raise Refusal("ext_thickness", w["id"], "Wall %s is an exterior wall. Exterior walls stay 230 mm: the corners, the footprint "
                      "and the slab edges are worked out from that." % w["id"])
    old = rules.wall_t(w)
    if abs(old - op["thickness"]) < 0.0005:
        raise Refusal("no_change", w["id"], "Wall %s is already %s m thick." % (w["id"], _m(old)))
    w["thickness"] = op["thickness"]
    return "Set wall %s to %s m thick (was %s m)." % (w["id"], _m(op["thickness"]), _m(old)), [w["id"]]


HANDLERS = {"move_wall": _move_wall, "add_opening": _add_opening, "move_opening": _move_opening,
            "resize_opening": _resize_opening, "remove_opening": _remove_opening,
            "set_storey_height": _set_storey_height, "set_wall_thickness": _set_wall_thickness}
assert set(HANDLERS) == set(OPS)


# ---------------------------------------------------------------- apply
def _blocking(i):
    return i["level"] == "error" and i["code"] not in PLOT_CODES


def _precheck(spec):
    if not isinstance(spec, dict) or spec.get("kind") != "building":
        if isinstance(spec, dict) and spec.get("kind") == "bridge":
            raise Refusal("kind", "", "Bridges cannot be edited this way yet. Only buildings can.")
        raise Refusal("kind", "", "Only a building spec can be edited.")
    out = []
    if not rules._structure_building(spec, out):
        raise Refusal("spec", out[0].get("where", ""), "Fix the errors in the spec first: %s" % out[0]["msg"])
    for i in rules.validate(spec):
        if i["level"] == "error" and i["code"] in ("wall_id", "storey_name", "opening_id"):
            raise Refusal("spec", i["where"], "Fix the errors in the spec first: %s" % i["msg"])


def apply(spec, op):
    """Apply one operation. Never changes spec.

    Accepted: {"ok": true, "op", "spec", "description", "changed", "issues", "new_issues", "notes"}
    Refused:  {"ok": false, "op", "error", "refusal": {"code", "element", "msg"}}
    """
    try:
        clean = check_op(op)
        _precheck(spec)
        before = rules.validate(spec)
        new = copy.deepcopy(spec)
        notes = []
        n = _write_ids(new)
        if n:
            notes.append("Wrote a stable id into %d opening%s that had none." % (n, "s" if n > 1 else ""))
        desc, changed = HANDLERS[clean["op"]](new, clean, notes)
        if not new.get("custom"):
            new["custom"] = True
            notes.append("Marked the spec as custom: changing a field on the Design tab would rebuild it and drop this edit.")
        after = rules.validate(new)
        had = {(i["code"], i["where"]) for i in before if _blocking(i)}
        bad = [i for i in after if _blocking(i) and (i["code"], i["where"]) not in had]
        if bad:
            raise Refusal("rules", bad[0]["where"], bad[0]["msg"])
        seen = {(i["level"], i["code"], i["where"], i["msg"]) for i in before}
        return {"ok": True, "op": clean, "spec": new, "description": desc, "changed": changed, "issues": after,
                "new_issues": [i for i in after if (i["level"], i["code"], i["where"], i["msg"]) not in seen], "notes": notes}
    except Refusal as r:
        return {"ok": False, "op": op, "error": r.msg, "refusal": {"code": r.code, "element": r.element, "msg": r.msg}}


# ---------------------------------------------------------------- edit log
# Version 2 keeps one full copy of the current spec ("head") and, per entry, only the values the
# entry changed ("patch": a list of {"path", "old", "new"}; "old" or "new" is left out where the key
# did not exist). Undo puts the old values back and redo the new ones, so both give back the same
# JSON exactly. At most MAX_ENTRIES entries are kept; older ones are dropped and counted in "dropped".
# Version 1 logs (the whole spec before and after each entry) still load: they are turned into
# version 2 when read.
MAX_ENTRIES = 200


def stable_dump(spec):
    """The form two specs are compared in: sorted keys, no spaces."""
    return json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def new_log():
    return {"format": LOG_FORMAT, "version": 2, "position": 0, "head": None, "dropped": 0, "entries": []}


def _same(a, b):
    """Equal as JSON: 3 and 3.0, 1 and true, 0.0 and -0.0 are different."""
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        return repr(a) == repr(b)
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def diff(before, after, path=()):
    """The changes that turn before into after: a list of {"path", "old", "new"}. Lists of the same length
    are compared item by item. In a list that changed length, the items between the common start and end are
    removed (only "old") and the new ones inserted (only "new")."""
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for k in before:
            if k not in after:
                out.append({"path": list(path) + [k], "old": copy.deepcopy(before[k])})
            else:
                out += diff(before[k], after[k], tuple(path) + (k,))
        for k in after:
            if k not in before:
                out.append({"path": list(path) + [k], "new": copy.deepcopy(after[k])})
        return out
    if isinstance(before, list) and isinstance(after, list):
        if len(before) == len(after):
            out = []
            for i, (x, y) in enumerate(zip(before, after)):
                out += diff(x, y, tuple(path) + (i,))
            return out
        # a list that changed length: keep the common start and end, remove the middle items and insert the new ones
        p = 0
        while p < min(len(before), len(after)) and _same(before[p], after[p]):
            p += 1
        q = 0
        while q < min(len(before), len(after)) - p and _same(before[-1 - q], after[-1 - q]):
            q += 1
        out = [{"path": list(path) + [p], "old": copy.deepcopy(x)} for x in before[p:len(before) - q]]
        out += [{"path": list(path) + [p + j], "new": copy.deepcopy(y)} for j, y in enumerate(after[p:len(after) - q])]
        return out
    if _same(before, after):
        return []
    return [{"path": list(path), "old": copy.deepcopy(before), "new": copy.deepcopy(after)}]


def patch(spec, changes, side):
    """Apply a diff to a copy of spec. side "new" goes forward (redo), "old" goes back (undo)."""
    spec = copy.deepcopy(spec)
    seq = changes if side == "new" else list(reversed(changes))
    for c in seq:
        path = c["path"]
        if not path:
            spec = copy.deepcopy(c[side])
            continue
        parent = spec
        for k in path[:-1]:
            parent = parent[k]
        k = path[-1]
        if side not in c:
            del parent[k]                                     # a dict key, or a list item, that did not exist on this side
        elif isinstance(parent, list) and ("old" not in c or "new" not in c):
            parent.insert(k, copy.deepcopy(c[side]))          # a list item that exists on this side only
        else:
            parent[k] = copy.deepcopy(c[side])
    return spec


def _upgrade(log):
    """A version 1 log (whole specs in each entry) as version 2. Version 2 logs come back as a copy."""
    log = copy.deepcopy(log)
    if log.get("version", 1) >= 2:
        log.setdefault("dropped", 0)
        return log
    p = log["position"]
    es = log["entries"]
    head = (es[p - 1]["after"] if p else es[0]["before"]) if es else None
    entries = []
    for e in es:
        ne = {k: v for k, v in e.items() if k not in ("before", "after")}
        ne["patch"] = diff(e["before"], e["after"])
        entries.append(ne)
    return {"format": LOG_FORMAT, "version": 2, "position": p, "head": head, "dropped": 0, "entries": entries}


def valid_log(log):
    if not (isinstance(log, dict) and log.get("format") == LOG_FORMAT and isinstance(log.get("entries"), list)
            and isinstance(log.get("position"), int) and 0 <= log["position"] <= len(log["entries"])):
        return False
    if log.get("version", 1) >= 2:
        return "head" in log and all(isinstance(e, dict) and isinstance(e.get("patch"), list) for e in log["entries"])
    return all(isinstance(e, dict) and "before" in e and "after" in e for e in log["entries"])


def _ready(log):
    return _upgrade(log) if valid_log(log) else new_log()


def record(log, before, after, kind, description, op=None, changed=None, when=None):
    """Add an entry after the current position. Entries that could be redone are dropped, and the oldest
    entries beyond MAX_ENTRIES. Returns a new log."""
    log = _ready(log)
    entries = log["entries"][:log["position"]]
    last = entries[-1]["n"] if entries else log["dropped"]
    entries.append({"n": last + 1, "kind": kind, "op": op, "description": description, "changed": list(changed or []),
                    "time": round(time.time() if when is None else when, 3), "patch": diff(before, after)})
    extra = len(entries) - MAX_ENTRIES
    if extra > 0:
        entries = entries[extra:]
        log["dropped"] += extra
    log["entries"] = entries
    log["position"] = len(entries)
    log["head"] = copy.deepcopy(after)
    return log


def expected(log):
    """The spec the log says is current, or None for an empty log."""
    if not valid_log(log):
        return None
    return _upgrade(log)["head"]


def in_step(log, spec):
    e = expected(log)
    return e is None or stable_dump(e) == stable_dump(spec)


def sync(log, spec, description="Spec changed outside the edit log"):
    """If the spec is not what the log expects, add a replace entry so undo can step back over the change."""
    if in_step(log, spec):
        return _ready(log)
    return record(log, expected(log), spec, "replace", description)


def log_apply(log, spec, op):
    """Apply an operation and record it. Returns (log, result). A refusal leaves the log as it was."""
    log = sync(log, spec)
    res = apply(spec, op)
    if res["ok"]:
        log = record(log, spec, res["spec"], "edit", res["description"], res["op"], res["changed"])
    return log, res


def undo(log, spec):
    """Step back one entry. Returns {"ok", "log", "spec", "description"} or {"ok": false, "error"}."""
    if not valid_log(log) or log["position"] == 0:
        return {"ok": False, "error": "Nothing to undo."}
    if not in_step(log, spec):
        return {"ok": False, "error": "The spec changed outside the edit log. Record that change first (sync)."}
    log = _upgrade(log)
    e = log["entries"][log["position"] - 1]
    log["position"] -= 1
    log["head"] = patch(log["head"], e["patch"], "old")
    return {"ok": True, "log": log, "spec": copy.deepcopy(log["head"]), "description": "Undid: " + e["description"], "entry": e["n"]}


def redo(log, spec):
    if not valid_log(log) or log["position"] >= len(log["entries"]):
        return {"ok": False, "error": "Nothing to redo."}
    if not in_step(log, spec):
        return {"ok": False, "error": "The spec changed outside the edit log. Record that change first (sync)."}
    log = _upgrade(log)
    e = log["entries"][log["position"]]
    log["position"] += 1
    log["head"] = patch(log["head"], e["patch"], "new")
    return {"ok": True, "log": log, "spec": copy.deepcopy(log["head"]), "description": "Redid: " + e["description"], "entry": e["n"]}


def log_view(log):
    """The log without the stored specs and patches: what a screen needs to list it."""
    log = _ready(log)
    p = log["position"]
    return {"position": p, "can_undo": p > 0, "can_redo": p < len(log["entries"]),
            "limit": MAX_ENTRIES, "dropped": log["dropped"],
            "entries": [{k: e.get(k) for k in ("n", "kind", "op", "description", "changed", "time")} | {"applied": i < p}
                        for i, e in enumerate(log["entries"])]}
