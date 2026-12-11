"""2D drawings straight from the spec, as SVG. Pure Python, so the app can show them instantly.

Every sheet carries a title block: design name, drawing, date, status and "SheetZero, Tenth Day Labs".
"""
import math
import time
from html import escape as _escape

from . import units as U
from .geom import poly_area, poly_bbox
from .rules import outer_footprint, plot_numbers, room_clear, stair_geometry, wall_len, wall_t

# Tenth Day Labs palette. No red and no yellow anywhere in the drawings.
INK, GREEN, DEEP, MINT, SOFT, PAPER, SHEET, RULE = "#14213D", "#0B5D4B", "#0A5142", "#3DDC97", "#566078", "#EDF1F4", "#FBFCFD", "#C3CEDA"
FILLS = {"wet": "#E4EEF3", "kitchen": "#E8F3EE", "circulation": "#EEF1F4"}
FONT = "font-family=\"Bahnschrift, 'DIN Alternate', 'Segoe UI', Arial, sans-serif\""
TB_W, TB_H = 392, 92
HALO = 'stroke="#FBFCFD" stroke-width="3.5" paint-order="stroke" stroke-linejoin="round"'
BRAND = "SheetZero, Tenth Day Labs"


def escape(t):
    """For text nodes: quotes stay as they are, so 30' 6\" reads right in the file."""
    return _escape(str(t), quote=False)


def _svg(w, h, body, title, tb):
    w = max(w, TB_W + 40)
    h = h + TB_H + 16
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s">'
            '<rect width="100%%" height="100%%" fill="%s"/>%s%s</svg>') % (w, h, w, h, _escape(title), SHEET, "".join(body), _titleblock(w, h, tb))


def _titleblock(w, h, tb):
    x, y = w - TB_W - 10, h - TB_H - 10
    rows = [
        '<g %s fill="%s">' % (FONT, INK),
        '<rect x="%d" y="%d" width="%d" height="%d" fill="%s" stroke="%s" stroke-width="1.2"/>' % (x, y, TB_W, TB_H, SHEET, INK),
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s"/>' % (x, y + 30, x + TB_W, y + 30, INK),
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s"/>' % (x, y + 61, x + TB_W, y + 61, INK),
        '<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s"/>' % (x + 165, y + 30, x + 165, y + 61, INK),
        '<text x="%d" y="%d" font-size="15" font-weight="600">%s</text>' % (x + 8, y + 21, escape(tb["name"][:38])),
        '<text x="%d" y="%d" font-size="9.5" fill="%s">DRAWING</text>' % (x + 8, y + 41, SOFT),
        '<text x="%d" y="%d" font-size="12">%s</text>' % (x + 8, y + 55, escape(tb["view"][:26])),
        '<text x="%d" y="%d" font-size="9.5" fill="%s">DATE, UNITS</text>' % (x + 173, y + 41, SOFT),
        '<text x="%d" y="%d" font-size="12">%s, %s</text>' % (x + 173, y + 55, tb["date"], "feet" if tb["units"] == "ft" else "metres"),
        '<text x="%d" y="%d" font-size="11">Concept, not for construction</text>' % (x + 8, y + 79),
        '<rect x="%d" y="%d" width="8" height="8" fill="%s"/>' % (x + TB_W - 184, y + 71, GREEN),
        '<text x="%d" y="%d" font-size="11" font-weight="600" fill="%s" text-anchor="end">%s</text>' % (x + TB_W - 8, y + 79, DEEP, BRAND),
        '</g>']
    return "".join(rows)


def _tb(spec, view, units):
    return {"name": spec.get("name") or "Design", "view": view, "date": time.strftime("%d %b %Y"), "units": units}


def _dim(b, x0, y0, x1, y1, text, off=0):
    """Dimension line with end ticks and a centred label."""
    ang = math.atan2(y1 - y0, x1 - x0)
    nx, ny = -math.sin(ang), math.cos(ang)
    b.append('<g stroke="%s" stroke-width="1" fill="none">' % SOFT)
    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (x0, y0, x1, y1))
    for x, y in ((x0, y0), (x1, y1)):
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (x - nx * 5 - 3 * math.cos(ang + .8), y - ny * 5 - 3 * math.sin(ang + .8),
                                                                    x + nx * 5 + 3 * math.cos(ang + .8), y + ny * 5 + 3 * math.sin(ang + .8)))
    b.append('</g>')
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    rot = math.degrees(ang)
    if abs(rot) > 90:
        rot += 180
    b.append('<text x="%.1f" y="%.1f" %s %s font-size="12" fill="%s" text-anchor="middle" transform="rotate(%.1f %.1f %.1f)">%s</text>'
             % (mx, my - 6 + off, FONT, HALO, INK, rot, mx, my, escape(text)))


