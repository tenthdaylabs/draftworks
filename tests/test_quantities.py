"""Quantities checked against hand arithmetic on simple shapes."""
import csv
import io
import math

import pytest

from shared import generate, quantities

T_EXT = 0.23


def box_house(W=10.0, D=8.0, H=3.0, slab=0.15, openings=(), parapet=1.0, storeys=1):
    st = [{"name": "F%d" % i, "elevation": 0.45 + i * H, "height": H, "slab_thickness": slab} for i in range(storeys)]
    walls = []
    for s in st:
        n = s["name"]
        walls += [{"id": n + "_S", "storey": n, "start": [0, 0], "end": [W, 0], "type": "ext"},
                  {"id": n + "_E", "storey": n, "start": [W, 0], "end": [W, D], "type": "ext"},
                  {"id": n + "_N", "storey": n, "start": [W, D], "end": [0, D], "type": "ext"},
                  {"id": n + "_W", "storey": n, "start": [0, D], "end": [0, 0], "type": "ext"}]
    return {"kind": "building", "footprint": [[0, 0], [W, 0], [W, D], [0, D]], "storeys": st, "walls": walls,
            "openings": list(openings), "rooms": [], "stairs": [], "roof": {"type": "flat", "parapet_height": parapet}}


def line(q, key):
    return next(ln["qty"] for ln in q["lines"] if ln["key"] == key)


def test_box_house_by_hand():
    q = quantities.quantities(box_house())
    hw = 3.0 - 0.15
    assert line(q, "ext_wall_len") == pytest.approx(36.0)
    assert line(q, "walls_gross") == pytest.approx(36.0 * T_EXT * hw, abs=1e-3)
    assert line(q, "built_up_floor") == pytest.approx(10.23 * 8.23, abs=1e-3)
    assert line(q, "slab_concrete") == pytest.approx(10.23 * 8.23 * 0.15, abs=1e-3)
    assert line(q, "parapet_len") == pytest.approx(2 * (10.23 + 8.23), abs=1e-3)
    assert line(q, "parapet_vol") == pytest.approx((10.23 * 8.23 - 9.93 * 7.93) * 1.0, abs=1e-3)
    assert line(q, "plaster") == pytest.approx(2 * 36.0 * hw, abs=1e-3)


def test_openings_come_out_of_walls_and_plaster():
    win = {"wall": "F0_S", "offset": 2, "width": 1.5, "height": 1.2, "sill": 0.9, "fill": {"type": "window"}}
    door = {"wall": "F0_E", "offset": 1, "width": 1.0, "height": 2.1, "sill": 0, "fill": {"type": "door", "main": True}}
    a = quantities.quantities(box_house())
    b = quantities.quantities(box_house(openings=[win, door]))
    holes = 1.5 * 1.2 + 1.0 * 2.1
    assert line(a, "walls_gross") - line(b, "walls_gross") == pytest.approx(holes * T_EXT, abs=1e-3)
    assert line(a, "plaster") - line(b, "plaster") == pytest.approx(2 * holes, abs=1e-3)
    sched = {(r["type"], r["width"], r["height"]): r["count"] for r in b["schedule"]}
    assert sched == {("Main door", 1.0, 2.1): 1, ("Window", 1.5, 1.2): 1}


def test_five_storeys_scale_linearly():
    one = quantities.quantities(box_house())
    five = quantities.quantities(box_house(storeys=5))
    assert line(five, "walls_gross") == pytest.approx(5 * line(one, "walls_gross"), abs=1e-3)
    assert line(five, "built_up_total") == pytest.approx(5 * line(one, "built_up_floor"), abs=1e-3)


def test_l_shape_built_up_area():
    s = box_house()
    s["footprint"] = [[0, 0], [10, 0], [10, 5], [5, 5], [5, 9], [0, 9]]
    q = quantities.quantities(s)
    A, P, e = 10 * 5 + 5 * 4, 38.0, 0.115
    assert line(q, "built_up_floor") == pytest.approx(A + P * e + 4 * e * e, abs=1e-3)   # orthogonal polygon offset


def test_stair_hole_comes_out_of_the_slab():
    s = generate.generate("building", {})
    q = quantities.quantities(s)
    st = s["stairs"][0]
    built = 10.23 * 9.73
    assert q["floors"][0]["slab_m2"] == pytest.approx(built - st["size"][0] * st["size"][1], abs=0.01)
    assert q["floors"][1]["slab_m2"] == pytest.approx(built, abs=0.01)


def test_interior_wall_junction_overlap():
    s = generate.generate("building", {"floors": 1})
    q = quantities.quantities(s)
    assert line(q, "brickwork") == pytest.approx(line(q, "walls_gross") - line(q, "junctions"), abs=1e-3)
    assert 0 < line(q, "junctions") < 0.05 * line(q, "walls_gross")


def test_gable_walls():
    s = generate.generate("building", {"width": 9, "depth": 9, "floors": 1, "roof": "gable"})
    q = quantities.quantities(s)
    Dl = 9.23
    rise = Dl / 2 * math.tan(math.radians(25))
    assert line(q, "gable_walls") == pytest.approx(2 * Dl * rise / 2 * T_EXT, abs=1e-3)


def test_bridge_by_hand():
    s = generate.generate("bridge", {"spans": [25, 30, 25], "lanes": 2, "footpath": 1.5})
    q = quantities.quantities(s)
    width = 7.5 + 2 * 1.5 + 2 * 0.45
    assert line(q, "deck_area") == pytest.approx(80 * width)
    assert line(q, "deck_slab") == pytest.approx(80 * width * 0.25)
    assert q["check"]["deck_m3"] == pytest.approx(80 * (width * 0.25 + 7.5 * 0.05 + 2 * 1.5 * 0.2), abs=1e-3)
    assert line(q, "pier_count") == 2
    g = s["girders"]
    assert line(q, "girder_vol") == pytest.approx(g["count"] * g["width"] * g["depth"] * 80, abs=1e-3)


def test_single_and_five_span_bridges():
    one = quantities.quantities(generate.generate("bridge", {"spans": [30]}))
    five = quantities.quantities(generate.generate("bridge", {"spans": [30] * 5}))
    assert line(one, "pier_count") == 0 and line(five, "pier_count") == 4
    assert line(five, "deck_area") == pytest.approx(5 * line(one, "deck_area"))


def test_cables_and_truss():
    cs = generate.generate("bridge", {"type": "cable_stayed", "spans": [60, 150, 60], "lanes": 4})
    q = quantities.quantities(cs)
    assert line(q, "cable_count") == 8 * cs["cable"]["cables_per_side"]
    assert line(q, "cable_len") > line(q, "cable_count") * 10
    tr = generate.generate("bridge", {"type": "truss", "spans": [48]})
    qt = quantities.quantities(tr)
    assert line(qt, "truss_len") > 2 * 2 * 48          # at least the chords


def test_cost_uses_only_typed_rates():
    s = generate.generate("building", {})
    q = quantities.quantities(s)
    assert q["cost"]["total"] is None
    q = quantities.quantities(s, {"brickwork": 100, "concrete": ""})
    assert q["cost"]["total"] == pytest.approx(round(100 * line(q, "brickwork"), 2))
    assert "concrete" in q["cost"]["missing"]


def test_csv():
    s = generate.generate("building", generate.TEMPLATES[2]["params"])
    text = quantities.to_csv(quantities.quantities(s, {"plaster": 10}))
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["Draftworks, Tenth Day Labs"]
    assert "not a bill of quantities" in rows[1][0].lower()
    assert any(r and r[0] == "Plot" for r in rows)
    assert any(r and r[0] == "Cost" for r in rows)
