"""Plain ASCII DXF (AutoCAD R12 format) for plans, the four building elevations, the site plan and the bridge elevation.
Pure Python.

R12 is the oldest and widest-read DXF flavour, meant for LibreCAD, AutoCAD, QCAD and BricsCAD.
So far these files have only been read back and audited with ezdxf.
Drawing units are metres. Layer colours avoid red (1) and yellow (2).
"""
import math
import time

from .geom import poly_area, poly_bbox
from .rules import outer_footprint, plot_numbers, room_clear, stair_geometry, wall_len, wall_t
from .drawings import bridge_layout, elevation_side, wall_pieces

# name: ACI colour (3 green, 4 cyan, 5 blue, 7 black/white, 8 and 9 greys)
LAYERS = {
    "A-WALL": 7, "A-DOOR": 3, "A-GLAZ": 4, "A-STAIR": 5, "A-ROOM-NAME": 7, "A-ROOM-AREA": 8,
    "A-DIMS": 8, "A-PLOT": 7, "A-SETBACK": 3, "A-FOOTPRINT": 7, "A-ROAD": 9,
    "B-DECK": 3, "B-PIER": 7, "B-PYLON": 7, "B-CABLE": 4, "B-TRUSS": 5, "B-GROUND": 8, "TITLE": 7,
    "A-ELEV-WALL": 7, "A-ELEV-ROOF": 8, "A-ELEV-TRIM": 5, "A-ELEV-STEP": 9, "A-ELEV-OPEN": 4, "A-ELEV-GRND": 7, "A-ELEV-LEVEL": 3,
}
ELEV_LAYER = {"wall": "A-ELEV-WALL", "roof": "A-ELEV-ROOF", "trim": "A-ELEV-TRIM", "steps": "A-ELEV-STEP", "opening": "A-ELEV-OPEN"}
DASHED = {"A-SETBACK"}


def _txt(s):
    out = []
    for ch in str(s):
        if ch in "\r\n":
            ch = " "
        out.append(ch if 32 <= ord(ch) < 127 else "\\U+%04X" % ord(ch))
    return "".join(out)


class Dxf:
    def __init__(self):
        self.e = []
        self.lo = [1e9, 1e9]
        self.hi = [-1e9, -1e9]

    def _grow(self, *pts):
        for x, y in pts:
            self.lo = [min(self.lo[0], x), min(self.lo[1], y)]
            self.hi = [max(self.hi[0], x), max(self.hi[1], y)]

    def line(self, layer, a, b):
        self._grow(a, b)
        self.e += ["0", "LINE", "8", layer, "10", "%.4f" % a[0], "20", "%.4f" % a[1], "30", "0.0",
                   "11", "%.4f" % b[0], "21", "%.4f" % b[1], "31", "0.0"]

    def poly(self, layer, pts, closed=True):
        self._grow(*pts)
        self.e += ["0", "POLYLINE", "8", layer, "66", "1", "10", "0.0", "20", "0.0", "30", "0.0", "70", "1" if closed else "0"]
        for x, y in pts:
            self.e += ["0", "VERTEX", "8", layer, "10", "%.4f" % x, "20", "%.4f" % y, "30", "0.0"]
        self.e += ["0", "SEQEND", "8", layer]

    def arc(self, layer, c, r, a0, a1):
        self._grow((c[0] - r, c[1] - r), (c[0] + r, c[1] + r))
        self.e += ["0", "ARC", "8", layer, "10", "%.4f" % c[0], "20", "%.4f" % c[1], "30", "0.0", "40", "%.4f" % r,
                   "50", "%.4f" % a0, "51", "%.4f" % a1]

    def text(self, layer, p, h, s, align="left", rot=0.0):
        self._grow(p)
        code = {"left": 0, "center": 1, "right": 2}[align]
        self.e += ["0", "TEXT", "8", layer, "10", "%.4f" % p[0], "20", "%.4f" % p[1], "30", "0.0", "40", "%.4f" % h, "1", _txt(s)]
        if rot:
            self.e += ["50", "%.3f" % rot]
        if code:
            self.e += ["72", str(code), "11", "%.4f" % p[0], "21", "%.4f" % p[1], "31", "0.0"]

    def dim(self, a, b, label, off, h):
        """Dimension drawn as lines and text (not a DIMENSION entity), offset to the left of a->b by off."""
        L = math.dist(a, b) or 1
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = -uy, ux
        p = (a[0] + nx * off, a[1] + ny * off)
        q = (b[0] + nx * off, b[1] + ny * off)
        self.line("A-DIMS", (a[0] + nx * off * 0.2, a[1] + ny * off * 0.2), (p[0] + nx * h * 0.6, p[1] + ny * h * 0.6))
        self.line("A-DIMS", (b[0] + nx * off * 0.2, b[1] + ny * off * 0.2), (q[0] + nx * h * 0.6, q[1] + ny * h * 0.6))
        self.line("A-DIMS", p, q)
        for x, y in (p, q):
            t = h * 0.5
            self.line("A-DIMS", (x - (ux + nx) * t, y - (uy + ny) * t), (x + (ux + nx) * t, y + (uy + ny) * t))
        ang = math.degrees(math.atan2(uy, ux))
        if ang > 90.01 or ang < -89.99:
            ang += 180
        mid = ((p[0] + q[0]) / 2 + nx * h * 0.4, (p[1] + q[1]) / 2 + ny * h * 0.4)
        self.text("A-DIMS", mid, h, label, "center", ang % 360)

    def title(self, name, view, h):
        x, y = self.hi[0] + h * 4, self.lo[1]
        for i, s in enumerate(["SheetZero, Tenth Day Labs", name, view, "Concept, not for construction",
                               "Units: metres. %s" % time.strftime("%d %b %Y")][::-1]):
            self.text("TITLE", (x, y + i * h * 1.8), h * (1.3 if i == 4 else 1.0), s)

    def tostring(self):
        out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009",
               "9", "$EXTMIN", "10", "%.3f" % self.lo[0], "20", "%.3f" % self.lo[1], "30", "0.0",
               "9", "$EXTMAX", "10", "%.3f" % self.hi[0], "20", "%.3f" % self.hi[1], "30", "0.0", "0", "ENDSEC",
               "0", "SECTION", "2", "TABLES",
               "0", "TABLE", "2", "LTYPE", "70", "2",
               "0", "LTYPE", "2", "CONTINUOUS", "70", "0", "3", "Solid line", "72", "65", "73", "0", "40", "0.0",
               "0", "LTYPE", "2", "DASHED", "70", "0", "3", "Dashed __ __ __", "72", "65", "73", "2", "40", "0.75",
               "49", "0.5", "49", "-0.25",
               "0", "ENDTAB",
               "0", "TABLE", "2", "LAYER", "70", str(len(LAYERS))]
        for name, col in LAYERS.items():
            out += ["0", "LAYER", "2", name, "70", "0", "62", str(col), "6", "DASHED" if name in DASHED else "CONTINUOUS"]
        out += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"] + self.e + ["0", "ENDSEC", "0", "EOF"]
        return "\n".join(out) + "\n"