def _gap(b, p0, p1, text, anchor=None):
    """Short dimension (setbacks). The label stays level and sits beside the line, on a halo."""
    b.append('<g stroke="%s" stroke-width="1">' % SOFT)
    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (p0[0], p0[1], p1[0], p1[1]))
    for x, y in (p0, p1):
        b.append('<circle cx="%.1f" cy="%.1f" r="1.8" fill="%s"/>' % (x, y, SOFT))
    b.append('</g>')
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    if abs(p1[0] - p0[0]) < 1:   # vertical line: label to the right
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="12" fill="%s">%s</text>' % (mx + 7, my + 4, FONT, HALO, INK, escape(text)))
    elif anchor == "start":      # label starts just past the right end of the line
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="12" fill="%s">%s</text>' % (max(p0[0], p1[0]) + 6, my - 7, FONT, HALO, INK, escape(text)))
    elif anchor == "end":        # label ends just before the left end of the line
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="12" fill="%s" text-anchor="end">%s</text>' % (min(p0[0], p1[0]) - 6, my - 7, FONT, HALO, INK, escape(text)))
    else:                        # horizontal line: label above
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="12" fill="%s" text-anchor="middle">%s</text>' % (mx, my - 7, FONT, HALO, INK, escape(text)))


# ---------------------------------------------------------------- plans
def wall_pieces(w, ops):
    """Solid stretches of a wall between its openings, as (start, end) distances along the wall run."""
    ee = wall_t(w) / 2 if w.get("type") == "ext" else 0.0
    L = wall_len(w)
    cuts = sorted((o["offset"], o["offset"] + o["width"]) for o in ops)
    out, a = [], -ee
    for c0, c1 in cuts:
        if c0 > a + 1e-6:
            out.append((a, c0))
        a = max(a, c1)
    if L - ee > a + 1e-6:
        out.append((a, L - ee))
    return out


