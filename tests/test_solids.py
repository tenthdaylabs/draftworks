"""The 3D model in Python (shared/solids.py) measured against the quantities, the same way every build
measures the Blender model. Wall and slab volumes must agree within 1 percent."""
import json
import os
import random

import pytest

from shared import edits, generate, quantities, rules, solids
from scripts.evaluate import random_building

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOL = 0.01
KINDS = {"wall", "slab", "window", "door", "plinth", "parapet", "coping", "stair", "roof", "context",
         "sill", "sunshade", "canopy", "steps", "band"}


def starting_points():
    out = [(t["id"], generate.generate(t["kind"], t["params"])) for t in generate.TEMPLATES if t["kind"] == "building"]
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        out.append(("l-shape", json.load(f)))
    return out


def random_valid(n=48, seed=20261211):
    """Random designs drawn the way scripts/evaluate.py draws them, kept only when the rules find no error."""
    rnd = random.Random(seed)
    out = []
    while len(out) < n:
        s = random_building(rnd)
        if not rules.errors(s):
            out.append(("random-%02d" % len(out), s))
    return out


def gaps(spec):
    """Relative gap between solids and quantities for walls and slabs."""
    v = solids.volumes(solids.solids(spec))
    q = quantities.quantities(spec)
    c = q["check"]
    out = {"wall": abs(v["wall"] - c["walls_m3"]) / c["walls_m3"], "slab": abs(v["slab"] - c["slabs_m3"]) / c["slabs_m3"]}
    par = [ln["qty"] for ln in q["lines"] if ln["key"] == "parapet_vol"]
    if par and par[0]:
        out["parapet"] = abs(v["parapet"] - par[0]) / par[0]
    return out


def assert_agrees(name, spec):
    g = gaps(spec)
    for k, x in g.items():
        assert x <= TOL, "%s: %s volume differs by %.4f%%" % (name, k, 100 * x)
    return g


@pytest.mark.parametrize("name,spec", starting_points(), ids=lambda x: x if isinstance(x, str) else "")
def test_starting_points_agree_with_quantities(name, spec):
    assert_agrees(name, spec)


def test_random_designs_agree_with_quantities():
    cases = random_valid(48)
    assert len(cases) >= 48
    worst = {}
    for name, spec in cases:
        for k, x in assert_agrees(name, spec).items():
            worst[k] = max(worst.get(k, 0.0), x)
    assert set(worst) >= {"wall", "slab"}


@pytest.mark.parametrize("name,spec", starting_points()[:2] + random_valid(6, seed=7), ids=lambda x: x if isinstance(x, str) else "")
def test_volumes_agree_after_each_kind_of_edit(name, spec):
    ids = rules.opening_ids(spec)
    win = next(i for i, o in zip(ids, spec["openings"]) if o["fill"]["type"] == "window")
    walls = {w["id"]: w for w in spec["walls"]}
    interior = next(w for w in spec["walls"] if w.get("type") != "ext" and w["id"].endswith("_front"))
    ops = [{"op": "move_wall", "wall": "GF_E", "distance": 0.4},
           {"op": "move_wall", "wall": "GF_S", "distance": -0.2},
           {"op": "move_wall", "wall": interior["id"], "distance": -0.2},
           {"op": "add_opening", "wall": "GF_W", "offset": 0.1, "width": 0.3, "height": 0.3, "sill": 2.0, "fill": "vent"},
           {"op": "move_opening", "opening": win, "offset": round(spec["openings"][ids.index(win)]["offset"] - 0.05, 3)},
           {"op": "resize_opening", "opening": win, "height": 1.1},
           {"op": "remove_opening", "opening": win},
           {"op": "set_storey_height", "storey": spec["storeys"][0]["name"], "height": spec["storeys"][0]["height"] + 0.25},
           {"op": "set_wall_thickness", "wall": interior["id"], "thickness": 0.2}]
    assert walls
    applied = 0
    for op in ops:
        r = edits.apply(spec, op)
        if not r["ok"]:
            continue
        applied += 1
        assert_agrees("%s after %s" % (name, op["op"]), r["spec"])
    assert applied >= 7, "too few edits applied on %s" % name


def test_every_solid_names_its_kind_and_a_real_element():
    for name, spec in starting_points():
        sl = solids.solids(spec)
        wall_ids = {w["id"] for w in spec["walls"]}
        op_ids = set(rules.opening_ids(spec))
        storeys = {s["name"] for s in spec["storeys"]}
        for s in sl:
            assert s["kind"] in KINDS, s
            e = s["element"]
            assert e in wall_ids | op_ids | storeys | {"footprint", "roof", "site"} or e.startswith("stair:"), (name, e)
            if s["kind"] in ("window", "door", "sill", "sunshade", "canopy", "steps"):
                assert e in op_ids
            if s["kind"] == "slab":
                assert e in storeys


