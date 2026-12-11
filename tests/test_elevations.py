"""The four building elevations: sizes, openings, hidden parts, styles, units and DXF."""
import io
import json
import math
import os
import re
import xml.etree.ElementTree as ET

import pytest

from shared import drawings, dxf, elevation as E, generate, solids, units as U

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def buildings():
    out = [(t["id"], generate.generate(t["kind"], t["params"], t["title"])) for t in generate.TEMPLATES if t["kind"] == "building"]
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        out.append(("l-shape", json.load(f)))
    return out


CASES = [(n, s, side) for n, s in buildings() for side in E.SIDES]
IDS = ["%s-%s" % (n, side) for n, _, side in CASES]
_CACHE = {}


def elev(name, spec, side):
    if (name, side) not in _CACHE:
        _CACHE[(name, side)] = E.elevation(spec, side, fills=True)
    return _CACHE[(name, side)]


def test_views_list_plans_then_elevations_then_site():
    s = generate.generate("building", generate.TEMPLATES[2]["params"])
    assert drawings.views(s) == ["GF", "F1", "elevation:front", "elevation:rear", "elevation:left", "elevation:right", "site"]
    assert [drawings.view_label(v) for v in drawings.views(s)[2:6]] == ["Front elevation", "Rear elevation", "Left elevation", "Right elevation"]
    assert drawings.views(generate.generate("bridge", {})) == ["elevation"]


@pytest.mark.parametrize("name,spec,side", CASES, ids=IDS)
def test_overall_width_and_height_are_the_building_bounds(name, spec, side):
    lo, hi = solids.bounds(solids.solids(spec))
    across = E.FRAME[side][0]
    width = abs((hi[0] - lo[0]) * across[0]) + abs((hi[1] - lo[1]) * across[1])
    e = elev(name, spec, side)
    s0, z0, s1, z1 = e["extent"]
    assert s1 - s0 == pytest.approx(width, abs=1e-6)          # lines are placed to the micrometre, so 2e-6 below
    assert z0 == pytest.approx(0.0, abs=1e-6) and z1 == pytest.approx(hi[2], abs=1e-6)
    # the drawn building reaches exactly to those bounds (sills, sunshades, canopy, steps and bands may stick out)
    pts = [p for ln in e["lines"] if ln["kind"] not in solids.ELEVATION_KINDS for p in (ln["a"], ln["b"])]
    assert min(p[0] for p in pts) == pytest.approx(s0, abs=2e-6) and max(p[0] for p in pts) == pytest.approx(s1, abs=2e-6)
    assert max(p[1] for p in pts) == pytest.approx(z1, abs=2e-6)
    svg = drawings.drawing(spec, "elevation:" + side)
    assert ">%s</text>" % U.length(width) in svg and ">%s</text>" % U.length(hi[2]) in svg


def _outward(spec, w):
    """Outward normal of an outside wall, from the footprint's winding (independent of the code under test)."""
    fp = spec["footprint"]
    area = sum(fp[i][0] * fp[(i + 1) % len(fp)][1] - fp[(i + 1) % len(fp)][0] * fp[i][1] for i in range(len(fp)))
    (ax, ay), (bx, by) = w["start"], w["end"]
    L = math.dist(w["start"], w["end"])
    ux, uy = (bx - ax) / L, (by - ay) / L
    return (uy, -ux) if area > 0 else (-uy, ux)


def _covered(lines, a, b, need):
    """True when visible lines cover at least `need` of the segment a-b."""
    L = math.dist(a, b)
    got = 0.0
    for ln in lines:
        p, q = ln["a"], ln["b"]
        cross = lambda r: (b[0] - a[0]) * (r[1] - a[1]) - (b[1] - a[1]) * (r[0] - a[0])
        if abs(cross(p)) > 1e-5 * L or abs(cross(q)) > 1e-5 * L:
            continue
        t = sorted(((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1]), (q[0] - a[0]) * (b[0] - a[0]) + (q[1] - a[1]) * (b[1] - a[1])))
        got += max(0.0, min(t[1], L * L) - max(t[0], 0.0)) / L
    return got >= need * L


