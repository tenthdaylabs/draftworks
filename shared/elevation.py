"""The four elevations of a building, worked out from the Python solids (shared/solids.py). Pure Python.

An elevation is an orthographic view of the building from one side, looking straight at it:

  front   from the front (the y = 0 side), looking towards the back. Left of the sheet is -x.
  rear    from the back, looking towards the front. Left of the sheet is +x.
  left    from the left side (the -x side, as seen from the front), looking towards +x.
  right   from the right side (the +x side), looking towards -x.

Hidden parts are hidden exactly, not by approximation. Every solid is a box or a prism, so every face is a flat polygon.
1. Only the faces that point towards the viewer are kept (back faces and faces seen edge-on are dropped).
2. Coplanar faces of one kind of part (the cells a wall is cut into, the cells of a slab, two walls flush at a corner)
   are joined, and only the outline of the join is kept, so a wall shows its outline and its openings, not the cells
   it is built from.
3. Each outline segment is clipped against every face that lies in front of it: the part of the segment inside that
   face's outline, where the face is nearer to the viewer than the segment, is removed. Both depths are linear along the
   segment, so the removed part is found exactly.
4. Lines that lie on top of each other (an opening edge in the wall and the frame behind it) are drawn once.
For the colour style the faces are also painted far to near: two faces whose outlines overlap are ordered by their depth
at a point inside both outlines, which is exact for flat faces that do not pass through each other.

Sizes are metres. Screen coordinates are (s, z): s runs left to right across the sheet, z is the height above ground.
Bridges are not covered.
"""
import math

from . import solids as SOL
from .rules import opening_ids, wall_t

SIDES = ("front", "rear", "left", "right")
LABEL = {"front": "Front elevation", "rear": "Rear elevation", "left": "Left elevation", "right": "Right elevation"}
SEEN = {"front": "Seen from the front of the building.", "rear": "Seen from the back of the building.",
        "left": "Seen from the left side, as you stand at the front.", "right": "Seen from the right side, as you stand at the front."}
# (across, into): the sheet's left-to-right direction and the viewing direction, both in plan (x, y).
FRAME = {"front": ((1, 0), (0, 1)), "rear": ((-1, 0), (0, -1)), "left": ((0, -1), (1, 0)), "right": ((0, 1), (-1, 0))}
# What each solid kind is called in the drawing, for line weights, layers and the order of colours.
GROUP = {"wall": "wall", "plinth": "wall", "parapet": "wall", "slab": "trim", "band": "trim", "coping": "trim", "sill": "trim",
         "sunshade": "trim", "canopy": "trim", "steps": "steps", "window": "opening", "door": "opening", "roof": "roof",
         "stair": "wall"}
PRIORITY = {"wall": 0, "roof": 1, "trim": 2, "steps": 3, "opening": 4}     # who keeps a line that two parts share
EPS = 1e-6


# ---------------------------------------------------------------- faces
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1, z1 = pts[i]
        x2, y2, z2 = pts[(i + 1) % n]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return (nx, ny, nz)


def _faces3d(s):
    """(polygon, outward normal, key) for every face of a solid. key names the face for colour overrides."""
    if s["shape"] == "box":
        lo, hi = s["min"], s["max"]
        out = []
        for k in range(3):
            for sgn, c in ((-1, lo[k]), (1, hi[k])):
                a, b = [j for j in range(3) if j != k]
                pts = []
                for p, q in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    v = [0.0, 0.0, 0.0]
                    v[k] = c
                    v[a] = (lo[a], hi[a])[p]
                    v[b] = (lo[b], hi[b])[q]
                    pts.append(tuple(v))
                n = [0.0, 0.0, 0.0]
                n[k] = float(sgn)
                out.append((pts, tuple(n)))
        return out
    base = [tuple(p) for p in s["base"]]
    e = tuple(s["extrude"])
    nb = _newell(base)
    up = 1.0 if _dot(nb, e) > 0 else -1.0          # base winds counter-clockwise seen from the extrude direction when up > 0
    top = [_sub(p, (-e[0], -e[1], -e[2])) for p in base]
    out = [(base, tuple(-up * c for c in nb)), (top, tuple(up * c for c in nb))]
    n = len(base)
    for i in range(n):
        a, b = base[i], base[(i + 1) % n]
        d = _sub(b, a)
        out.append(([a, b, top[(i + 1) % n], top[i]], tuple(up * c for c in _cross(d, e))))
    return out