# ---------------------------------------------------------------- plan
def plan_dxf(spec, storey):
    d = Dxf()
    sto = next(s for s in spec["storeys"] if s["name"] == storey)
    walls = [w for w in spec.get("walls", []) if w["storey"] == storey]
    ops = {}
    for o in spec.get("openings", []):
        ops.setdefault(o["wall"], []).append(o)
    for w in walls:
        t = wall_t(w)
        (ax, ay), (bx, by) = w["start"], w["end"]
        L = wall_len(w)
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        for s0, s1 in wall_pieces(w, ops.get(w["id"], [])):
            a = (ax + ux * s0, ay + uy * s0)
            b = (ax + ux * s1, ay + uy * s1)
            d.poly("A-WALL", [(a[0] + nx * t / 2, a[1] + ny * t / 2), (b[0] + nx * t / 2, b[1] + ny * t / 2),
                              (b[0] - nx * t / 2, b[1] - ny * t / 2), (a[0] - nx * t / 2, a[1] - ny * t / 2)])
        for o in ops.get(w["id"], []):
            s0 = (ax + ux * o["offset"], ay + uy * o["offset"])
            s1 = (s0[0] + ux * o["width"], s0[1] + uy * o["width"])
            f = (o.get("fill") or {}).get("type", "window")
            if f in ("window", "vent"):
                for k in (-0.04, 0.04):
                    d.line("A-GLAZ", (s0[0] + nx * k, s0[1] + ny * k), (s1[0] + nx * k, s1[1] + ny * k))
            elif f == "door":
                leaf = (s0[0] + nx * o["width"], s0[1] + ny * o["width"])
                d.line("A-DOOR", s0, leaf)
                a_u = math.degrees(math.atan2(uy, ux))
                d.arc("A-DOOR", s0, o["width"], a_u % 360, (a_u + 90) % 360)
    for st in spec.get("stairs", []):
        if st.get("storey") != storey:
            continue
        g = stair_geometry(st, sto["height"])
        ox, oy = st["origin"]
        w, dd = st["size"]
        d.poly("A-STAIR", [(ox, oy), (ox + w, oy), (ox + w, oy + dd), (ox, oy + dd)])
        for k in range(g["per_flight"]):
            yy = oy + k * g["tread"]
            for xa in (ox, ox + w - g["flight_width"]):
                d.line("A-STAIR", (xa, yy), (xa + g["flight_width"], yy))
        d.line("A-STAIR", (ox + g["flight_width"] / 2, oy + 0.1), (ox + g["flight_width"] / 2, oy + g["run"]))
        d.text("A-STAIR", (ox + g["flight_width"] / 2, oy - 0.25), 0.15, "UP", "center")
    for r in spec.get("rooms", []):
        if r.get("storey") != storey:
            continue
        x0, y0, x1, y1 = poly_bbox(r["polygon"])
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        cl = room_clear(spec, r)
        qx0, qy0, qx1, qy1 = poly_bbox(cl)
        d.text("A-ROOM-NAME", (c[0], c[1] + 0.1), 0.2, r.get("name", ""), "center")
        d.text("A-ROOM-AREA", (c[0], c[1] - 0.2), 0.14, "%.1f sq m, %.2f x %.2f" % (poly_area(cl), qx1 - qx0, qy1 - qy0), "center")
    x0, y0, x1, y1 = poly_bbox(outer_footprint(spec))
    d.dim((x1, y0), (x0, y0), "%.2f" % (x1 - x0), 0.9, 0.18)
    d.dim((x0, y0), (x0, y1), "%.2f" % (y1 - y0), 0.9, 0.18)
    d.title(spec.get("name", "Design"), "%s floor plan" % storey, 0.22)
    return d.tostring()