def plan_svg(spec, storey=None, units="m"):
    storeys = spec.get("storeys") or []
    if not storeys:
        return _svg(400, 120, ['<text x="20" y="60" %s font-size="14" fill="%s">No storeys yet</text>' % (FONT, INK)], "plan",
                    _tb(spec, "Plan", units))
    sto = next((s for s in storeys if s["name"] == storey), storeys[0])
    x0, y0, x1, y1 = poly_bbox(outer_footprint(spec))
    S, M = 46.0, 78.0
    W, H = (x1 - x0) * S + 2 * M, (y1 - y0) * S + 2 * M + 10

    def P(x, y):
        return (M + (x - x0) * S, H - M - (y - y0) * S)

    b = []
    rooms = [r for r in spec.get("rooms", []) if r.get("storey") == sto["name"]]
    for r in rooms:
        pts = " ".join("%.1f,%.1f" % P(*q) for q in r["polygon"])
        b.append('<polygon points="%s" fill="%s"/>' % (pts, FILLS.get(r.get("usage"), SHEET)))
    for st in spec.get("stairs", []):
        if st.get("storey") != sto["name"]:
            continue
        g = stair_geometry(st, sto["height"])
        ox, oy = st["origin"]
        w, d = st["size"]
        fw = g["flight_width"]
        b.append('<g stroke="%s" stroke-width="1" fill="none">' % INK)
        ax, ay = P(ox, oy)
        bx, by = P(ox + w, oy + d)
        b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>' % (ax, by, bx - ax, ay - by))
        for k in range(g["per_flight"]):
            yy = oy + k * g["tread"]
            for xa in (ox, ox + w - fw):
                p, q = P(xa, yy), P(xa + fw, yy)
                b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (p[0], p[1], q[0], q[1]))
        p, q = P(ox + fw / 2, oy + 0.1), P(ox + fw / 2, oy + g["run"])
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.4"/>' % (p[0], p[1], q[0], q[1], GREEN))
        b.append('</g><text x="%.1f" y="%.1f" %s font-size="11" fill="%s" text-anchor="middle">up</text>' % (p[0], p[1] + 14, FONT, GREEN))
    walls = [w for w in spec.get("walls", []) if w.get("storey") == sto["name"]]
    by_id = {w["id"]: w for w in walls}
    for w in walls:
        t = wall_t(w)
        (ax, ay), (bx, by) = w["start"], w["end"]
        L = wall_len(w) or 1
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy * t / 2, ux * t / 2
        e = t / 2 if w.get("type") == "ext" else 0
        c = [(ax - ux * e + nx, ay - uy * e + ny), (bx + ux * e + nx, by + uy * e + ny),
             (bx + ux * e - nx, by + uy * e - ny), (ax - ux * e - nx, ay - uy * e - ny)]
        b.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % P(*q) for q in c), INK))
    for o in spec.get("openings", []):
        w = by_id.get(o.get("wall"))
        if not w:
            continue
        t = wall_t(w) + 0.02
        (ax, ay), (bx, by) = w["start"], w["end"]
        L = wall_len(w) or 1
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        s0 = (ax + ux * o["offset"], ay + uy * o["offset"])
        s1 = (s0[0] + ux * o["width"], s0[1] + uy * o["width"])
        c = [(s0[0] + nx * t / 2, s0[1] + ny * t / 2), (s1[0] + nx * t / 2, s1[1] + ny * t / 2),
             (s1[0] - nx * t / 2, s1[1] - ny * t / 2), (s0[0] - nx * t / 2, s0[1] - ny * t / 2)]
        b.append('<polygon points="%s" fill="%s"/>' % (" ".join("%.1f,%.1f" % P(*q) for q in c), SHEET))
        f = (o.get("fill") or {}).get("type", "window")
        p0, p1 = P(*s0), P(*s1)
        if f in ("window", "vent"):
            for k in (-0.04, 0.04):
                a = P(s0[0] + nx * k, s0[1] + ny * k)
                q = P(s1[0] + nx * k, s1[1] + ny * k)
                b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.2"/>' % (a[0], a[1], q[0], q[1], GREEN))
        elif f == "door":
            leaf = P(s0[0] + nx * o["width"], s0[1] + ny * o["width"])
            r = o["width"] * S
            b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.6"/>' % (p0[0], p0[1], leaf[0], leaf[1], INK))
            b.append('<path d="M %.1f %.1f A %.1f %.1f 0 0 1 %.1f %.1f" stroke="%s" stroke-width="0.8" fill="none" stroke-dasharray="3 3"/>'
                     % (leaf[0], leaf[1], r, r, p1[0], p1[1], SOFT))
    for r in rooms:
        rx0, ry0, rx1, ry1 = poly_bbox(r["polygon"])
        cx, cy = P((rx0 + rx1) / 2, (ry0 + ry1) / 2)
        if r.get("usage") == "circulation":
            cy = P(0, ry0 + 0.6)[1]
        cl = room_clear(spec, r)
        qx0, qy0, qx1, qy1 = poly_bbox(cl)
        room_px = (rx1 - rx0) * S - 8
        name = r.get("name", "")
        fs = max(9.0, min(14.0, room_px / (0.58 * max(len(name), 1))))
        fs2 = max(8.5, min(11.5, room_px / (0.55 * 17)))
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="%.1f" font-weight="600" fill="%s" text-anchor="middle">%s</text>'
                 % (cx, cy - 6, FONT, HALO, fs, INK, escape(name)))
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="%.1f" fill="%s" text-anchor="middle">%s</text>'
                 % (cx, cy + 9, FONT, HALO, fs2, SOFT, U.area(poly_area(cl), units)))
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="%.1f" fill="%s" text-anchor="middle">%s x %s</text>'
                 % (cx, cy + 9 + fs2 + 3, FONT, HALO, fs2, SOFT, U.length(qx1 - qx0, units).replace(" m", ""), U.length(qy1 - qy0, units)))
    a, c = P(x0, y0), P(x1, y0)
    _dim(b, a[0], a[1] + 34, c[0], c[1] + 34, U.length(x1 - x0, units))
    a, c = P(x0, y0), P(x0, y1)
    _dim(b, a[0] - 34, a[1], c[0] - 34, c[1], U.length(y1 - y0, units))
    b.append('<text x="%.1f" y="%.1f" %s font-size="13" fill="%s">%s plan, floor level +%s. Front of the building is at the bottom.</text>'
             % (24, 26, FONT, INK, escape(sto["name"]), U.length(sto.get("elevation", 0), units)))
    b.append('<text x="%.1f" y="%.1f" %s font-size="11.5" fill="%s">Room sizes are clear sizes, inside the walls.</text>' % (24, 44, FONT, SOFT))
    return _svg(W + 80, H, b, "%s floor plan" % sto["name"], _tb(spec, "%s floor plan" % sto["name"], units))


