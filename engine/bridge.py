"""Bridge builder: girder, through-truss and cable-stayed types on a straight alignment along +X."""
import bmesh
from mathutils import Matrix
from core import box, prism, beam, finish, mat, ground, progress
from shared.drawings import bridge_layout

XZ = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # local (x, y, z) -> world (x, -z, y)


def build(spec):
    g = bridge_layout(spec)
    L, width, top, soffit = g["length"], g["width"], g["deck_top"], g["soffit"]
    cw, fpw, bar = spec["carriageway"], spec.get("footpath", 0), spec.get("barrier", 0.45)
    conc, dark = mat("concrete"), mat("concrete_dark")
    hw = width / 2
    progress(12, "Building the deck")
    bm = bmesh.new()
    box(bm, (0, -hw, top - g["deck_t"]), (L, hw, top), 0)
    box(bm, (0, -cw / 2, top), (L, cw / 2, top + 0.05), 1)
    if fpw > 0:
        for sgn in (-1, 1):
            ya, yb = sorted((sgn * cw / 2, sgn * (cw / 2 + fpw)))
            box(bm, (0, ya, top), (L, yb, top + 0.2), 2)
    finish(bm, "deck", [conc, mat("asphalt"), mat("paving")], "deck")
    bm = bmesh.new()
    for sgn in (-1, 1):
        ya, yb = sorted((sgn * (hw - bar), sgn * hw))
        box(bm, (0, ya, top), (L, yb, top + 1.1))
    finish(bm, "barriers", [conc], "barrier")
    bm = bmesh.new()   # lane markings
    lanes = spec.get("lanes", 2)
    lane_w = (cw - 0.5) / lanes
    for i in range(1, lanes):
        y = -cw / 2 + 0.25 + i * lane_w
        x = 1.5
        while x + 3 < L:
            box(bm, (x, y - 0.075, top + 0.05), (x + 3, y + 0.075, top + 0.058))
            x += 9
    for sgn in (-1, 1):
        box(bm, (0, sgn * (cw / 2 - 0.2) - 0.06, top + 0.05), (L, sgn * (cw / 2 - 0.2) + 0.06, top + 0.058))
    finish(bm, "markings", [mat("paint")], "marking")

    t = g["type"]
    if t == "girder":
        _girders(spec, g, conc)
    elif t == "truss":
        _truss(spec, g)
    else:
        _girders(spec, g, conc)
        _cables(spec, g, conc)

    progress(45, "Building piers and abutments")
    ptype = (spec.get("piers") or {}).get("type", "hammerhead")
    inner = g["supports"][1:-1]
    for i, x in enumerate(inner):
        if t == "cable_stayed":
            continue
        _pier(x, ptype, hw, soffit, conc, i)
    for i, (x, sgn) in enumerate(((0, -1), (L, 1))):
        bm = bmesh.new()
        xa, xb = sorted((x, x + sgn * 2.5))
        box(bm, (xa, -hw - 0.3, 0), (xb, hw + 0.3, top))
        finish(bm, "abutment_%d" % i, [dark], "abutment")
        run = top / 0.07
        bm = bmesh.new()
        x_in, x_out = x + sgn * 2.5, x + sgn * (2.5 + run)
        prism(bm, [(x_in, 0), (x_out, 0), (x_in, top - 0.06)] if sgn > 0 else [(x_out, 0), (x_in, 0), (x_in, top - 0.06)], -hw - 2.5, hw + 2.5)
        finish(bm, "embankment_%d" % i, [mat("grass")], "context", XZ)
        bm = bmesh.new()
        prism(bm, [(x_in, 0), (x_out, 0.03), (x_in, top + 0.05)] if sgn > 0 else [(x_out, 0.03), (x_in, 0), (x_in, top + 0.05)], -cw / 2, cw / 2)
        finish(bm, "approach_%d" % i, [mat("asphalt")], "context", XZ)

    R = max(600.0, L * 8)
    ground(R)
    bm = bmesh.new()
    cr = spec.get("crossing", "road")
    if cr == "river":
        box(bm, (g["supports"][0] + 4, -R, 0), (g["supports"][-1] - 4, R, 0.05))
        finish(bm, "river", [mat("water")], "context", wide=True)
    else:
        k = len(spec["spans"]) // 2
        xm = (g["supports"][k] + g["supports"][k + 1]) / 2
        box(bm, (xm - 5, -R, 0), (xm + 5, R, 0.04))
        finish(bm, "road_below", [mat("asphalt")], "context", wide=True)


