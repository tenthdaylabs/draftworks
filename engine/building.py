"""Building builder: storeys, walls with openings, windows, doors, slabs, stairs, roof."""
import math
import bmesh
from mathutils import Matrix, Vector
from core import MATS, box, prism, beam, grid_solid, grid_slab, finish, mat, ground, progress
from shared import look
from shared.geom import is_rect, offset_polygon, point_in_poly, poly_bbox
from shared.rules import WALL_T, outer_footprint, stair_geometry
from shared.quantities import PARAPET_T, gable_dims, slab_cells


def build(spec):
    fp = spec["footprint"]
    fin = spec.get("finish") or {}
    m_wall = mat("plaster", fin.get("wall"))
    m_acc = mat("accent", fin.get("accent"))
    m_frame, m_glass, m_wood, m_conc = mat("frame"), mat("glass"), mat("wood"), mat("concrete")
    # One material per coloured part (shared/look.py). A part that has the colour it always had keeps the very same
    # material, so a spec without the look keys builds exactly as before.
    today = {"plaster": (m_wall, fin.get("wall")), "accent": (m_acc, fin.get("accent")), "frame": (m_frame, None),
             "wood": (m_wood, None), "concrete": (m_conc, None), "roof_tile": (None, None)}

    def part_mat(part, base):
        c = look.colour(spec, part)
        m, arg = today[base]
        if m is not None and c == (arg or MATS[base][0]).upper():
            return m
        return mat(base, c)

    M = {}
    for part, base in (("wall", "plaster"), ("parapet", "plaster"), ("plinth", "accent"), ("slab", "accent"), ("coping", "accent"), ("band", "accent"),
                       ("sill", "accent"), ("sunshade", "accent"), ("canopy", "accent"), ("frame", "frame"),
                       ("door_frame", "frame"), ("door", "wood"), ("steps", "concrete")):
        M[part] = part_mat(part, base)
    roof_c = look.colour(spec, "roof")
    M["roof"] = mat("roof_tile") if roof_c == MATS["roof_tile"][0].upper() else mat("roof_tile", roof_c)
    storeys = spec["storeys"]
    ext_t = WALL_T["ext"]
    e = ext_t / 2
    rect = is_rect(fp)
    ofp = outer_footprint(spec)
    x0, y0, x1, y1 = poly_bbox(ofp)

    # plinth, 50 mm proud of the outer wall face
    if storeys[0]["elevation"] > 0.01:
        bm = bmesh.new()
        prism(bm, offset_polygon(fp, e + 0.05), 0, storeys[0]["elevation"])
        finish(bm, "plinth", [M["plinth"]], "plinth")

    openings = {}
    for o in spec.get("openings", []):
        openings.setdefault(o["wall"], []).append(o)
    stairs = {}
    for s in spec.get("stairs", []):
        stairs.setdefault(s["storey"], []).append(s)
    bands = {nm: (b0, b1) for nm, b0, b1 in look.band_levels(spec)}

    for si, st in enumerate(storeys):
        progress(10 + int(40 * si / len(storeys)), "Building storey %s" % st["name"])
        z0 = st["elevation"]
        th = st.get("slab_thickness", 0.15)
        Hw = st["height"] - th
        if st["name"] in bands:                  # floor band at the foot of this storey, outside the wall face
            _ring(ofp, look.bands(spec)["projection"], 0.0, bands[st["name"]][0], bands[st["name"]][1], "band_" + st["name"],
                  [M["band"]], "band", storey=st["name"])
        for w in spec.get("walls", []):
            if w["storey"] != st["name"]:
                continue
            t = w.get("thickness", WALL_T.get(w.get("type", "int"), 0.115))
            a, b = Vector(w["start"]), Vector(w["end"])
            L = (b - a).length
            u = (b - a) / L
            ext = w.get("type") == "ext"
            ee = e if ext else 0.0
            n = Vector((-u.y, u.x))
            mid = (a + b) / 2 + n * 0.3
            out = -1.0 if point_in_poly(mid.x, mid.y, fp) else 1.0   # +n points outside the footprint
            Mw = Matrix.Translation((a.x, a.y, z0)) @ Matrix.Rotation(math.atan2(u.y, u.x), 4, "Z")
            ops = openings.get(w["id"], [])
            us = sorted({-ee, L - ee} | {o["offset"] for o in ops} | {o["offset"] + o["width"] for o in ops})
            vs = sorted({0.0, Hw} | {o.get("sill", 0) for o in ops} | {o.get("sill", 0) + o["height"] for o in ops})
            solid = [[True] * (len(vs) - 1) for _ in range(len(us) - 1)]
            for i in range(len(us) - 1):
                for j in range(len(vs) - 1):
                    um, vm = (us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2
                    for o in ops:
                        if o["offset"] < um < o["offset"] + o["width"] and o.get("sill", 0) < vm < o.get("sill", 0) + o["height"]:
                            solid[i][j] = False
            bm = bmesh.new()
            wc = look.wall_colour(spec, w)
            m_w = M["wall"] if wc == look.colour(spec, "wall") else mat("plaster", wc)
            # An exterior wall owns the corner at its start. The end of that corner lies in the face of the wall before it in
            # the loop, so it takes that wall's colour: a feature wall's colour then stops at the corner on both faces.
            prev = look.previous_wall(spec, w)
            pc = look.wall_colour(spec, prev) if prev else wc
            mats = [m_w] if pc == wc else [m_w, M["wall"] if pc == look.colour(spec, "wall") else mat("plaster", pc)]
            grid_solid(bm, us, vs, solid, t, start_mi=1 if len(mats) > 1 else None)
            finish(bm, "wall_" + w["id"], mats, "wall", Mw, storey=st["name"], wall_type=w.get("type", "int"))
            for k, o in enumerate(ops):
                _fill(spec, o, k, w, t, out, ext, Mw, z0, M, m_glass, st["name"])
        # slab over this storey (floor of the next one, or the roof slab)
        zs = z0 + Hw
        cells = slab_cells(spec, st["name"])     # same grid the quantities use
        bm = bmesh.new()
        if cells:
            grid_slab(bm, *cells, zs, zs + th)
        else:                                    # non-orthogonal footprint: one solid slab, no stair hole
            prism(bm, ofp, zs, zs + th)
        finish(bm, "slab_" + st["name"], [M["slab"]], "slab", storey=st["name"])
        for s in stairs.get(st["name"], []):
            _stair(s, st, m_conc)

    progress(55, "Building the roof")
    top = storeys[-1]["elevation"] + storeys[-1]["height"]
    roof = spec.get("roof") or {}
    if roof.get("type", "flat") == "gable" and rect:
        _gable(spec, roof, x0, y0, x1, y1, top, M["wall"], M["roof"])
    else:
        ph = roof.get("parapet_height", 1.0)
        if ph:
            _ring(ofp, 0.0, -PARAPET_T, top, top + ph, "parapet", [M["parapet"]], "parapet")
            _ring(ofp, 0.03, -PARAPET_T - 0.03, top + ph, top + ph + 0.06, "coping", [M["coping"]], "coping")
    r = max(x1 - x0, y1 - y0)
    ground(max(400.0, r * 30))
    bm = bmesh.new()   # paved apron and front path
    box(bm, (x0 - 1.2, y0 - 1.2, 0), (x1 + 1.2, y1 + 1.2, 0.04))
    finish(bm, "apron", [mat("paving")], "context")


def _ring(poly, d_out, d_in, z0, z1, name, mats, kind, **props):
    """A wall ring along a polygon, built as one mitred strip per edge so corners neither overlap nor gap."""
    a = offset_polygon(poly, d_out)
    b = offset_polygon(poly, d_in)
    bm = bmesh.new()
    n = len(a)
    for i in range(n):
        j = (i + 1) % n
        prism(bm, [a[i], a[j], b[j], b[i]], z0, z1)
    finish(bm, name, mats, kind, **props)


def _fill(spec, o, k, w, t, out, ext, M, z0, P, m_glass, storey):
    """Frames, glass, door leaf, and on an outside wall the sill, sunshade, main door canopy and steps. P holds the part
    materials. Material slots: window [frame, glass, sill, sunshade], door [door frame, door, canopy, steps]."""
    f = (o.get("fill") or {}).get("type", "window")
    if f == "arch":
        return
    a, wd, s, h = o["offset"], o["width"], o.get("sill", 0), o["height"]
    fr, fd = 0.06, 0.08
    bm = bmesh.new()
    if f in ("window", "vent"):
        box(bm, (a, -fd / 2, s), (a + fr, fd / 2, s + h), 0)
        box(bm, (a + wd - fr, -fd / 2, s), (a + wd, fd / 2, s + h), 0)
        box(bm, (a + fr, -fd / 2, s), (a + wd - fr, fd / 2, s + fr), 0)
        box(bm, (a + fr, -fd / 2, s + h - fr), (a + wd - fr, fd / 2, s + h), 0)
        if wd > 1.0:
            box(bm, (a + wd / 2 - fr / 2, -fd / 2, s + fr), (a + wd / 2 + fr / 2, fd / 2, s + h - fr), 0)
        box(bm, (a + fr, -0.006, s + fr), (a + wd - fr, 0.006, s + h - fr), 1)
        if ext:
            ya, yb = sorted((out * t / 2, out * (t / 2 + 0.07)))
            box(bm, (a - 0.08, ya, s - 0.06), (a + wd + 0.08, yb, s), 2)
            on, depth = look.sunshades(spec)
            if f == "window" and on:
                ya, yb = sorted((out * t / 2, out * (t / 2 + depth)))
                box(bm, (a - 0.15, ya, s + h + 0.08), (a + wd + 0.15, yb, s + h + 0.08 + look.SUNSHADE_THICKNESS), 3)
        finish(bm, "window_%s_%d" % (w["id"], k), [P["frame"], m_glass, P["sill"], P["sunshade"]], "window", M, storey=storey)
    elif f == "door":
        box(bm, (a, -fd / 2, 0), (a + fr, fd / 2, h), 0)
        box(bm, (a + wd - fr, -fd / 2, 0), (a + wd, fd / 2, h), 0)
        box(bm, (a + fr, -fd / 2, h - fr), (a + wd - fr, fd / 2, h), 0)
        box(bm, (a + fr, -0.02, 0.01), (a + wd - fr, 0.02, h - fr), 1)
        if ext and (o.get("fill") or {}).get("main"):
            c = look.canopy(spec)
            if c["on"]:
                ya, yb = sorted((out * t / 2, out * (t / 2 + c["depth"])))
                so = c["side_overhang"]
                box(bm, (a - so, ya, h + 0.15), (a + wd + so, yb, h + 0.15 + look.CANOPY_THICKNESS), 2)      # canopy
            sp = look.steps(spec)
            tr, so = sp["tread"], sp["side_overhang"]
            n = max(1, int(math.ceil(z0 / 0.16)))
            for i in range(n):            # entrance steps down to ground: a 0.6 m landing at the door, then one tread a step
                ya, yb = sorted((out * (t / 2 + (0 if i == 0 else 0.6 + tr * (i - 1))), out * (t / 2 + 0.6 + tr * i)))
                box(bm, (a - so, ya, -z0), (a + wd + so, yb, -z0 * i / n), 3)
        finish(bm, "door_%s_%d" % (w["id"], k), [P["door_frame"], P["door"], P["canopy"], P["steps"]], "door", M, storey=storey)


def _stair(s, st, m):
    g = stair_geometry(s, st["height"])
    ox, oy = s["origin"]
    w, d = s["size"]
    z0, fw, tr, rs, per = st["elevation"], g["flight_width"], g["tread"], g["riser"], g["per_flight"]
    run = g["run"]
    bm = bmesh.new()
    for k in range(per - 1):
        box(bm, (ox, oy + k * tr, z0), (ox + fw, oy + (k + 1) * tr, z0 + (k + 1) * rs))
    box(bm, (ox, oy + run, z0 + per * rs - 0.15), (ox + w, oy + d, z0 + per * rs))
    for k in range(per - 1):
        top = z0 + (per + k + 1) * rs
        box(bm, (ox + w - fw, oy + run - (k + 1) * tr, top - rs - 0.12), (ox + w, oy + run - k * tr, top))
    finish(bm, "stair_" + st["name"], [m], "stair", storey=st["name"])


def _gable(spec, roof, x0, y0, x1, y1, top, m_wall, m_roof):
    W, D = x1 - x0, y1 - y0
    turn = D > W
    Wl, Dl, rise = gable_dims(spec)
    o = roof.get("overhang", 0.5)
    tanp = math.tan(math.radians(roof.get("pitch", 25)))
    M = Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, top)) @ Matrix.Rotation(math.pi / 2 if turn else 0, 4, "Z")
    bm = bmesh.new()   # two gable end walls: triangle in local (y, z), one wall thick, at each end
    t = WALL_T["ext"]
    tri = [(-Dl / 2, 0), (Dl / 2, 0), (0, rise)]
    prism(bm, tri, -Wl / 2, -Wl / 2 + t)
    prism(bm, tri, Wl / 2 - t, Wl / 2)
    swap = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    finish(bm, "gable_walls", [m_wall], "wall", M @ swap, wall_type="gable")
    bm = bmesh.new()
    th = 0.12
    for sgn in (-1, 1):
        beam(bm, (0, sgn * (Dl / 2 + o), -o * tanp + th), (0, -sgn * 0.05, rise + 0.05 * tanp + th), Wl + 2 * o, th)
    finish(bm, "roof", [m_roof], "roof", M)