def site_svg(spec, units="m"):
    n = plot_numbers(spec)
    if not n:
        return _svg(420, 120, ['<text x="20" y="60" %s font-size="14" fill="%s">No plot in this design. Add plot sizes on the Design tab.</text>'
                               % (FONT, INK)], "site plan", _tb(spec, "Site plan", units))
    px0, py0, px1, py1 = n["plot"]
    road = n["road"]
    R = 4.0   # drawn road band, metres (a drawing aid, not a road width)
    ex0, ey0, ex1, ey1 = px0 - (R if road == "left" else 0), py0 - (R if road == "front" else 0), \
        px1 + (R if road == "right" else 0), py1 + (R if road == "rear" else 0)
    S = min(40.0, 640.0 / max(ex1 - ex0, ey1 - ey0))
    M = 90.0
    W, H = (ex1 - ex0) * S + 2 * M, (ey1 - ey0) * S + 2 * M

    def P(x, y):
        return (M + (x - ex0) * S, H - M - (y - ey0) * S)

    b = []
    rx0, ry0, rx1, ry1 = {"front": (px0 - 2, py0 - R, px1 + 2, py0), "rear": (px0 - 2, py1, px1 + 2, py1 + R),
                          "left": (px0 - R, py0 - 2, px0, py1 + 2), "right": (px1, py0 - 2, px1 + R, py1 + 2)}[road]
    a, c = P(rx0, ry1), P(rx1, ry0)
    b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1], PAPER))
    m = P((rx0 + rx1) / 2, (ry0 + ry1) / 2)
    b.append('<text x="%.1f" y="%.1f" %s font-size="13" fill="%s" text-anchor="middle">Road</text>' % (m[0], m[1] + 4, FONT, SOFT))
    a, c = P(px0, py1), P(px1, py0)
    b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-width="2.2"/>' % (a[0], a[1], c[0] - a[0], c[1] - a[1], INK))
    bx0, by0, bx1, by1 = n["buildable"]
    a, c = P(bx0, by1), P(bx1, by0)
    b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="none" stroke="%s" stroke-width="1.3" stroke-dasharray="7 5"/>'
             % (a[0], a[1], c[0] - a[0], c[1] - a[1], GREEN))
    ofp = outer_footprint(spec)
    b.append('<polygon points="%s" fill="%s" stroke="%s" stroke-width="1.6"/>' % (" ".join("%.1f,%.1f" % P(*q) for q in ofp), "#D9E6E1", INK))
    fx0, fy0, fx1, fy1 = poly_bbox(ofp)
    m = P((fx0 + fx1) / 2, (fy0 + fy1) / 2)
    b.append('<text x="%.1f" y="%.1f" %s font-size="13" font-weight="600" fill="%s" text-anchor="middle">Building</text>' % (m[0], m[1] - 4, FONT, INK))
    b.append('<text x="%.1f" y="%.1f" %s font-size="11.5" fill="%s" text-anchor="middle">%s x %s</text>'
             % (m[0], m[1] + 12, FONT, SOFT, U.length(fx1 - fx0, units), U.length(fy1 - fy0, units)))
    # plot dimensions
    off = 34 + (R * S if road == "front" else 0)
    a, c = P(px0, py0), P(px1, py0)
    _dim(b, a[0], a[1] + off, c[0], c[1] + off, "plot " + U.length(px1 - px0, units))
    off = 34 + (R * S if road == "left" else 0)
    a, c = P(px0, py0), P(px0, py1)
    _dim(b, a[0] - off, a[1], c[0] - off, c[1], "plot " + U.length(py1 - py0, units))
    sb = n["setbacks"]
    xm, ym = (fx0 + fx1) / 2, fy0 + 0.25 * (fy1 - fy0)    # side gaps low down, clear of the building label
    for side, (u0, u1) in (("front", (P(xm, py0), P(xm, fy0))), ("rear", (P(xm, fy1), P(xm, py1))),
                           ("left", (P(px0, ym), P(fx0, ym))), ("right", (P(fx1, ym), P(px1, ym)))):
        gap = {"front": fy0 - py0, "rear": py1 - fy1, "left": fx0 - px0, "right": px1 - fx1}[side]
        if gap > 0.05:
            _gap(b, u0, u1, "%s %s (min %s)" % (side, U.length(gap, units), U.length(sb[side], units)) if sb[side] else "%s %s" % (side, U.length(gap, units)),
                 {"left": "start", "right": "end"}.get(side))
    lim = n["limits"]
    txt = "Site plan. Plot %s. Ground coverage %.1f%%%s. FSI %.2f%s." % (
        U.area(n["plot_area"], units), n["coverage_pct"],
        " (your limit %.1f%%)" % lim["coverage"] if lim.get("coverage") is not None else "",
        n["fsi"], " (your limit %.2f)" % lim["fsi"] if lim.get("fsi") is not None else "")
    b.append('<text x="%.1f" y="30" %s font-size="13" fill="%s">%s</text>' % (24, FONT, INK, escape(txt)))
    b.append('<text x="%.1f" y="50" %s font-size="11.5" fill="%s">Dashed line: setback line from the setbacks you typed. Check them against your local bye-law.</text>'
             % (24, FONT, SOFT))
    return _svg(max(W, 760), H, b, "site plan", _tb(spec, "Site plan", units))