def site_dxf(spec):
    n = plot_numbers(spec)
    d = Dxf()
    px0, py0, px1, py1 = n["plot"]
    d.poly("A-PLOT", [(px0, py0), (px1, py0), (px1, py1), (px0, py1)])
    bx0, by0, bx1, by1 = n["buildable"]
    d.poly("A-SETBACK", [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)])
    d.poly("A-FOOTPRINT", [tuple(p) for p in outer_footprint(spec)])
    R = 4.0
    road = {"front": (px0 - 2, py0 - R, px1 + 2, py0), "rear": (px0 - 2, py1, px1 + 2, py1 + R),
            "left": (px0 - R, py0 - 2, px0, py1 + 2), "right": (px1, py0 - 2, px1 + R, py1 + 2)}[n["road"]]
    d.poly("A-ROAD", [(road[0], road[1]), (road[2], road[1]), (road[2], road[3]), (road[0], road[3])])
    d.text("A-ROAD", ((road[0] + road[2]) / 2, (road[1] + road[3]) / 2), 0.4, "ROAD", "center")
    d.dim((px1, py0), (px0, py0), "%.2f" % (px1 - px0), 1.2 + (R if n["road"] == "front" else 0), 0.25)
    d.dim((px0, py0), (px0, py1), "%.2f" % (py1 - py0), 1.2 + (R if n["road"] == "left" else 0), 0.25)
    fx0, fy0, fx1, fy1 = poly_bbox(outer_footprint(spec))
    d.text("A-FOOTPRINT", ((fx0 + fx1) / 2, (fy0 + fy1) / 2), 0.3, "BUILDING %.2f x %.2f" % (fx1 - fx0, fy1 - fy0), "center")
    d.text("A-PLOT", (px0, py1 + 0.8), 0.3, "Plot %.1f sq m, coverage %.1f%%, FSI %.2f" % (n["plot_area"], n["coverage_pct"], n["fsi"]))
    d.title(spec.get("name", "Design"), "Site plan", 0.3)
    return d.tostring()