@pytest.mark.parametrize("name,spec,side", CASES, ids=IDS)
def test_every_opening_on_the_face_appears_once_with_its_size_and_level(name, spec, side):
    into = E.FRAME[side][1]
    walls = {w["id"]: w for w in spec["walls"]}
    elev_of = {s["name"]: s["elevation"] for s in spec["storeys"]}
    from shared.rules import opening_ids
    want = {}
    for o, oid in zip(spec["openings"], opening_ids(spec)):
        w = walls[o["wall"]]
        if w.get("type") == "ext" and _outward(spec, w)[0] * into[0] + _outward(spec, w)[1] * into[1] < -0.5:
            want[oid] = o, w
    e = elev(name, spec, side)
    got = [o["id"] for o in e["openings"]]
    assert sorted(got) == sorted(want) and len(got) == len(set(got))
    assert want, "every starting point has openings on every side"
    for o in e["openings"]:
        src, w = want[o["id"]]
        assert o["width"] == src["width"] and o["height"] == src["height"]
        assert o["z0"] == pytest.approx(elev_of[w["storey"]] + src.get("sill", 0), abs=1e-9)
        assert o["s1"] - o["s0"] == pytest.approx(src["width"], abs=1e-9)
        # both sides of the opening are drawn for most of their height (a sunshade or a canopy may cover a little)
        for s in (o["s0"], o["s1"]):
            assert _covered(e["lines"], (s, o["z0"]), (s, o["z1"]), 0.8), (o["id"], s)


def test_each_outside_opening_is_on_exactly_one_elevation():
    for name, spec in buildings():
        seen = {}
        for side in E.SIDES:
            for o in elev(name, spec, side)["openings"]:
                seen[o["id"]] = seen.get(o["id"], 0) + 1
        walls = {w["id"]: w for w in spec["walls"]}
        from shared.rules import opening_ids
        ext = [oid for o, oid in zip(spec["openings"], opening_ids(spec)) if walls[o["wall"]].get("type") == "ext"]
        assert sorted(seen) == sorted(ext) and set(seen.values()) == {1}, name


def _inside(poly, p, margin):
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.dist(a, b)
        if ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / L < margin:
            return False
    return True


@pytest.mark.parametrize("name,spec,side", CASES, ids=IDS)
def test_no_line_is_drawn_through_a_nearer_face(name, spec, side):
    """Brute force, independent of the clipping: at points along every visible line, no face that covers the point
    (by more than 1 mm) is nearer to the viewer than the line."""
    fs = E.faces(spec, side)
    e = elev(name, spec, side)
    for ln in e["lines"]:
        for t in (0.1, 0.5, 0.9):
            p = (ln["a"][0] + (ln["b"][0] - ln["a"][0]) * t, ln["a"][1] + (ln["b"][1] - ln["a"][1]) * t)
            d = ln["depth"][0] + (ln["depth"][1] - ln["depth"][0]) * t
            for f in fs:
                if any(_inside(tri, p, 1e-3) for tri in f.convex):
                    assert f.depth(*p) >= d - 1e-4, (ln, f.solid["kind"], f.solid.get("element"))


@pytest.mark.parametrize("name,spec,side", CASES, ids=IDS)
def test_inside_walls_never_show(name, spec, side):
    inner = {w["id"] for w in spec["walls"] if w.get("type") != "ext"}
    assert not [ln for ln in elev(name, spec, side)["lines"] if ln["element"] in inner]


def test_l_shape_far_wing_is_hidden_behind_the_near_wing():
    name, spec = buildings()[-1]
    e = elev(name, spec, "right")              # seen from +x: the wing at x = 10 (y 0 to 5) is in front of the wing at x = 5
    far = [ln for ln in e["lines"] if ln["element"] in ("GF_e4", "F1_e4")]
    assert far, "the far wing's wall shows where nothing is in front of it"
    for ln in far:                              # and only beyond the near wing, which ends at y = 5 plus the wall
        assert min(ln["a"][0], ln["b"][0]) >= 5.115 - 1e-6, ln
    near = [ln for ln in e["lines"] if ln["element"] in ("GF_e2", "F1_e2")]
    assert max(max(ln["a"][0], ln["b"][0]) for ln in near) <= 5.115 + 1e-6


def test_gable_roof_is_drawn_from_the_right_side():
    spec = generate.generate("building", generate.TEMPLATES[1]["params"])
    from shared.geom import poly_bbox
    from shared.rules import outer_footprint
    x0, y0, x1, y1 = poly_bbox(outer_footprint(spec))
    turn = (y1 - y0) > (x1 - x0)                # the ridge runs along the longer side, along x when they are equal
    ridge_sides = ("left", "right") if turn else ("front", "rear")
    for side in E.SIDES:
        e = E.elevation(spec, side)
        s0, _, s1, top = e["extent"]
        tops = [p for ln in e["lines"] for p in (ln["a"], ln["b"]) if abs(p[1] - top) < 1e-6]
        if side in ridge_sides:                 # the long side: the ridge is a level line the whole width of the roof
            assert min(p[0] for p in tops) == pytest.approx(s0, abs=1e-6) and max(p[0] for p in tops) == pytest.approx(s1, abs=1e-6)
        else:                                   # the gable end: the top is the apex, at the middle
            assert all(abs(p[0] - (s0 + s1) / 2) < 0.1 for p in tops), (side, tops)
            # the far gable wall is hidden: every gable wall line is on the near end wall
            gw = [ln for ln in e["lines"] if ln["kind"] == "wall" and ln["element"] == "roof"]
            assert gw and len({round(ln["depth"][0], 3) for ln in gw if abs(ln["depth"][0] - ln["depth"][1]) < 1e-9}) == 1