def test_walls_are_cut_round_openings():
    spec = generate.generate("building", {"floors": 1})
    sl = solids.solids(spec)
    ids = rules.opening_ids(spec)
    for oid, o in zip(ids, spec["openings"]):
        if o["fill"]["type"] == "arch":
            continue
        fill = next(s for s in sl if s["element"] == oid)
        c = [(fill["min"][k] + fill["max"][k]) / 2 for k in range(3)]
        for s in sl:
            if s["kind"] == "wall" and s["element"] == o["wall"] and s["shape"] == "box":
                inside = all(s["min"][k] + 1e-6 < c[k] < s["max"][k] - 1e-6 for k in range(3))
                assert not inside, (oid, s)
    # a wall with openings is more than one box; a wall with none is one
    per_wall = {}
    for s in sl:
        if s["kind"] == "wall":
            per_wall[s["element"]] = per_wall.get(s["element"], 0) + 1
    assert per_wall["GF_S"] > 1 and per_wall["GF_back2"] == 1


def test_box_house_by_hand():
    W, D, H, sl = 10.0, 8.0, 3.0, 0.15
    spec = {"kind": "building", "footprint": [[0, 0], [W, 0], [W, D], [0, D]],
            "storeys": [{"name": "GF", "elevation": 0.45, "height": H, "slab_thickness": sl}],
            "walls": [{"id": "S", "storey": "GF", "start": [0, 0], "end": [W, 0], "type": "ext"},
                      {"id": "E", "storey": "GF", "start": [W, 0], "end": [W, D], "type": "ext"},
                      {"id": "N", "storey": "GF", "start": [W, D], "end": [0, D], "type": "ext"},
                      {"id": "W", "storey": "GF", "start": [0, D], "end": [0, 0], "type": "ext"}],
            "openings": [{"wall": "S", "offset": 2, "width": 1.5, "height": 1.2, "sill": 0.9, "fill": {"type": "window"}}],
            "roof": {"type": "flat", "parapet_height": 1.0}}
    v = solids.volumes(solids.solids(spec))
    assert v["wall"] == pytest.approx((36.0 * (H - sl) - 1.5 * 1.2) * 0.23, abs=1e-6)
    assert v["slab"] == pytest.approx(10.23 * 8.23 * sl, abs=1e-6)
    assert v["plinth"] == pytest.approx(10.33 * 8.33 * 0.45, abs=1e-6)
    b = solids.bounds(solids.solids(spec))
    assert b[0][:2] == [-0.165, -0.165] and b[1][:2] == [10.165, 8.165]     # the plinth is 50 mm proud of the wall


def test_skewed_walls_become_prisms_with_the_right_volume():
    spec = generate.generate("building", {"floors": 1})
    spec["walls"].append({"id": "GF_diag", "storey": "GF", "start": [1, 1], "end": [3, 3], "type": "int"})
    sl = [s for s in solids.solids(spec) if s["element"] == "GF_diag"]
    assert sl and all(s["shape"] == "prism" for s in sl)
    L = 2 ** 0.5 * 2
    assert sum(solids.volume(s) for s in sl) == pytest.approx(L * 2.85 * 0.115, abs=1e-4)      # corners are rounded to 1 micrometre


def test_gable_roof_parts():
    spec = generate.generate("building", {"width": 9, "depth": 9, "floors": 1, "roof": "gable"})
    sl = solids.solids(spec)
    assert sum(1 for s in sl if s["kind"] == "roof") == 2
    assert sum(1 for s in sl if s["kind"] == "wall" and s["element"] == "roof") == 2
    assert not any(s["kind"] == "parapet" for s in sl)
    q = next(ln["qty"] for ln in quantities.quantities(spec)["lines"] if ln["key"] == "gable_walls")
    got = sum(solids.volume(s) for s in sl if s["kind"] == "wall" and s["element"] == "roof")
    assert got == pytest.approx(q, abs=1e-3)


def test_bridges_are_refused():
    with pytest.raises(ValueError):
        solids.solids(generate.generate("bridge", {}))


def test_solids_are_plain_json():
    spec = generate.generate("building", {})
    sl = solids.solids(spec)
    assert json.loads(json.dumps(sl)) == sl