# ---------------------------------------------------------------- bridges
def bridge_layout(s):
    """Shared numbers for the bridge builder, the drawings and the quantities."""
    t = s.get("type", "girder")
    spans = s["spans"]
    width = s["carriageway"] + 2 * s.get("footpath", 0) + 2 * s.get("barrier", 0.45)
    dk = (s.get("deck") or {}).get("thickness", 0.25)
    gd = (s.get("girders") or {}).get("depth", 0) if t != "truss" else 0.9
    soffit = s.get("clearance", 5.5)
    deck_top = soffit + gd + dk
    xs = [0.0]
    for sp in spans:
        xs.append(xs[-1] + sp)
    return {"type": t, "width": width, "deck_t": dk, "girder_d": gd, "soffit": soffit,
            "deck_top": deck_top, "supports": xs, "length": xs[-1]}


def bridge_svg(s, units="m"):
    g = bridge_layout(s)
    L = g["length"]
    top_extra = (s.get("cable") or {}).get("pylon_height", 0) if g["type"] == "cable_stayed" else \
        ((s.get("truss") or {}).get("depth", 0) if g["type"] == "truss" else 1.2)
    Ht = g["deck_top"] + top_extra
    S = min(1000.0 / L, 14.0)
    M = 70.0
    W, H = L * S + 2 * M, Ht * S + 2 * M + 60

    def P(x, z):
        return (M + x * S, H - M - 40 - z * S)

    b = []
    a, c = P(-3, 0), P(L + 3, 0)
    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.5"/>' % (a[0], a[1], c[0], c[1], SOFT))
    for i, x in enumerate(g["supports"]):
        end = i in (0, len(g["supports"]) - 1)
        if g["type"] == "cable_stayed" and not end:
            continue
        pw = 3.0 if end else 1.6
        p, q = P(x - pw / 2, g["soffit"]), P(x + pw / 2, 0)
        b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (p[0], p[1], q[0] - p[0], q[1] - p[1], "#9AA7B2" if end else INK))
    p, q = P(0, g["deck_top"]), P(L, g["soffit"])
    b.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"/>' % (p[0], p[1], q[0] - p[0], max(q[1] - p[1], 3), GREEN))
    if g["type"] == "truss":
        d = s["truss"]["depth"]
        for i in range(len(s["spans"])):
            xa, xb = g["supports"][i], g["supports"][i + 1]
            n = max(2, int(round((xb - xa) / s["truss"]["panel"])))
            step = (xb - xa) / n
            pts = []
            for k in range(n + 1):
                pts.append(P(xa + k * step, g["deck_top"]))
                if k < n:
                    pts.append(P(xa + (k + 0.5) * step, g["deck_top"] + d))
            b.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2"/>' % (" ".join("%.1f,%.1f" % q for q in pts), INK))
            u, v = P(xa + step / 2, g["deck_top"] + d), P(xb - step / 2, g["deck_top"] + d)
            b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2.5"/>' % (u[0], u[1], v[0], v[1], INK))
    if g["type"] == "cable_stayed":
        ph, n = s["cable"]["pylon_height"], s["cable"]["cables_per_side"]
        for i in (1, 2):
            x = g["supports"][i]
            u, v = P(x, 0), P(x, g["deck_top"] + ph)
            b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="5"/>' % (u[0], u[1], v[0], v[1], INK))
            for side, reach in ((-1, s["spans"][0] if i == 1 else s["spans"][1] / 2), (1, s["spans"][1] / 2 if i == 1 else s["spans"][2])):
                for k in range(1, n + 1):
                    u = P(x + side * reach * 0.95 * k / n, g["deck_top"])
                    v = P(x, g["deck_top"] + ph * (0.55 + 0.42 * k / n))
                    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.9"/>' % (u[0], u[1], v[0], v[1], DEEP))
    for i, sp in enumerate(s["spans"]):
        u, v = P(g["supports"][i], 0), P(g["supports"][i + 1], 0)
        _dim(b, u[0], u[1] + 28, v[0], v[1] + 28, U.length(sp, units, 1))
    u, v = P(0, 0), P(L, 0)
    _dim(b, u[0], u[1] + 58, v[0], v[1] + 58, "total " + U.length(L, units, 1))
    mid = g["supports"][0] + s["spans"][0] * 0.5
    u, v = P(mid, 0), P(mid, g["soffit"])
    _dim(b, u[0], u[1], v[0], v[1], "clear " + U.length(g["soffit"], units, 1))
    b.append('<text x="%.1f" y="30" %s font-size="13" fill="%s">Side elevation. Deck %s wide: %d lane%s on a %s carriageway, %s footpaths.</text>'
             % (M, FONT, INK, U.length(g["width"], units), s["lanes"], "s" if s["lanes"] > 1 else "", U.length(s["carriageway"], units),
                U.length(s.get("footpath", 0), units, 1)))
    return _svg(W, H, b, "bridge elevation", _tb(s, "Side elevation", units))