@pytest.mark.parametrize("units", ["m", "ft"])
@pytest.mark.parametrize("style", ["line", "colour"])
def test_svg_styles_units_and_title_block(units, style):
    for name, spec in buildings():
        for side in E.SIDES:
            svg = drawings.drawing(spec, "elevation:" + side, units, style)
            ET.fromstring(svg)
            assert "SheetZero, Tenth Day Labs" in svg and "Concept, not for construction" in svg
            assert ("feet" if units == "ft" else "metres") in svg
            assert drawings.view_label("elevation:" + side) in svg
            assert bool(re.search(r'<path d="M[^"]*Z" fill="(#\w{6})" stroke="\1"', svg)) == (style == "colour")       # filled faces only in colour
            for z, label in E.levels(spec, solids.bounds(solids.solids(spec))[1][2]):
                assert ">+%s</tspan> %s<" % (U.length(z, units), label) in svg


def test_colour_style_uses_the_picked_colours():
    from shared import edits
    spec = generate.generate("building", {})
    spec = edits.apply(spec, {"op": "set_colour", "part": "wall", "colour": "#2B6E8F"})["spec"]
    svg = drawings.drawing(spec, "elevation:front", style="colour")
    assert 'fill="#2B6E8F"' in svg
    assert "#2B6E8F" not in drawings.drawing(spec, "elevation:front")       # the line style is paper and ink only


def test_levels():
    spec = generate.generate("building", {})
    assert [t for _, t in E.levels(spec, 7.51)] == ["Ground", "Plinth top, GF floor", "F1 floor", "Roof level", "Parapet top"]
    gable = generate.generate("building", generate.TEMPLATES[1]["params"])
    assert [t for _, t in E.levels(gable, 5.8)][-2:] == ["Eaves, top of wall", "Ridge top"]


def test_bridge_has_no_building_elevations():
    with pytest.raises(ValueError):
        E.elevation(generate.generate("bridge", {}), "front")


def test_export_bundle_has_the_elevations(tmp_path):
    from shared import outputs
    files = outputs.write_drawings(generate.generate("building", {}), str(tmp_path))
    for side in E.SIDES:
        for ext in (".svg", "-colour.svg", ".dxf"):
            f = "drawings/elevation_%s%s" % (side, ext)
            assert f in files and os.path.getsize(os.path.join(str(tmp_path), f)) > 1000


def test_elevation_dxf_layers_closed_outlines_and_sizes():
    ezdxf = pytest.importorskip("ezdxf")
    for name, spec in buildings():
        lo, hi = solids.bounds(solids.solids(spec))
        for side in E.SIDES:
            doc = ezdxf.read(io.StringIO(dxf.dxf(spec, "elevation:" + side)))
            assert not doc.audit().has_errors
            msp = doc.modelspace()
            layers = {e.dxf.layer for e in msp}
            assert {"A-ELEV-WALL", "A-ELEV-OPEN", "A-ELEV-TRIM", "A-ELEV-GRND", "A-ELEV-LEVEL", "A-DIMS", "TITLE"} <= layers
            closed = [e for e in msp if e.dxftype() == "POLYLINE" and e.is_closed and e.dxf.layer == "A-ELEV-OPEN"]
            assert closed, "window and door frames are closed polylines"
            across = E.FRAME[side][0]
            width = abs((hi[0] - lo[0]) * across[0]) + abs((hi[1] - lo[1]) * across[1])
            texts = [e.dxf.text for e in msp if e.dxftype() == "TEXT" and e.dxf.layer == "A-DIMS"]
            assert "%.2f" % width in texts and "%.2f" % hi[2] in texts
            ys = [v.dxf.location.y for e in msp if e.dxftype() == "POLYLINE" and e.dxf.layer.startswith("A-ELEV-") and e.dxf.layer != "A-ELEV-LEVEL"
                  for v in e.vertices] + [p.y for e in msp if e.dxftype() == "LINE" and e.dxf.layer.startswith("A-ELEV-") and e.dxf.layer != "A-ELEV-LEVEL"
                                          for p in (e.dxf.start, e.dxf.end)]
            assert min(ys) == pytest.approx(0.0, abs=1e-3) and max(ys) == pytest.approx(hi[2], abs=1e-3)      # real sizes, metres
