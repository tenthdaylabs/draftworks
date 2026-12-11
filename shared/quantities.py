"""Concept quantities from the spec. Pure Python, no Blender.

These are quantities of the model geometry, worked out the same way the engine builds it.
They are not a bill of quantities for tendering: no wastage, no lintels, no reinforcement,
no foundations below the plinth, no finishes beyond the lines listed.
"""
import csv
import io
import math

from . import look
from .geom import grid_area, grid_cells, is_orthogonal, offset_polygon, on_segment, perimeter, poly_area  # noqa: F401
from .rules import WALL_T, outer_footprint, plot_numbers, room_clear, wall_len, wall_t
from .drawings import bridge_layout

NOTE = "Concept quantities from the model geometry. Not a bill of quantities for tendering."
PARAPET_T = 0.15
WEARING = 0.05      # asphalt on the carriageway, m
KERB_FILL = 0.2     # raised footpath, m

# Rate keys the user can fill in. Blank by default: no prices are built in.
RATE_KEYS = {
    "building": [("brickwork", "Brickwork, per cu m", "m3"), ("concrete", "Slab concrete, per cu m", "m3"),
                 ("plaster", "Plaster, per sq m", "m2"), ("flooring", "Flooring, per sq m", "m2"),
                 ("parapet", "Parapet wall, per m run", "m")],
    "bridge": [("concrete", "Concrete, per cu m", "m3"), ("cable", "Stay cable, per m", "m"),
               ("truss", "Truss member, per m", "m"), ("deck_area", "Deck, per sq m (all in)", "m2")],
}


def _r(x, n=3):
    return round(x + 0.0, n)


def _line(group, key, label, qty, unit, rate_key=None):
    return {"group": group, "key": key, "label": label, "qty": _r(qty), "unit": unit, "rate_key": rate_key}


def quantities(spec, rates=None):
    if spec.get("kind") == "bridge":
        q = _bridge(spec)
    else:
        q = _building(spec)
    q["note"] = NOTE
    q["cost"] = cost(q, rates or {})
    return q


def cost(q, rates):
    """Rough cost from the rates the user typed. Lines without a rate are left out and listed."""
    items, missing = [], []
    for ln in q["lines"]:
        k = ln.get("rate_key")
        if not k:
            continue
        r = rates.get(k)
        if r in (None, ""):
            missing.append(k)
            continue
        try:
            r = float(r)
        except (TypeError, ValueError):
            missing.append(k)
            continue
        items.append({"key": ln["key"], "label": ln["label"], "qty": ln["qty"], "unit": ln["unit"], "rate": r, "amount": _r(r * ln["qty"], 2)})
    return {"items": items, "total": _r(sum(i["amount"] for i in items), 2) if items else None,
            "missing": sorted(set(missing))}


# ---------------------------------------------------------------- building
def slab_cells(spec, storey_name):
    """Grid of the slab over a storey, the same one the engine builds. None for non-orthogonal footprints."""
    ofp = outer_footprint(spec)
    if not is_orthogonal(ofp):
        return None
    voids = [(s["origin"][0], s["origin"][1], s["origin"][0] + s["size"][0], s["origin"][1] + s["size"][1])
             for s in spec.get("stairs", []) if s.get("storey") == storey_name]
    return grid_cells(ofp, voids)


def wall_extent(w):
    """Exterior walls are built from -t/2 to L - t/2 along their run, so a loop closes with no overlap."""
    return wall_len(w)


def gable_dims(spec):
    ofp = outer_footprint(spec)
    xs = [p[0] for p in ofp]
    ys = [p[1] for p in ofp]
    W, D = max(xs) - min(xs), max(ys) - min(ys)
    Wl, Dl = (D, W) if D > W else (W, D)
    rise = Dl / 2 * math.tan(math.radians((spec.get("roof") or {}).get("pitch", 25)))
    return Wl, Dl, rise


