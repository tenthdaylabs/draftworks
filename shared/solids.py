"""The building as plain solids, worked out in Python from the spec. No Blender.

solids(spec) gives a list of boxes and prisms that follow the engine's geometry
(engine/building.py): walls cut into cells around their openings (no booleans), slabs as grid
cells with stair holes, plinth, stairs, parapet and coping, gable end walls and roof planes.
The browser and later the Android app can show and measure the building from this list.

Each solid is a dict:
  kind      the same word the engine puts on the Blender object (wall, slab, window, door, ...)
  element   the id of the spec element it belongs to (wall id, opening id, storey name, ...)
  storey    the storey name, where there is one
  shape     "box":   min [x, y, z] and max [x, y, z]
            "prism": base, a flat polygon of [x, y, z] points, and extrude [dx, dy, dz]
Metres, Z up, in the spec's own coordinates.

Element ids for parts that have no id in the spec: "footprint" (plinth), "roof" (parapet,
coping, gable end walls, roof planes), "site" (paved apron), "stair:<storey>:<n>" (n counts
from 1 on that storey). Slabs carry the storey name. Openings carry the id from
rules.opening_ids().
"""
import math

from .geom import ccw, is_rect, offset_polygon, poly_bbox
from .quantities import PARAPET_T, gable_dims, slab_cells
from .rules import WALL_T, opening_ids, outer_footprint, stair_geometry, wall_t

FRAME_DEPTH = 0.08     # the engine's window and door frame depth (engine/building.py, _fill)


def _r(x):
    return round(x + 0.0, 6)


def _box(kind, element, lo, hi, storey=None):
    s = {"kind": kind, "element": element, "shape": "box",
         "min": [_r(min(lo[k], hi[k])) for k in range(3)], "max": [_r(max(lo[k], hi[k])) for k in range(3)]}
    if storey is not None:
        s["storey"] = storey
    return s


def _prism(kind, element, base, extrude, storey=None):
    s = {"kind": kind, "element": element, "shape": "prism",
         "base": [[_r(c) for c in p] for p in base], "extrude": [_r(c) for c in extrude]}
    if storey is not None:
        s["storey"] = storey
    return s


def _merge_cells(us, vs, filled):
    """Merge filled grid cells into rectangles: vertical runs first, then equal runs side by side.
    Returns a list of (u0, u1, v0, v1)."""
    out = []
    open_runs = {}                                 # (j0, j1) -> i0 where the run started
    for i in range(len(us)):
        runs = set()
        if i < len(us) - 1:
            j = 0
            col = filled[i]
            while j < len(col):
                if col[j]:
                    j0 = j
                    while j < len(col) and col[j]:
                        j += 1
                    runs.add((j0, j))
                else:
                    j += 1
        for key in list(open_runs):
            if key not in runs:
                i0 = open_runs.pop(key)
                out.append((us[i0], us[i], vs[key[0]], vs[key[1]]))
        for key in runs:
            if key not in open_runs:
                open_runs[key] = i
    return sorted(out)


