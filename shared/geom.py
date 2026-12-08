"""Small 2D geometry helpers used by the rules, drawings, quantities and the engine. Pure Python."""
import math

EPS = 1e-6


def poly_area(p):
    """Area of a simple polygon given as a list of [x, y]."""
    return abs(signed_area(p))


def signed_area(p):
    n = len(p)
    return sum(p[i][0] * p[(i + 1) % n][1] - p[(i + 1) % n][0] * p[i][1] for i in range(n)) / 2.0


def poly_bbox(p):
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def perimeter(p):
    return sum(math.dist(p[i], p[(i + 1) % len(p)]) for i in range(len(p)))


def ccw(p):
    """The same polygon, counter-clockwise."""
    return list(p) if signed_area(p) >= 0 else list(reversed(p))


def is_rect(p):
    if len(p) != 4:
        return False
    x0, y0, x1, y1 = poly_bbox(p)
    return all((abs(q[0] - x0) < EPS or abs(q[0] - x1) < EPS) and (abs(q[1] - y0) < EPS or abs(q[1] - y1) < EPS) for q in p)


def is_orthogonal(p):
    """Every edge runs along x or along y."""
    n = len(p)
    return n >= 4 and all(abs(p[i][0] - p[(i + 1) % n][0]) < EPS or abs(p[i][1] - p[(i + 1) % n][1]) < EPS for i in range(n))


def offset_polygon(p, d):
    """Offset a simple polygon outwards by d (inwards when d < 0), with mitred corners.
    d can also be a list with one distance per edge (edge i runs from corner i to corner i+1)."""
    if signed_area(p) < 0:
        p = list(reversed(p))
        if isinstance(d, (list, tuple)):
            d = [d[(len(p) - 2 - i) % len(p)] for i in range(len(p))]
    n = len(p)
    ds = list(d) if isinstance(d, (list, tuple)) else [d] * n
    lines = []
    for i in range(n):
        d = ds[i]
        a, b = p[i], p[(i + 1) % n]
        L = math.dist(a, b) or 1.0
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = uy, -ux                       # outward normal for a ccw polygon
        lines.append(((a[0] + nx * d, a[1] + ny * d), (ux, uy)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:                    # straight through: no corner
            out.append(p2)
            continue
        t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
        out.append((p1[0] + d1[0] * t, p1[1] + d1[1] * t))
    return [[round(x, 6), round(y, 6)] for x, y in out]


def point_in_poly(x, y, p):
    inside = False
    n = len(p)
    for i in range(n):
        x1, y1 = p[i]
        x2, y2 = p[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xc > x:
                inside = not inside
    return inside


def simple_polygon(p):
    """True when no two non-adjacent edges cross."""
    n = len(p)
    if n < 3:
        return False

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def hit(a, b, c, d):
        d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
        return ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS))

    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if hit(p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]):
                return False
    return abs(signed_area(p)) > EPS


def grid_cells(poly, voids=()):
    """Split an orthogonal polygon (and rectangular voids) into a grid. Returns (xs, ys, filled[i][j]).
    Used for slabs so they can be built with explicit faces, no booleans."""
    xs = sorted({round(q[0], 6) for q in poly} | {round(v[k], 6) for v in voids for k in (0, 2)})
    ys = sorted({round(q[1], 6) for q in poly} | {round(v[k], 6) for v in voids for k in (1, 3)})
    filled = []
    for i in range(len(xs) - 1):
        col = []
        for j in range(len(ys) - 1):
            xm, ym = (xs[i] + xs[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2
            ok = point_in_poly(xm, ym, poly) and not any(v[0] < xm < v[2] and v[1] < ym < v[3] for v in voids)
            col.append(ok)
        filled.append(col)
    return xs, ys, filled


def grid_area(xs, ys, filled):
    return sum((xs[i + 1] - xs[i]) * (ys[j + 1] - ys[j]) for i in range(len(xs) - 1) for j in range(len(ys) - 1) if filled[i][j])


def on_segment(pt, a, b, tol=1e-4):
    """Point lies on segment a..b."""
    L = math.dist(a, b)
    if L < EPS:
        return math.dist(pt, a) < tol
    cr = abs((b[0] - a[0]) * (pt[1] - a[1]) - (b[1] - a[1]) * (pt[0] - a[0])) / L
    if cr > tol:
        return False
    t = ((pt[0] - a[0]) * (b[0] - a[0]) + (pt[1] - a[1]) * (b[1] - a[1])) / (L * L)
    return -tol / L <= t <= 1 + tol / L