def _building(s):
    storeys = s["storeys"]
    ofp = outer_footprint(s)
    built = poly_area(ofp)
    ops_by_wall = {}
    for o in s.get("openings", []):
        ops_by_wall.setdefault(o["wall"], []).append(o)
    lines = []
    floors = []
    walls_gross = 0.0
    junction = 0.0
    plaster = 0.0
    slab_total = 0.0
    floor_total = 0.0
    len_by_type = {"ext": 0.0, "int": 0.0}
    rooms_out = []
    for st in storeys:
        Hw = st["height"] - st.get("slab_thickness", 0.15)
        th = st.get("slab_thickness", 0.15)
        walls = [w for w in s.get("walls", []) if w["storey"] == st["name"]]
        L = {"ext": 0.0, "int": 0.0}
        vol = 0.0
        for w in walls:
            t = wall_t(w)
            Lw = wall_extent(w)
            typ = "ext" if w.get("type") == "ext" else "int"
            L[typ] += Lw
            op_area = sum(o["width"] * o["height"] for o in ops_by_wall.get(w["id"], []))
            vol += Lw * Hw * t - op_area * t
            plaster += 2 * (Lw * Hw - op_area)
            if typ == "int":
                for end in (w["start"], w["end"]):
                    for o in walls:
                        if o is not w and on_segment(end, o["start"], o["end"], 1e-3):
                            junction += wall_t(o) / 2 * t * Hw
                            break
        cells = slab_cells(s, st["name"])
        slab_area = grid_area(*cells) if cells else built
        slab_v = slab_area * th
        floor_area = 0.0
        for r in s.get("rooms", []):
            if r.get("storey") != st["name"]:
                continue
            a = poly_area(room_clear(s, r))
            floor_area += a
            rooms_out.append({"storey": st["name"], "name": r.get("name", ""), "usage": r.get("usage", "habitable"),
                              "carpet_m2": _r(a, 2), "carpet_sqft": _r(a * 10.7639, 1)})
        walls_gross += vol
        slab_total += slab_v
        floor_total += floor_area
        for k in L:
            len_by_type[k] += L[k]
        floors.append({"storey": st["name"], "built_up_m2": _r(built, 2), "built_up_sqft": _r(built * 10.7639, 1),
                       "carpet_m2": _r(floor_area, 2), "ext_wall_m": _r(L["ext"], 2), "int_wall_m": _r(L["int"], 2),
                       "wall_m3": _r(vol), "slab_m2": _r(slab_area, 2), "slab_m3": _r(slab_v)})
    roof = s.get("roof") or {}
    gable_v = 0.0
    if roof.get("type") == "gable":
        Wl, Dl, rise = gable_dims(s)
        t = WALL_T["ext"]
        gable_v = 2 * (Dl * rise / 2) * t
        plaster += 2 * 2 * (Dl * rise / 2)
        walls_gross += gable_v
    parapet_len = parapet_v = 0.0
    ph = roof.get("parapet_height", 1.0) if roof.get("type", "flat") == "flat" else 0
    if ph:
        parapet_len = perimeter(ofp)
        parapet_v = (built - poly_area(offset_polygon(ofp, -PARAPET_T))) * ph
    n = len(storeys)
    g = "Areas"
    lines += [_line(g, "built_up_floor", "Built-up area per floor", built, "m2"),
              _line(g, "built_up_total", "Built-up area, all %d floor%s" % (n, "s" if n > 1 else ""), built * n, "m2"),
              _line(g, "carpet_total", "Carpet area, all rooms", floor_total, "m2"),
              _line(g, "flooring", "Flooring area (same as carpet area)", floor_total, "m2", "flooring")]
    g = "Walls"
    lines += [_line(g, "ext_wall_len", "Exterior wall length, all floors", len_by_type["ext"], "m"),
              _line(g, "int_wall_len", "Interior wall length, all floors", len_by_type["int"], "m"),
              _line(g, "walls_gross", "Wall volume, wall by wall, openings out", walls_gross, "m3"),
              _line(g, "junctions", "Overlap where interior walls run into other walls", junction, "m3"),
              _line(g, "brickwork", "Brickwork, net of openings and overlaps", walls_gross - junction, "m3", "brickwork"),
              _line(g, "plaster", "Plaster, both faces, openings out", plaster, "m2", "plaster")]
    if gable_v:
        lines.append(_line(g, "gable_walls", "Gable end walls (in the brickwork above)", gable_v, "m3"))
    g = "Concrete"
    lines.append(_line(g, "slab_concrete", "Slab concrete, all slabs, stair holes out", slab_total, "m3", "concrete"))
    g = "Roof"
    if ph:
        lines += [_line(g, "parapet_len", "Parapet length", parapet_len, "m", "parapet"),
                  _line(g, "parapet_vol", "Parapet volume (%.2f m thick, %.2f m high)" % (PARAPET_T, ph), parapet_v, "m3")]
    levels = look.band_levels(s)
    if levels:
        b = look.bands(s)
        g = "Elevation"
        band_v = band_volume(s) * len(levels)
        lines.append(_line(g, "band_vol", "Floor bands, %d level%s (%.2f m high, %.3f m proud)"
                           % (len(levels), "s" if len(levels) > 1 else "", b["height"], b["projection"]), band_v, "m3"))
    pn = plot_numbers(s)
    if pn:
        g = "Plot"
        lines += [_line(g, "plot_area", "Plot area", pn["plot_area"], "m2"),
                  _line(g, "coverage", "Ground coverage (ground floor built-up over plot area)", pn["coverage_pct"], "%"),
                  _line(g, "fsi", "FSI, floor area ratio (all floors built-up over plot area)", pn["fsi"], "ratio")]
    return {"kind": "building", "lines": lines, "floors": floors, "rooms": rooms_out, "schedule": schedule(s),
            "check": dict({"walls_m3": _r(walls_gross), "slabs_m3": _r(slab_total)},
                          **({"bands_m3": _r(band_volume(s) * len(levels))} if levels else {}))}