# ---------------------------------------------------------------- bridge
def bridge_dxf(s):
    g = bridge_layout(s)
    d = Dxf()
    L = g["length"]
    d.line("B-GROUND", (-5, 0), (L + 5, 0))
    d.poly("B-DECK", [(0, g["soffit"]), (L, g["soffit"]), (L, g["deck_top"]), (0, g["deck_top"])])
    for i, x in enumerate(g["supports"]):
        end = i in (0, len(g["supports"]) - 1)
        if g["type"] == "cable_stayed" and not end:
            continue
        pw = 3.0 if end else 1.6
        d.poly("B-PIER", [(x - pw / 2, 0), (x + pw / 2, 0), (x + pw / 2, g["soffit"]), (x - pw / 2, g["soffit"])])
    if g["type"] == "truss":
        dd = s["truss"]["depth"]
        for i in range(len(s["spans"])):
            xa, xb = g["supports"][i], g["supports"][i + 1]
            n = max(2, int(round((xb - xa) / s["truss"]["panel"])))
            step = (xb - xa) / n
            for k in range(n):
                d.line("B-TRUSS", (xa + k * step, g["deck_top"]), (xa + (k + 0.5) * step, g["deck_top"] + dd))
                d.line("B-TRUSS", (xa + (k + 0.5) * step, g["deck_top"] + dd), (xa + (k + 1) * step, g["deck_top"]))
            d.line("B-TRUSS", (xa + step / 2, g["deck_top"] + dd), (xb - step / 2, g["deck_top"] + dd))
    if g["type"] == "cable_stayed":
        ph, n = s["cable"]["pylon_height"], s["cable"]["cables_per_side"]
        for i in (1, 2):
            x = g["supports"][i]
            d.poly("B-PYLON", [(x - 1.5, 0), (x + 1.5, 0), (x + 1.5, g["deck_top"] + ph), (x - 1.5, g["deck_top"] + ph)])
            for side, reach in ((-1, s["spans"][0] if i == 1 else s["spans"][1] / 2), (1, s["spans"][1] / 2 if i == 1 else s["spans"][2])):
                for k in range(1, n + 1):
                    d.line("B-CABLE", (x + side * reach * 0.95 * k / n, g["deck_top"]), (x + side * 1.2, g["deck_top"] + ph * (0.55 + 0.42 * k / n)))
    h = max(0.4, L / 250)
    for i, sp in enumerate(s["spans"]):
        d.dim((g["supports"][i + 1], 0), (g["supports"][i], 0), "%.1f" % sp, h * 4, h)
    d.dim((L, 0), (0, 0), "total %.1f" % L, h * 8, h)
    mid = s["spans"][0] / 2
    d.dim((mid, 0), (mid, g["soffit"]), "clear %.2f" % g["soffit"], h * 2, h)
    d.title(s.get("name", "Bridge"), "Side elevation, deck %.2f m wide" % g["width"], h * 1.2)
    return d.tostring()


# ---------------------------------------------------------------- building elevations
def elevation_dxf(spec, side):
    """An elevation in metres: x across the sheet from the building's left edge, y the height above ground.
    Hidden parts are left out (shared/elevation.py). A closed outline is one closed polyline; the rest are lines."""
    from . import elevation as EL
    e = EL.elevation(spec, side)
    ex0, ez0, ex1, ez1 = e["extent"]
    d = Dxf()

    def P(p):
        return (p[0] - ex0, p[1])
    in_loop = set()
    for lp in e["loops"]:
        d.poly(ELEV_LAYER[lp["group"]], [P(p) for p in lp["points"]])
        in_loop.update(lp["lines"])
    for i, ln in enumerate(e["lines"]):
        if i not in in_loop:
            d.line(ELEV_LAYER[ln["group"]], P(ln["a"]), P(ln["b"]))
    xs = [P(p)[0] for ln in e["lines"] for p in (ln["a"], ln["b"])] + [0.0, ex1 - ex0]
    g0, g1 = min(xs) - 1.0, max(xs) + 1.0
    d.line("A-ELEV-GRND", (g0, 0.0), (g1, 0.0))
    W, H = ex1 - ex0, ez1
    d.dim((W, 0.0), (0.0, 0.0), "%.2f" % W, 0.9, 0.18)
    d.dim((g0 - 0.3, 0.0), (g0 - 0.3, H), "%.2f" % H, 0.6, 0.18)
    mx, last = g1 + 0.4, None
    for z, label in e["levels"]:
        d.line("A-ELEV-LEVEL", (g1 - 0.9, z), (mx + 1.6, z))
        d.poly("A-ELEV-LEVEL", [(mx + 0.3, z), (mx + 0.18, z + 0.2), (mx + 0.42, z + 0.2)])
        ty = z + 0.06 if last is None else max(z + 0.06, last + 0.32)
        last = ty
        txt = "+%.2f %s" % (z, label)
        d.text("A-ELEV-LEVEL", (mx + 0.6, ty), 0.16, txt)
        d._grow((mx + 0.6 + 0.16 * 0.62 * len(txt), ty))          # keep the title clear of the level text
    d.text("A-ELEV-LEVEL", (0.0, H + 0.9), 0.22, "%s. %s" % (e["label"], EL.SEEN[side]))
    d.title(spec.get("name", "Design"), e["label"], 0.22)
    return d.tostring()


def dxf(spec, view=None):
    if spec.get("kind") == "bridge":
        return bridge_dxf(spec)
    if view == "site":
        return site_dxf(spec)
    side = elevation_side(view)
    if side:
        return elevation_dxf(spec, side)
    return plan_dxf(spec, view or spec["storeys"][0]["name"])