def _signed2(p):
    n = len(p)
    return sum(p[i][0] * p[(i + 1) % n][1] - p[(i + 1) % n][0] * p[i][1] for i in range(n)) / 2.0


def _clean(p):
    """Drop repeated and collinear points of a 2D polygon."""
    q = []
    for v in p:
        if not q or abs(v[0] - q[-1][0]) > EPS or abs(v[1] - q[-1][1]) > EPS:
            q.append(v)
    if len(q) > 1 and abs(q[0][0] - q[-1][0]) <= EPS and abs(q[0][1] - q[-1][1]) <= EPS:
        q.pop()
    changed = True
    while changed and len(q) >= 3:
        changed = False
        for i in range(len(q)):
            a, b, c = q[i - 1], q[i], q[(i + 1) % len(q)]
            if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-10:
                q.pop(i)
                changed = True
                break
    return q


def _convex(p):
    n = len(p)
    for i in range(n):
        a, b, c = p[i], p[(i + 1) % n], p[(i + 2) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) < -1e-12:
            return False
    return True


def _ears(p):
    """Triangles of a simple counter-clockwise polygon (ear clipping)."""
    p = list(p)
    out = []
    guard = 0
    while len(p) > 3 and guard < 10000:
        guard += 1
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-12:
                continue
            if any(_in_tri(q, a, b, c) for q in p if q not in (a, b, c)):
                continue
            out.append([a, b, c])
            p.pop(i)
            break
        else:
            break
    out.append(p)
    return out


def _in_tri(q, a, b, c):
    def s(p1, p2):
        return (p2[0] - p1[0]) * (q[1] - p1[1]) - (p2[1] - p1[1]) * (q[0] - p1[0])
    return s(a, b) > 0 and s(b, c) > 0 and s(c, a) > 0


class Face:
    __slots__ = ("pts", "dep", "plane", "bbox", "solid", "group", "colour", "convex")

    def __init__(self, pts, dep, solid, colour):
        self.pts = pts                     # 2D outline (s, z), counter-clockwise
        self.dep = dep                     # depth of each point, larger is farther
        self.solid = solid
        self.colour = colour
        self.group = None
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        self.bbox = (min(xs), min(zs), max(xs), max(zs))
        # depth as a plane over the sheet: dep = a*s + b*z + c
        best = None
        n = len(pts)
        for i in range(n):
            for j in range(i + 1, n):
                for k in range(j + 1, n):
                    p, q, r = pts[i], pts[j], pts[k]
                    det = (q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])
                    if best is None or abs(det) > abs(best[0]):
                        best = (det, i, j, k)
            if n > 6:
                break
        det, i, j, k = best
        p, q, r = pts[i], pts[j], pts[k]
        dp, dq, dr = dep[i], dep[j], dep[k]
        a = ((dq - dp) * (r[1] - p[1]) - (dr - dp) * (q[1] - p[1])) / det
        b = ((q[0] - p[0]) * (dr - dp) - (r[0] - p[0]) * (dq - dp)) / det
        self.plane = (a, b, dp - a * p[0] - b * p[1])
        self.convex = [pts] if _convex(pts) else _ears(pts)

    def depth(self, s, z):
        a, b, c = self.plane
        return a * s + b * z + c


def faces(spec, side):
    """The faces of the building that point at a viewer on this side, projected onto the sheet."""
    across, into = FRAME[side]
    v = (into[0], into[1], 0.0)
    out = []
    for sl in SOL.solids(spec):
        if sl["kind"] == "context":
            continue
        for pts, n in _faces3d(sl):
            ln = math.sqrt(_dot(n, n)) or 1.0
            if _dot(n, v) / ln > -1e-6:
                continue
            p2 = [(p[0] * across[0] + p[1] * across[1], p[2]) for p in pts]
            dep = [p[0] * into[0] + p[1] * into[1] for p in pts]
            if _signed2(p2) < 0:
                p2, dep = p2[::-1], dep[::-1]
            keep = _clean(p2)
            if len(keep) < 3 or abs(_signed2(keep)) < 1e-9:
                continue
            idx = [p2.index(k) for k in keep]
            colour = sl.get("colour")
            sf = sl.get("start_face")
            if sf and abs(sf["normal"][0] * n[0] / ln + sf["normal"][1] * n[1] / ln - 1) < 1e-6:
                colour = sf["colour"]
            out.append(Face(keep, [dep[i] for i in idx], sl, colour))
    return out