def wall_grid(w, ops, Hw):
    """Cut positions and filled cells of one wall, exactly as engine/building.py builds them."""
    ext = w.get("type") == "ext"
    ee = WALL_T["ext"] / 2 if ext else 0.0
    L = math.dist(w["start"], w["end"])
    us = sorted({-ee, L - ee} | {o["offset"] for o in ops} | {o["offset"] + o["width"] for o in ops})
    vs = sorted({0.0, Hw} | {o.get("sill", 0) for o in ops} | {o.get("sill", 0) + o["height"] for o in ops})
    solid = [[True] * (len(vs) - 1) for _ in range(len(us) - 1)]
    for i in range(len(us) - 1):
        for j in range(len(vs) - 1):
            um, vm = (us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2
            for o in ops:
                if o["offset"] < um < o["offset"] + o["width"] and o.get("sill", 0) < vm < o.get("sill", 0) + o["height"]:
                    solid[i][j] = False
    return us, vs, solid


def _wall_frame(w):
    a, b = w["start"], w["end"]
    L = math.dist(a, b)
    u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    n = (-u[1], u[0])
    return a, u, n


def _local_rect(kind, element, a, u, n, z0, x0, x1, y0, y1, v0, v1, storey):
    """A rectangle in a wall's local frame (x along, y across, v up) as a world box or prism."""
    pts = [(a[0] + u[0] * x + n[0] * y, a[1] + u[1] * x + n[1] * y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    if abs(u[0]) < 1e-9 or abs(u[1]) < 1e-9:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return _box(kind, element, (min(xs), min(ys), z0 + v0), (max(xs), max(ys), z0 + v1), storey)
    return _prism(kind, element, [(p[0], p[1], z0 + v0) for p in pts], (0, 0, v1 - v0), storey)


def solids(spec):
    """All solids of a building. Raises ValueError for a bridge (not covered yet)."""
    if not isinstance(spec, dict) or spec.get("kind") != "building":
        raise ValueError("The 3D model in Python covers buildings only. Bridges are built by the engine.")
    out = []
    fp = spec["footprint"]
    storeys = spec["storeys"]
    e = WALL_T["ext"] / 2
    ofp = outer_footprint(spec)
    x0, y0, x1, y1 = poly_bbox(ofp)
    ids = opening_ids(spec)
    ops_by_wall = {}
    for o, oid in zip(spec.get("openings", []), ids):
        ops_by_wall.setdefault(o["wall"], []).append((o, oid))

    if storeys[0]["elevation"] > 0.01:
        out.append(_prism("plinth", "footprint", [(p[0], p[1], 0.0) for p in ccw(offset_polygon(fp, e + 0.05))],
                          (0, 0, storeys[0]["elevation"])))

    for st in storeys:
        z0 = st["elevation"]
        th = st.get("slab_thickness", 0.15)
        Hw = st["height"] - th
        name = st["name"]
        for w in spec.get("walls", []):
            if w["storey"] != name:
                continue
            t = wall_t(w)
            pairs = ops_by_wall.get(w["id"], [])
            ops = [o for o, _ in pairs]
            us, vs, solid = wall_grid(w, ops, Hw)
            a, u, n = _wall_frame(w)
            for u0, u1, v0, v1 in _merge_cells(us, vs, solid):
                out.append(_local_rect("wall", w["id"], a, u, n, z0, u0, u1, -t / 2, t / 2, v0, v1, name))
            for o, oid in pairs:
                f = (o.get("fill") or {}).get("type", "window")
                if f == "arch":
                    continue
                s = 0.0 if f == "door" else o.get("sill", 0)
                kind = "door" if f == "door" else "window"
                out.append(_local_rect(kind, oid, a, u, n, z0, o["offset"], o["offset"] + o["width"],
                                       -FRAME_DEPTH / 2, FRAME_DEPTH / 2, s, s + o["height"], name))
        zs = z0 + Hw
        cells = slab_cells(spec, name)
        if cells:
            xs, ys, filled = cells
            for a0, a1, b0, b1 in _merge_cells(xs, ys, filled):
                out.append(_box("slab", name, (a0, b0, zs), (a1, b1, zs + th), name))
        else:
            out.append(_prism("slab", name, [(p[0], p[1], zs) for p in ccw(ofp)], (0, 0, th), name))
        k = 0
        for s in spec.get("stairs", []):
            if s.get("storey") != name:
                continue
            k += 1
            out.extend(_stair(s, st, "stair:%s:%d" % (name, k)))

    top = storeys[-1]["elevation"] + storeys[-1]["height"]
    roof = spec.get("roof") or {}
    if roof.get("type", "flat") == "gable" and is_rect(fp):
        out.extend(_gable(spec, roof, x0, y0, x1, y1, top))
    else:
        ph = roof.get("parapet_height", 1.0)
        if ph:
            out.extend(_ring(ofp, 0.0, -PARAPET_T, top, top + ph, "parapet"))
            out.extend(_ring(ofp, 0.03, -PARAPET_T - 0.03, top + ph, top + ph + 0.06, "coping"))
    out.append(_box("context", "site", (x0 - 1.2, y0 - 1.2, 0), (x1 + 1.2, y1 + 1.2, 0.04)))
    return out


def _stair(s, st, element):
    g = stair_geometry(s, st["height"])
    ox, oy = s["origin"]
    w, d = s["size"]
    z0, fw, tr, rs, per = st["elevation"], g["flight_width"], g["tread"], g["riser"], g["per_flight"]
    run = g["run"]
    out = []
    for k in range(per - 1):
        out.append(_box("stair", element, (ox, oy + k * tr, z0), (ox + fw, oy + (k + 1) * tr, z0 + (k + 1) * rs), st["name"]))
    out.append(_box("stair", element, (ox, oy + run, z0 + per * rs - 0.15), (ox + w, oy + d, z0 + per * rs), st["name"]))
    for k in range(per - 1):
        top = z0 + (per + k + 1) * rs
        out.append(_box("stair", element, (ox + w - fw, oy + run - (k + 1) * tr, top - rs - 0.12),
                        (ox + w, oy + run - k * tr, top), st["name"]))
    return out


def _ring(poly, d_out, d_in, z0, z1, kind):
    a = offset_polygon(poly, d_out)
    b = offset_polygon(poly, d_in)
    n = len(a)
    return [_prism(kind, "roof", [(p[0], p[1], z0) for p in (a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])], (0, 0, z1 - z0))
            for i in range(n)]


def _gable(spec, roof, x0, y0, x1, y1, top):
    W, D = x1 - x0, y1 - y0
    turn = D > W
    Wl, Dl, rise = gable_dims(spec)
    o = roof.get("overhang", 0.5)
    tanp = math.tan(math.radians(roof.get("pitch", 25)))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def R(v):                                   # rotation about Z by 90 degrees when the long side runs along y
        return (-v[1], v[0], v[2]) if turn else (v[0], v[1], v[2])

    def M(p):
        q = R(p)
        return (cx + q[0], cy + q[1], top + q[2])

    out = []
    t = WALL_T["ext"]
    tri = [(-Dl / 2, 0), (Dl / 2, 0), (0, rise)]
    for lx in (-Wl / 2, Wl / 2 - t):            # two gable end walls, one wall thick
        out.append(_prism("wall", "roof", [M((lx, py, pz)) for py, pz in tri], R((t, 0, 0))))
    th = 0.12
    w = Wl + 2 * o
    for sgn in (-1, 1):                         # two roof planes, as the engine's beam(): X along the slope, Z as near up as it gets
        a = (0, sgn * (Dl / 2 + o), -o * tanp + th)
        b = (0, -sgn * 0.05, rise + 0.05 * tanp + th)
        d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        L = math.sqrt(sum(c * c for c in d))
        X = tuple(c / L for c in d)
        up = (0.0, 0.0, 1.0)
        dot = X[2]
        Z = tuple(up[k] - dot * X[k] for k in range(3))
        zl = math.sqrt(sum(c * c for c in Z))
        Z = tuple(c / zl for c in Z)
        Y = (Z[1] * X[2] - Z[2] * X[1], Z[2] * X[0] - Z[0] * X[2], Z[0] * X[1] - Z[1] * X[0])
        base = [tuple(a[k] + Y[k] * sy * w / 2 + Z[k] * sz * th / 2 for k in range(3))
                for sy, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        out.append(_prism("roof", "roof", [M(p) for p in base], R(d)))
    return out


# ---------------------------------------------------------------- measuring
def _polygon_area_vector(pts):
    """Newell's method: the area vector of a flat polygon in 3D."""
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1, z1 = pts[i]
        x2, y2, z2 = pts[(i + 1) % n]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx / 2, ny / 2, nz / 2


def volume(s):
    if s["shape"] == "box":
        return (s["max"][0] - s["min"][0]) * (s["max"][1] - s["min"][1]) * (s["max"][2] - s["min"][2])
    a = _polygon_area_vector(s["base"])
    e = s["extrude"]
    return abs(a[0] * e[0] + a[1] * e[1] + a[2] * e[2])


def volumes(solid_list):
    """Volume by kind, in cubic metres."""
    out = {}
    for s in solid_list:
        out[s["kind"]] = out.get(s["kind"], 0.0) + volume(s)
    return {k: round(v, 6) for k, v in sorted(out.items())}


def bounds(solid_list, skip=("context",)):
    """[min xyz, max xyz] over all solids, leaving out scenery."""
    lo, hi = [1e18] * 3, [-1e18] * 3
    for s in solid_list:
        if s["kind"] in skip:
            continue
        pts = [s["min"], s["max"]] if s["shape"] == "box" else \
            s["base"] + [[p[k] + s["extrude"][k] for k in range(3)] for p in s["base"]]
        for p in pts:
            for k in range(3):
                lo[k] = min(lo[k], p[k])
                hi[k] = max(hi[k], p[k])
    return [[_r(c) for c in lo], [_r(c) for c in hi]]