def band_volume(s):
    """Volume of one floor band: a ring outside the outer wall face, as the engine builds it."""
    b = look.bands(s)
    ofp = outer_footprint(s)
    return (poly_area(offset_polygon(ofp, b["projection"])) - poly_area(ofp)) * b["height"]


def schedule(s):
    """Door and window schedule: type, size, count."""
    names = {"door": "Door", "window": "Window", "vent": "Ventilator", "arch": "Opening, no shutter"}
    rows = {}
    for o in s.get("openings", []):
        f = o.get("fill") or {}
        t = f.get("type", "window")
        label = "Main door" if t == "door" and f.get("main") else names[t]
        k = (label, _r(o["width"], 2), _r(o["height"], 2), _r(o.get("sill", 0), 2))
        rows[k] = rows.get(k, 0) + 1
    order = ["Main door", "Door", "Window", "Ventilator", "Opening, no shutter"]
    return [{"type": k[0], "width": k[1], "height": k[2], "sill": k[3], "count": c}
            for k, c in sorted(rows.items(), key=lambda kv: (order.index(kv[0][0]), -kv[0][1], -kv[0][2]))]


# ---------------------------------------------------------------- bridge
def truss_members(spec, g):
    """Same members the engine builds: chords, diagonals, top struts and top bracing. Returns (count, total length)."""
    tr = spec["truss"]
    d = tr["depth"]
    yb = g["width"] / 2 + 0.35
    count, total = 0, 0.0
    for i in range(len(spec["spans"])):
        xa, xb = g["supports"][i], g["supports"][i + 1]
        n = max(2, int(round((xb - xa) / tr["panel"])))
        step = (xb - xa) / n
        diag = math.hypot(step / 2, d)
        for _ in (-1, 1):
            total += (xb - xa) + (xb - xa - step) + 2 * n * diag
            count += 2 + 2 * n
        total += n * 2 * yb + (n - 1) * math.hypot(step, 2 * yb)
        count += n + (n - 1)
    return count, total


def cable_lengths(spec, g):
    c = spec["cable"]
    ph, n = c["pylon_height"], c["cables_per_side"]
    hw = g["width"] / 2
    yl = hw + 1.4
    top = g["deck_top"]
    count, total = 0, 0.0
    for i in (1, 2):
        x = g["supports"][i]
        reaches = ((-1, spec["spans"][0] if i == 1 else spec["spans"][1] / 2),
                   (1, spec["spans"][1] / 2 if i == 1 else spec["spans"][2]))
        for side, reach in reaches:
            for k in range(1, n + 1):
                for _ in (-1, 1):
                    a = (x + side * reach * 0.95 * k / n, hw - 0.2, top + 0.2)
                    b = (x + side * 1.2, yl - 1.0, top + ph * (0.55 + 0.42 * k / n))
                    total += math.dist(a, b)
                    count += 1
    return count, total


def pier_volume(ptype, hw, soffit):
    cap = 1.2
    v = 4.0 * (1.4 * hw) * 0.55                          # footing
    if ptype == "wall":
        return v + 1.2 * (2 * hw - 1.2) * soffit
    v += 1.8 * (2 * hw - 1.2) * cap
    if ptype == "twin":
        return v + 2 * 1.4 * 1.4 * (soffit - cap)
    return v + 1.6 * 2 * min(1.5, hw * 0.35) * (soffit - cap)