# ---------------------------------------------------------------- spatial index
class Grid:
    def __init__(self, items, cell=1.0):
        self.c = cell
        self.cells = {}
        for i, f in enumerate(items):
            for key in self._keys(f.bbox):
                self.cells.setdefault(key, []).append(i)

    def _keys(self, bb):
        c = self.c
        for i in range(int(math.floor(bb[0] / c)), int(math.floor(bb[2] / c)) + 1):
            for j in range(int(math.floor(bb[1] / c)), int(math.floor(bb[3] / c)) + 1):
                yield (i, j)

    def near(self, bb):
        seen = set()
        for key in self._keys(bb):
            for i in self.cells.get(key, ()):
                if i not in seen:
                    seen.add(i)
                    yield i


def _overlap(a, b, tol=EPS):
    return a[0] < b[2] - tol and b[0] < a[2] - tol and a[1] < b[3] - tol and b[1] < a[3] - tol


# ---------------------------------------------------------------- lines
def _line_key(a, b):
    """A segment's supporting line, as (angle, offset), and the segment's two positions along it."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    if ux < -EPS or (abs(ux) <= EPS and uy < 0):
        ux, uy = -ux, -uy
    ux, uy = round(ux, 7) + 0.0, round(uy, 7) + 0.0
    off = round(a[0] * -uy + a[1] * ux, 6) + 0.0
    t0, t1 = a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy
    return (ux, uy, off), min(t0, t1), max(t0, t1)


def _point(key, t):
    ux, uy, off = key
    return (ux * t - uy * off, uy * t + ux * off)


def _pieces(spans):
    """spans: list of (t0, t1, tag). Returns the elementary pieces (t0, t1, [tags covering it])."""
    cuts = sorted({round(t, 6) for s in spans for t in s[:2]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < 1e-5:
            continue
        m = (a + b) / 2
        tags = [s[2] for s in spans if s[0] - 1e-6 <= m <= s[1] + 1e-6]
        if tags:
            out.append((a, b, tags))
    return out


def _outline(group_faces):
    """Outline segments of a set of coplanar faces: edges that belong to one face only, each with that face."""
    lines = {}
    for f in group_faces:
        n = len(f.pts)
        for i in range(n):
            a, b = f.pts[i], f.pts[(i + 1) % n]
            if math.dist(a, b) < 1e-6:
                continue
            key, t0, t1 = _line_key(a, b)
            lines.setdefault(key, []).append((t0, t1, f))
    out = []
    for key, spans in lines.items():
        run = None
        for a, b, tags in _pieces(spans):
            if len(tags) == 1:
                if run and abs(run[1] - a) < 1e-6 and run[2] is tags[0]:
                    run = (run[0], b, run[2])
                else:
                    if run:
                        out.append(((_point(key, run[0]), _point(key, run[1])), (run[2],)))
                    run = (a, b, tags[0])
            elif run:
                out.append(((_point(key, run[0]), _point(key, run[1])), (run[2],)))
                run = None
        if run:
            out.append(((_point(key, run[0]), _point(key, run[1])), (run[2],)))
    return out


def _clip_inside(p0, d, poly, tol=1e-5):
    """Parameter range of p0 + t d (t in [0, 1]) inside a convex counter-clockwise polygon or on its edge, or None.
    A line on the edge of a nearer face counts as covered: where that edge is an outline the nearer face draws the same
    line itself, and where it is a seam between two cells of one wall the line must not show through."""
    lo, hi = 0.0, 1.0
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ex, ez = b[0] - a[0], b[1] - a[1]
        L = math.hypot(ex, ez) or 1.0
        # inward distance of a point q: cross(e, q - a) / L, must be > tol
        num = (ex * (p0[1] - a[1]) - ez * (p0[0] - a[0])) / L + tol
        den = (ex * d[1] - ez * d[0]) / L
        if abs(den) < 1e-12:
            if num <= 0:
                return None
            continue
        t = -num / den
        if den > 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
        if lo >= hi:
            return None
    return lo, hi


def _hidden(seg, depth_fn, f):
    """Parameter range of the segment that face f covers and is in front of, or None."""
    p0, p1 = seg
    d = (p1[0] - p0[0], p1[1] - p0[1])
    ranges = []
    for tri in f.convex:
        r = _clip_inside(p0, d, tri)
        if r is None:
            continue
        lo, hi = r
        # f nearer than the segment where g(t) = depth_seg(t) - depth_f(t) > tol
        g0 = depth_fn(p0[0], p0[1]) - f.depth(p0[0], p0[1])
        g1 = depth_fn(p1[0], p1[1]) - f.depth(p1[0], p1[1])
        tol = 1e-5
        if abs(g1 - g0) < 1e-12:
            if g0 <= tol:
                continue
        else:
            t = (tol - g0) / (g1 - g0)
            if g1 > g0:
                lo = max(lo, t)
            else:
                hi = min(hi, t)
        if hi - lo > 1e-9:
            ranges.append((lo, hi))
    return ranges


def _inside_same(seg, f):
    """Parameter ranges of the segment strictly inside face f of its own group (two coplanar faces that overlap, as the two
    roof planes do at the ridge: the overlap is inside the outline and is not drawn)."""
    p0, p1 = seg
    d = (p1[0] - p0[0], p1[1] - p0[1])
    out = []
    for tri in f.convex:
        r = _clip_inside(p0, d, tri, -1e-5)
        if r and r[1] - r[0] > 1e-9:
            out.append(r)
    return out


def _subtract(ranges):
    ranges = sorted(ranges)
    out, a = [], 0.0
    for lo, hi in ranges:
        if lo > a + 1e-9:
            out.append((a, lo))
        a = max(a, hi)
    if a < 1.0 - 1e-9:
        out.append((a, 1.0))
    return out


def _order(fs, grid):
    """Faces in painting order, far to near."""
    n = len(fs)
    after = [[] for _ in range(n)]       # after[i]: faces that must be painted after face i
    indeg = [0] * n
    for i, f in enumerate(fs):
        for j in grid.near(f.bbox):
            if j <= i or not _overlap(f.bbox, fs[j].bbox):
                continue
            g = fs[j]
            pt = _common_point(f, g)
            if pt is None:
                continue
            df, dg = f.depth(*pt), g.depth(*pt)
            if abs(df - dg) < 1e-7:
                continue
            a, b = (i, j) if df > dg else (j, i)      # a is farther: paint a first
            after[a].append(b)
            indeg[b] += 1
    import heapq
    far = [-max(f.dep) for f in fs]
    heap = [(far[i], i) for i in range(n) if indeg[i] == 0]
    heapq.heapify(heap)
    done, out = [False] * n, []
    while len(out) < n:
        if not heap:                          # a cycle (not expected): take the farthest face left
            i = min((k for k in range(n) if not done[k]), key=lambda k: far[k])
            indeg[i] = 0
            heapq.heappush(heap, (far[i], i))
        _, i = heapq.heappop(heap)
        if done[i]:
            continue
        done[i] = True
        out.append(fs[i])
        for b in after[i]:
            indeg[b] -= 1
            if indeg[b] == 0 and not done[b]:
                heapq.heappush(heap, (far[b], b))
    return out


def _clip_poly(subject, clip):
    """Sutherland-Hodgman: subject clipped by a convex counter-clockwise polygon."""
    out = subject
    n = len(clip)
    for i in range(n):
        if not out:
            return []
        a, b = clip[i], clip[(i + 1) % n]

        def side(p):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
        inp, out = out, []
        for k in range(len(inp)):
            p, q = inp[k - 1], inp[k]
            sp, sq = side(p), side(q)
            if sq >= 0:
                if sp < 0:
                    t = sp / (sp - sq)
                    out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
                out.append(q)
            elif sp >= 0:
                t = sp / (sp - sq)
                out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def _common_point(f, g):
    for a in f.convex:
        for b in g.convex:
            c = _clip_poly(a, b)
            if len(c) >= 3:
                ar = _signed2(c)
                if ar > 1e-8:
                    cx = sum(p[0] for p in c) / len(c)
                    cz = sum(p[1] for p in c) / len(c)
                    return (cx, cz)
    return None


# ---------------------------------------------------------------- the elevation
def elevation(spec, side, fills=False):
    """Everything an elevation sheet needs, in metres on the sheet (s across, z up):

      lines     visible line segments: {"a": (s, z), "b": (s, z), "group", "kind", "element", "part", "depth": (at a, at b)}
                (depth: distance into the view, larger is farther)
      loops     closed outlines among those lines, per group: {"group", "points"} (a subset of lines, for DXF)
      fills     (only with fills=True) faces in painting order, far to near: {"points", "colour", "kind", "part"}
      extent    [s0, z0, s1, z1] of the building's bounds (solids.bounds: no sills, sunshades, canopy, steps or bands)
      levels    [(z, label)] from the ground up
      openings  openings on outside walls that face this side: {"id", "type", "s0", "s1", "z0", "z1", "width", "height"}
    """
    if side not in SIDES:
        raise ValueError("Unknown elevation: %s" % side)
    if not isinstance(spec, dict) or spec.get("kind") != "building":
        raise ValueError("Elevations are drawn for buildings only.")
    fs = faces(spec, side)
    groups = {}
    for f in fs:
        sl = f.solid
        a, b, c = f.plane
        key = (sl["kind"], sl.get("part"), round(a, 5), round(b, 5), round(c, 5))     # two walls meeting flush at a corner join
        groups.setdefault(key, []).append(f)
    grid = Grid(fs)
    segs = []
    for key, gf in groups.items():
        depth_fn = gf[0].depth
        own = set(id(f) for f in gf)
        for seg, src in _outline(gf):
            bb = (min(seg[0][0], seg[1][0]), min(seg[0][1], seg[1][1]), max(seg[0][0], seg[1][0]), max(seg[0][1], seg[1][1]))
            hid = []
            for j in grid.near(bb):
                f = fs[j]
                fb = f.bbox
                if bb[0] > fb[2] + EPS or fb[0] > bb[2] + EPS or bb[1] > fb[3] + EPS or fb[1] > bb[3] + EPS:
                    continue
                if id(f) in own:
                    if f not in src:
                        hid += _inside_same(seg, f)
                else:
                    hid += _hidden(seg, depth_fn, f)
            (x0, z0), (x1, z1) = seg
            for lo, hi in _subtract(hid):
                if (hi - lo) * math.hypot(x1 - x0, z1 - z0) < 1e-4:
                    continue
                segs.append(((x0 + (x1 - x0) * lo, z0 + (z1 - z0) * lo), (x0 + (x1 - x0) * hi, z0 + (z1 - z0) * hi),
                             GROUP.get(src[0].solid["kind"], "trim"), src[0].solid, gf[0].plane))
    lines = _dedupe(segs)
    out = {"side": side, "label": LABEL[side], "lines": lines, "loops": _loops(lines)}
    if fills:
        out["fills"] = [{"points": f.pts, "colour": f.colour, "kind": f.solid["kind"], "part": f.solid.get("part")}
                        for f in _order(fs, grid)]
    across, _ = FRAME[side]
    lo, hi = SOL.bounds(SOL.solids(spec))
    ss = [lo[0] * across[0] + lo[1] * across[1], hi[0] * across[0] + hi[1] * across[1]]
    out["extent"] = [round(min(ss), 6), round(lo[2], 6), round(max(ss), 6), round(hi[2], 6)]
    out["levels"] = levels(spec, hi[2])
    out["openings"] = openings(spec, side)
    return out


def _dedupe(segs):
    """Lines that lie on top of each other are drawn once, by the part with the lowest PRIORITY number."""
    by = {}
    for a, b, grp, sl, plane in segs:
        key, t0, t1 = _line_key(a, b)
        by.setdefault(key, []).append((t0, t1, (PRIORITY[grp], grp, sl["kind"], sl.get("element"), sl.get("part"), plane)))
    out = []
    for key, spans in by.items():
        run = None
        for a, b, tags in _pieces(spans):
            # the part that keeps the line; where it is a tie, the nearer one
            tag = min(tags, key=lambda t: (t[0], t[1], t[2], _depth_at(t[5], _point(key, (a + b) / 2)), str(t[3]), str(t[4])))
            if run and run[2] == tag and abs(run[1] - a) < 1e-6:
                run = (run[0], b, tag)
            else:
                if run:
                    out.append(run + (key,))
                run = (a, b, tag)
        if run:
            out.append(run + (key,))
    res = []
    for a, b, tag, key in out:
        p, q = _point(key, a), _point(key, b)
        res.append({"a": (round(p[0], 6) + 0.0, round(p[1], 6) + 0.0), "b": (round(q[0], 6) + 0.0, round(q[1], 6) + 0.0),
                    "group": tag[1], "kind": tag[2], "element": tag[3], "part": tag[4],
                    "depth": (round(_depth_at(tag[5], p), 6), round(_depth_at(tag[5], q), 6))})
    res.sort(key=lambda r: (PRIORITY[r["group"]], r["a"], r["b"]))
    return res


def _depth_at(plane, p):
    return plane[0] * p[0] + plane[1] * p[1] + plane[2]


def _loops(lines):
    """Closed outlines: connected sets of lines of one group in which every corner joins exactly two lines."""
    out = []
    by = {}
    for i, ln in enumerate(lines):
        by.setdefault(ln["group"], []).append(i)
    for grp, idx in by.items():
        adj = {}
        for i in idx:
            for p in (lines[i]["a"], lines[i]["b"]):
                adj.setdefault((round(p[0], 5), round(p[1], 5)), []).append(i)
        seen = set()
        for i in idx:
            if i in seen:
                continue
            comp, stack = [], [i]
            seen.add(i)
            while stack:
                k = stack.pop()
                comp.append(k)
                for p in (lines[k]["a"], lines[k]["b"]):
                    for m in adj[(round(p[0], 5), round(p[1], 5))]:
                        if m not in seen:
                            seen.add(m)
                            stack.append(m)
            corners = {}
            for k in comp:
                for p in (lines[k]["a"], lines[k]["b"]):
                    q = (round(p[0], 5), round(p[1], 5))
                    corners[q] = corners.get(q, 0) + 1
            if len(comp) < 3 or any(c != 2 for c in corners.values()):
                continue
            pts, left = [lines[comp[0]]["a"], lines[comp[0]]["b"]], set(comp[1:])
            while left:
                end = (round(pts[-1][0], 5), round(pts[-1][1], 5))
                k = next(k for k in left if end in ((round(lines[k]["a"][0], 5), round(lines[k]["a"][1], 5)),
                                                    (round(lines[k]["b"][0], 5), round(lines[k]["b"][1], 5))))
                left.discard(k)
                a, b = lines[k]["a"], lines[k]["b"]
                nxt = b if (round(a[0], 5), round(a[1], 5)) == end else a
                pts.append(nxt)
            out.append({"group": grp, "points": pts[:-1], "lines": sorted(comp)})
    return out


def levels(spec, top):
    """(z, label) for the level marks: ground, plinth top, each floor, roof level, parapet or ridge top."""
    st = spec["storeys"]
    out = [(0.0, "Ground")]
    for i, s in enumerate(st):
        name = "%s floor" % s["name"]
        if i == 0 and s["elevation"] > 0.01:
            name = "Plinth top, %s floor" % s["name"]
        out.append((s["elevation"], name))
    roof_z = st[-1]["elevation"] + st[-1]["height"]
    roof = spec.get("roof") or {}
    if roof.get("type", "flat") == "gable":
        out.append((roof_z, "Eaves, top of wall"))
        out.append((top, "Ridge top"))
    else:
        out.append((roof_z, "Roof level"))
        if top > roof_z + 0.01:
            out.append((top, "Parapet top"))
    seen, res = set(), []
    for z, t in out:
        k = round(z, 4)
        if k in seen:
            continue
        seen.add(k)
        res.append((round(z, 6), t))
    return sorted(res)


def openings(spec, side):
    """Openings in outside walls that face this side, with where they sit on the sheet."""
    across, into = FRAME[side]
    elev = {s["name"]: s["elevation"] for s in spec["storeys"]}
    walls = {w["id"]: w for w in spec.get("walls", [])}
    fp = spec["footprint"]
    from .geom import point_in_poly
    out = []
    for o, oid in zip(spec.get("openings", []), opening_ids(spec)):
        w = walls.get(o.get("wall"))
        if not w or w.get("type") != "ext":
            continue
        a, b = w["start"], w["end"]
        L = math.dist(a, b) or 1.0
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        n = (-u[1], u[0])
        mid = (a[0] + u[0] * L / 2 + n[0] * 0.3, a[1] + u[1] * L / 2 + n[1] * 0.3)
        if point_in_poly(mid[0], mid[1], fp):
            n = (-n[0], -n[1])
        if n[0] * into[0] + n[1] * into[1] > -0.5:
            continue
        p0 = (a[0] + u[0] * o["offset"], a[1] + u[1] * o["offset"])
        p1 = (p0[0] + u[0] * o["width"], p0[1] + u[1] * o["width"])
        s0, s1 = sorted((p0[0] * across[0] + p0[1] * across[1], p1[0] * across[0] + p1[1] * across[1]))
        z0 = elev.get(w["storey"], 0) + o.get("sill", 0)
        out.append({"id": oid, "wall": w["id"], "type": (o.get("fill") or {}).get("type", "window"),
                    "s0": round(s0, 6), "s1": round(s1, 6), "z0": round(z0, 6), "z1": round(z0 + o["height"], 6),
                    "width": o["width"], "height": o["height"], "thickness": wall_t(w)})
    return out