def _girders(spec, g, conc):
    gs = spec.get("girders") or {"count": 4, "depth": 1.2, "width": 0.5}
    n, gw = gs["count"], gs.get("width", 0.5)
    hw = g["width"] / 2
    bm = bmesh.new()
    for i in range(n):
        y = (-hw + 0.9) + (2 * hw - 1.8) * (i / (n - 1) if n > 1 else 0.5)
        box(bm, (0, y - gw / 2, g["soffit"]), (g["length"], y + gw / 2, g["soffit"] + gs["depth"]))
    for x in g["supports"]:                                    # diaphragms over supports
        box(bm, (max(0, x - 0.25), -hw + 0.9, g["soffit"] + 0.15), (min(g["length"], x + 0.25), hw - 0.9, g["soffit"] + gs["depth"]))
    finish(bm, "girders", [conc], "girder")


def _pier(x, ptype, hw, soffit, conc, i):
    bm = bmesh.new()
    cap = 1.2
    if ptype == "wall":
        box(bm, (x - 0.6, -hw + 0.6, 0), (x + 0.6, hw - 0.6, soffit))
    else:
        box(bm, (x - 0.9, -hw + 0.6, soffit - cap), (x + 0.9, hw - 0.6, soffit))
        if ptype == "twin":
            for sgn in (-1, 1):
                box(bm, (x - 0.7, sgn * hw * 0.5 - 0.7, 0), (x + 0.7, sgn * hw * 0.5 + 0.7, soffit - cap))
        else:
            box(bm, (x - 0.8, -min(1.5, hw * 0.35), 0), (x + 0.8, min(1.5, hw * 0.35), soffit - cap))
    box(bm, (x - 2.0, -hw * 0.7, -0.3), (x + 2.0, hw * 0.7, 0.25))
    finish(bm, "pier_%d" % i, [conc], "pier")


def _truss(spec, g):
    tr = spec["truss"]
    d = tr["depth"]
    hw = g["width"] / 2
    yb = hw + 0.35
    zb, zt = g["deck_top"] - 0.3, g["deck_top"] - 0.3 + d
    bm = bmesh.new()
    for i in range(len(spec["spans"])):
        xa, xb = g["supports"][i], g["supports"][i + 1]
        n = max(2, int(round((xb - xa) / tr["panel"])))
        step = (xb - xa) / n
        for sgn in (-1, 1):
            y = sgn * yb
            beam(bm, (xa, y, zb), (xb, y, zb), 0.45, 0.6)
            beam(bm, (xa + step / 2, y, zt), (xb - step / 2, y, zt), 0.45, 0.5)
            for k in range(n):
                beam(bm, (xa + k * step, y, zb), (xa + (k + 0.5) * step, y, zt), 0.35)
                beam(bm, (xa + (k + 0.5) * step, y, zt), (xa + (k + 1) * step, y, zb), 0.35)
        for k in range(n):
            beam(bm, (xa + (k + 0.5) * step, -yb, zt), (xa + (k + 0.5) * step, yb, zt), 0.3)
            if k < n - 1:
                beam(bm, (xa + (k + 0.5) * step, -yb, zt), (xa + (k + 1.5) * step, yb, zt), 0.18)
        for k in range(n + 1):
            box(bm, (xa + k * step - 0.2, -yb, g["soffit"]), (xa + k * step + 0.2, yb, g["deck_top"] - g["deck_t"]))
    finish(bm, "truss", [mat("steel")], "truss")


def _cables(spec, g, conc):
    c = spec["cable"]
    ph, n = c["pylon_height"], c["cables_per_side"]
    hw = g["width"] / 2
    top = g["deck_top"]
    yl = hw + 1.4
    bmc = bmesh.new()
    for pi, i in enumerate((1, 2)):
        x = g["supports"][i]
        bm = bmesh.new()
        for sgn in (-1, 1):
            box(bm, (x - 1.5, sgn * yl - 1.0, 0), (x + 1.5, sgn * yl + 1.0, top + ph))
        box(bm, (x - 1.2, -yl, g["soffit"] - 1.8), (x + 1.2, yl, g["soffit"]))
        box(bm, (x - 1.0, -yl, top + ph * 0.86), (x + 1.0, yl, top + ph * 0.86 + 1.6))
        box(bm, (x - 4, -yl - 3, -0.3), (x + 4, yl + 3, 0.3))
        finish(bm, "pylon_%d" % pi, [conc], "pylon")
        reaches = ((-1, spec["spans"][0] if i == 1 else spec["spans"][1] / 2),
                   (1, spec["spans"][1] / 2 if i == 1 else spec["spans"][2]))
        for side, reach in reaches:
            for k in range(1, n + 1):
                for sgn in (-1, 1):
                    beam(bmc, (x + side * reach * 0.95 * k / n, sgn * (hw - 0.2), top + 0.2),
                         (x + side * 1.2, sgn * (yl - 1.0), top + ph * (0.55 + 0.42 * k / n)), 0.14)
    finish(bmc, "cables", [mat("cable")], "cable")