# ---------------------------------------------------------------- building elevations
ELEV_PREFIX = "elevation:"
SIDES = ("front", "rear", "left", "right")
ELEV_LABEL = {"front": "Front elevation", "rear": "Rear elevation", "left": "Left elevation", "right": "Right elevation"}
STYLES = ("line", "colour")
ELEV_WEIGHT = {"wall": 1.5, "roof": 1.5, "trim": 1.0, "steps": 1.0, "opening": 0.8}


def elevation_side(view):
    """'front' for the view 'elevation:front', else None."""
    if isinstance(view, str) and view.startswith(ELEV_PREFIX) and view[len(ELEV_PREFIX):] in SIDES:
        return view[len(ELEV_PREFIX):]
    return None


def elevation_svg(spec, side, units="m", style="line"):
    """One elevation sheet. style "line": paper and ink only. style "colour": each part in its colour from the look, with ink lines."""
    from . import elevation as EL        # here, not at the top: solids -> quantities -> drawings would be a loop
    style = "colour" if style == "colour" else "line"
    e = EL.elevation(spec, side, fills=style == "colour")
    xs = [p[0] for ln in e["lines"] for p in (ln["a"], ln["b"])] + [e["extent"][0], e["extent"][2]]
    ex0, ez0, ex1, ez1 = e["extent"]
    s0, s1 = min(xs) - 1.0, max(xs) + 1.0          # the ground line runs 1 m past the building on each side
    top = max([ez1] + [p[1] for ln in e["lines"] for p in (ln["a"], ln["b"])])
    S = min(46.0, 700.0 / max(s1 - s0, top, 1.0))
    ML, MT, MR, MB = 96.0, 78.0, 230.0, 84.0
    W = ML + (s1 - s0) * S + MR
    H = MT + top * S + MB

    def P(s, z):
        return (ML + (s - s0) * S, MT + (top - z) * S)

    b = []
    if style == "colour":
        # faces painted far to near; a run of faces in one colour is one path, so the cells of a wall show no seams
        runs = []
        for f in e["fills"]:
            d = "M" + "L".join("%.1f %.1f" % P(*q) for q in f["points"]) + "Z"
            if runs and runs[-1][0] == f["colour"]:
                runs[-1][1].append(d)
            else:
                runs.append((f["colour"], [d]))
        for colour, ds in runs:
            b.append('<path d="%s" fill="%s" stroke="%s" stroke-width="0.6" stroke-linejoin="round"/>' % ("".join(ds), colour, colour))
    for grp in ("opening", "steps", "trim", "roof", "wall"):
        d = []
        for ln in e["lines"]:
            if ln["group"] == grp:
                a, c = P(*ln["a"]), P(*ln["b"])
                d.append("M%.1f %.1fL%.1f %.1f" % (a[0], a[1], c[0], c[1]))
        if d:
            b.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.1f" stroke-linecap="round" data-group="%s"/>'
                     % ("".join(d), INK, ELEV_WEIGHT[grp], grp))
    g0, g1 = P(s0, 0), P(s1, 0)
    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2.6" data-group="ground"/>' % (g0[0], g0[1], g1[0], g1[1], INK))
    for k in range(int((g1[0] - g0[0]) // 12)):                 # short ground hatch under the line
        x = g0[0] + 6 + k * 12
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.8"/>' % (x, g0[1] + 2, x - 6, g0[1] + 8, SOFT))
    # overall width, under the ground line
    a, c = P(ex0, 0), P(ex1, 0)
    for x in (a[0], c[0]):
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.8"/>' % (x, a[1] + 12, x, a[1] + 46, SOFT))
    _dim(b, a[0], a[1] + 40, c[0], c[1] + 40, U.length(ex1 - ex0, units))
    # overall height, on the left
    a, c = P(ex0, 0), P(ex0, ez1)
    lx = P(s0, 0)[0] - 30
    b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.8"/>' % (c[0] - 6, c[1], lx - 6, c[1], SOFT))
    _dim(b, lx, a[1], lx, c[1], U.length(ez1 - ez0, units))
    # level marks, on the right
    right = P(s1, 0)[0]
    mx = right + 14
    last = None
    for z, label in e["levels"]:
        y = P(0, z)[1]
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="0.8" stroke-dasharray="4 3"/>'
                 % (P(s1 - 1.0, 0)[0] + 6, y, mx, y, SOFT))
        b.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1"/>' % (mx, y, mx + 52, y, INK))
        b.append('<path d="M%.1f %.1fl-5 -8h10z" fill="%s"/>' % (mx + 10, y, INK))
        ty = y - 4 if last is None else min(y - 4, last - 15)
        last = ty
        b.append('<text x="%.1f" y="%.1f" %s %s font-size="11.5" fill="%s"><tspan font-weight="600">+%s</tspan> %s</text>'
                 % (mx + 20, ty, FONT, HALO, INK, escape(U.length(z, units)), escape(label)))
    b.append('<text x="24" y="28" %s font-size="13" fill="%s">%s. %s</text>' % (FONT, INK, escape(e["label"]), escape(EL.SEEN[side])))
    note = "Levels are heights above finished ground. Hidden parts are not drawn."
    if style == "colour":
        note += " Colours as set in the look of the design."
    b.append('<text x="24" y="46" %s font-size="11.5" fill="%s">%s</text>' % (FONT, SOFT, escape(note)))
    view = e["label"] + (", colour" if style == "colour" else "")
    return _svg(W, H, b, view, _tb(spec, view, units))


def drawing(spec, view=None, units="m", style="line"):
    units = "ft" if units == "ft" else "m"
    if spec.get("kind") == "bridge":
        return bridge_svg(spec, units)
    if view == "site":
        return site_svg(spec, units)
    side = elevation_side(view)
    if side:
        return elevation_svg(spec, side, units, style)
    return plan_svg(spec, view, units)


def views(spec):
    """Plans first, then the four elevations, then the site plan."""
    if spec.get("kind") == "bridge":
        return ["elevation"]
    v = [s["name"] for s in spec.get("storeys", []) if isinstance(s, dict) and isinstance(s.get("name"), str)]
    v += [ELEV_PREFIX + s for s in SIDES]
    if spec.get("plot"):
        v.append("site")
    return v


VIEW_LABEL = {"elevation": "Side elevation", "site": "Site plan"}


def view_label(v):
    side = elevation_side(v)
    if side:
        return ELEV_LABEL[side]
    return VIEW_LABEL.get(v, "%s floor plan" % v)