def _bridge(s):
    g = bridge_layout(s)
    L, width, dk = g["length"], g["width"], g["deck_t"]
    cw, fp = s["carriageway"], s.get("footpath", 0)
    t = g["type"]
    hw = width / 2
    lines = []
    deck_slab = L * width * dk
    wearing = L * cw * WEARING
    kerb = 2 * L * fp * KERB_FILL if fp > 0 else 0.0
    grp = "Deck"
    lines += [_line(grp, "deck_area", "Deck area (%.2f m wide)" % width, L * width, "m2", "deck_area"),
              _line(grp, "deck_slab", "Deck slab concrete (%.2f m thick)" % dk, deck_slab, "m3", "concrete"),
              _line(grp, "wearing", "Wearing course on the carriageway (%.2f m)" % WEARING, wearing, "m3"),
              _line(grp, "kerb_fill", "Raised footpath fill (%.2f m)" % KERB_FILL, kerb, "m3")]
    if t in ("girder", "cable_stayed"):
        gs = s["girders"]
        gv = gs["count"] * gs.get("width", 0.5) * gs["depth"] * L
        grp = "Girders"
        lines += [_line(grp, "girder_count", "Girders (each runs the full length)", gs["count"], "nos"),
                  _line(grp, "girder_len", "Girder length, total", gs["count"] * L, "m"),
                  _line(grp, "girder_vol", "Girder concrete (%.2f x %.2f m section)" % (gs.get("width", 0.5), gs["depth"]), gv, "m3", "concrete"),
                  _line(grp, "diaphragms", "Diaphragms over supports", len(g["supports"]), "nos")]
    inner = g["supports"][1:-1]
    grp = "Substructure"
    ptype = (s.get("piers") or {}).get("type", "hammerhead")
    if t != "cable_stayed":
        lines += [_line(grp, "pier_count", "Piers (%s)" % ptype, len(inner), "nos"),
                  _line(grp, "pier_height", "Pier height, ground to soffit", g["soffit"] if inner else 0, "m"),
                  _line(grp, "pier_vol", "Pier concrete with footings", len(inner) * pier_volume(ptype, hw, g["soffit"]), "m3", "concrete")]
    lines.append(_line(grp, "abutments", "Abutments", 2, "nos"))
    if t == "cable_stayed":
        c = s["cable"]
        n, total = cable_lengths(s, g)
        grp = "Pylons and cables"
        lines += [_line(grp, "pylon_count", "Pylons", 2, "nos"),
                  _line(grp, "pylon_height", "Pylon height above ground", g["deck_top"] + c["pylon_height"], "m"),
                  _line(grp, "cable_count", "Stay cables", n, "nos"),
                  _line(grp, "cable_len", "Stay cable length, total", total, "m", "cable")]
    if t == "truss":
        n, total = truss_members(s, g)
        grp = "Truss"
        lines += [_line(grp, "truss_count", "Truss members", n, "nos"),
                  _line(grp, "truss_len", "Truss member length, total", total, "m", "truss")]
    return {"kind": "bridge", "lines": lines, "check": {"deck_m3": _r(deck_slab + wearing + kerb)}}


# ---------------------------------------------------------------- csv
def to_csv(q, units="m"):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["SheetZero, Tenth Day Labs"])
    w.writerow([q["note"]])
    w.writerow([])
    w.writerow(["Group", "Item", "Quantity", "Unit", "Rate", "Amount"])
    rates = {i["key"]: i for i in q["cost"]["items"]}
    for ln in q["lines"]:
        r = rates.get(ln["key"])
        w.writerow([ln["group"], ln["label"], ln["qty"], ln["unit"], r["rate"] if r else "", r["amount"] if r else ""])
    if q["cost"]["total"] is not None:
        w.writerow(["Cost", "Rough cost from the rates you typed", "", "", "", q["cost"]["total"]])
    if q.get("rooms"):
        w.writerow([])
        w.writerow(["Storey", "Room", "Usage", "Carpet area m2", "Carpet area sq ft"])
        for r in q["rooms"]:
            w.writerow([r["storey"], r["name"], r["usage"], r["carpet_m2"], r["carpet_sqft"]])
    if q.get("schedule"):
        w.writerow([])
        w.writerow(["Door and window schedule", "Width m", "Height m", "Sill m", "Count"])
        for r in q["schedule"]:
            w.writerow([r["type"], r["width"], r["height"], r["sill"], r["count"]])
    return out.getvalue()
