"""Typed edit operations (shared/edits.py): normal cases, every refusal, the parts that follow an edit,
and the edit log with undo and redo."""
import copy
import json
import math
import os
import random

import pytest

from shared import edits, generate, look, quantities, rules, solids
from scripts.evaluate import random_building

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def house(**kw):
    return generate.generate("building", kw)


def box(walls=(), rooms=(), openings=(), W=10.0, D=8.0):
    """One storey, four exterior walls, plus whatever is passed in."""
    st = [{"name": "GF", "elevation": 0.45, "height": 3.0, "slab_thickness": 0.15}]
    ext = [{"id": "S", "storey": "GF", "start": [0, 0], "end": [W, 0], "type": "ext"},
           {"id": "E", "storey": "GF", "start": [W, 0], "end": [W, D], "type": "ext"},
           {"id": "N", "storey": "GF", "start": [W, D], "end": [0, D], "type": "ext"},
           {"id": "W", "storey": "GF", "start": [0, D], "end": [0, 0], "type": "ext"}]
    return {"kind": "building", "footprint": [[0, 0], [W, 0], [W, D], [0, D]], "storeys": st,
            "walls": ext + [dict(w, storey="GF") for w in walls], "openings": list(openings), "rooms": list(rooms),
            "stairs": [], "roof": {"type": "flat", "parapet_height": 1.0}}


def ok(spec, op):
    r = edits.apply(spec, op)
    assert r["ok"], r.get("error")
    return r


def refused(spec, op, code):
    before = edits.stable_dump(spec)
    r = edits.apply(spec, op)
    assert not r["ok"], r.get("description")
    assert r["refusal"]["code"] == code, r["refusal"]
    assert r["error"] and r["refusal"]["msg"] == r["error"]
    assert edits.stable_dump(spec) == before
    return r


def wall(spec, wid):
    return next(w for w in spec["walls"] if w["id"] == wid)


def opening(spec, oid):
    return spec["openings"][rules.opening_ids(spec).index(oid)]


def world(spec, oid):
    """Centre of an opening in plan."""
    o = opening(spec, oid)
    return rules.opening_centre(wall(spec, o["wall"]), o)


def blocking(spec):
    return [i for i in rules.validate(spec) if edits._blocking(i)]


# ---------------------------------------------------------------- the description of the operations
def test_schema_is_complete_and_every_example_applies():
    sc = edits.schema()
    assert [o["name"] for o in sc["operations"]] == list(edits.HANDLERS)
    assert len(sc["json_schema"]["oneOf"]) == len(sc["operations"])
    json.dumps(sc)
    spec = house()
    for o in sc["operations"]:
        assert o["summary"] and o["example"]["op"] == o["name"]
        for f in o["fields"]:
            assert f["type"] in sc["types"] and f["doc"]
            if f["type"] == "length":
                assert f["unit"] == "m" and f["min"] < f["max"]
        assert edits.check_op(o["example"]) == o["example"]
        assert edits.apply(spec, o["example"])["ok"], o["name"]
    assert set(sc["refusal_codes"]) >= {"op", "kind", "opening_fit", "stair_cut", "rules"}


@pytest.mark.parametrize("op", [
    None, [], {"op": "explode"}, {"op": "move_wall", "wall": "GF_S"},
    {"op": "move_wall", "wall": "GF_S", "distance": "0.3"}, {"op": "move_wall", "wall": "GF_S", "distance": True},
    {"op": "move_wall", "wall": "GF_S", "distance": 0.0004}, {"op": "move_wall", "wall": "GF_S", "distance": 25},
    {"op": "move_wall", "wall": "GF_S", "distance": float("nan")}, {"op": "move_wall", "wall": "", "distance": 1},
    {"op": "move_wall", "wall": "GF_S", "distance": 1, "storey": "GF"},
    {"op": "add_opening", "wall": "GF_S", "offset": 1, "width": 1, "height": 1, "sill": 1, "fill": "hatch"},
    {"op": "add_opening", "wall": "GF_S", "offset": 1, "width": 1, "height": 1, "sill": 1, "fill": "door", "main": "yes"},
    {"op": "resize_opening", "opening": "GF_S.o1"},
])
def test_malformed_operations_are_refused(op):
    refused(house(), op, "op")


def test_lengths_are_rounded_to_a_millimetre():
    r = ok(house(), {"op": "move_wall", "wall": "GF_E", "distance": 0.30049})
    assert r["op"]["distance"] == 0.3
    assert wall(r["spec"], "GF_E")["start"] == [10.3, 0.0]


def test_bridges_and_broken_specs_are_refused():
    refused(generate.generate("bridge", {}), {"op": "remove_opening", "opening": "x.o1"}, "kind")
    bad = house()
    bad["storeys"][0]["height"] = "three"
    refused(bad, {"op": "remove_opening", "opening": "GF_S.o1"}, "spec")
    dup = house()
    dup["openings"][1]["id"] = "GF_S.o1"
    assert "opening_id" in {i["code"] for i in rules.validate(dup) if i["level"] == "error"}
    refused(dup, {"op": "remove_opening", "opening": "GF_S.o1"}, "spec")


# ---------------------------------------------------------------- opening ids
def test_opening_ids_old_specs_and_stability():
    spec = house()
    ids = rules.opening_ids(spec)
    assert len(set(ids)) == len(ids) and ids[0] == "GF_S.o1" and "id" not in spec["openings"][0]
    assert rules.validate(spec) == []
    r = ok(spec, {"op": "remove_opening", "opening": "GF_S.o2"})
    after = rules.opening_ids(r["spec"])
    assert "GF_S.o2" not in after and "GF_S.o3" in after and "GF_S.o4" in after   # the others keep their ids
    assert all("id" in o for o in r["spec"]["openings"])
    assert any("stable id" in n for n in r["notes"])
    r2 = ok(r["spec"], {"op": "add_opening", "wall": "GF_S", "offset": 0.1, "width": 0.3, "height": 0.3, "sill": 2.2, "fill": "vent"})
    assert r2["changed"] == ["GF_S.o5"]                                               # a free number, never a reused one
    assert not any("stable id" in n for n in r2["notes"])
    named = copy.deepcopy(spec)
    named["openings"][0]["id"] = "front-door"
    assert rules.opening_ids(named)[0] == "front-door" and rules.validate(named) == []


# ---------------------------------------------------------------- move_wall
def test_move_exterior_wall_moves_the_whole_face():
    spec = house()
    r = ok(spec, {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    s = r["spec"]
    assert r["description"] == "Moved wall GF_E 0.30 m outward. The same face moved on every storey: F1_E."
    assert s["footprint"][1] == [10.3, 0.0] and s["footprint"][2] == [10.3, 9.5]
    for st in ("GF", "F1"):
        assert wall(s, st + "_E")["start"] == [10.3, 0.0] and wall(s, st + "_E")["end"] == [10.3, 9.5]
        assert wall(s, st + "_S")["end"] == [10.3, 0.0] and wall(s, st + "_N")["start"] == [10.3, 9.5]
        assert wall(s, st + "_mid")["end"] == [10.3, wall(spec, st + "_mid")["end"][1]]
    assert not any(i["code"] == "wall_loop" for i in rules.validate(s))
    for o0, o1 in zip(spec["openings"], s["openings"]):
        if o0["wall"].endswith("_E"):
            assert o1["offset"] == o0["offset"]                                       # openings on the moved wall keep their offset
    for oid in ("GF_N.o1", "GF_N.o2", "GF_S.o4"):
        a, b = world(spec, oid), world(s, oid)
        assert math.dist(a, b) < 1e-6, oid                                            # openings on stretched walls stay put
    assert opening(s, "GF_N.o1")["offset"] == pytest.approx(opening(spec, "GF_N.o1")["offset"] + 0.3)
    bed = next(x for x in s["rooms"] if x["name"] == "Bedroom 1")
    assert [10.3, 0.0] in bed["polygon"]
    assert s["acceptance"]["footprint"] == [10.53, 9.73]
    assert set(r["changed"]) >= {"GF_E", "F1_E", "GF_S", "F1_N", "footprint", "room:GF:Bedroom 1", "GF_N.o1"}
    q0, q1 = quantities.quantities(spec)["floors"][0], quantities.quantities(s)["floors"][0]
    assert q1["built_up_m2"] == pytest.approx(q0["built_up_m2"] + 0.3 * 9.73, abs=0.01)
    assert edits.apply(spec, {"op": "move_wall", "wall": "GF_E", "distance": -0.3})["spec"]["footprint"][1] == [9.7, 0.0]


def test_move_interior_wall_stretches_the_walls_that_meet_it():
    spec = house()
    r = ok(spec, {"op": "move_wall", "wall": "GF_mid", "distance": 0.2})
    s = r["spec"]
    ys = wall(spec, "GF_mid")["start"][1]
    assert r["description"] == "Moved wall GF_mid 0.20 m towards the back."
    assert wall(s, "GF_mid")["start"] == [0, pytest.approx(ys + 0.2)]
    assert wall(s, "GF_front")["end"][1] == pytest.approx(ys + 0.2)                   # ends on mid: stretched
    assert wall(s, "GF_back1")["start"][1] == pytest.approx(ys + 0.2)                 # starts on mid: shortened
    assert wall(s, "F1_mid") == wall(spec, "F1_mid")                                  # other storeys untouched
    assert wall(s, "GF_E") == wall(spec, "GF_E")
    assert world(s, "GF_front.o1") == pytest.approx(world(spec, "GF_front.o1"))
    kitchen = next(x for x in s["rooms"] if x["storey"] == "GF" and x["name"] == "Kitchen")
    assert kitchen["polygon"][0][1] == pytest.approx(ys + 0.2)
    assert s["footprint"] == spec["footprint"]
    assert not blocking(s)


def test_move_wall_refusals():
    spec = house()
    refused(spec, {"op": "move_wall", "wall": "nope", "distance": 0.2}, "wall_missing")
    r = refused(spec, {"op": "move_wall", "wall": "F1_mid", "distance": 0.3}, "opening_fit")       # study door on back1 runs off
    assert r["refusal"]["element"] == "F1_back1.o1"
    refused(spec, {"op": "move_wall", "wall": "GF_back1", "distance": 0.2}, "stair_cut")
    refused(spec, {"op": "move_wall", "wall": "GF_N", "distance": -0.5}, "stair_cut")
    # a short interior wall between the front wall and a cross wall would turn round
    s = box(walls=[{"id": "X", "start": [0, 1], "end": [10, 1], "type": "int"},
                   {"id": "P", "start": [5, 0], "end": [5, 1], "type": "int"}])
    refused(s, {"op": "move_wall", "wall": "X", "distance": -0.8}, "wall_too_short")
    # two interior walls in one straight line
    s = box(walls=[{"id": "A", "start": [0, 4], "end": [5, 4], "type": "int"},
                   {"id": "B", "start": [5, 4], "end": [10, 4], "type": "int"}])
    refused(s, {"op": "move_wall", "wall": "A", "distance": 0.5}, "collinear_wall")
    # a room outline that runs on past the wall's end
    s = box(walls=[{"id": "A", "start": [0, 4], "end": [5, 4], "type": "int"}],
            rooms=[{"storey": "GF", "name": "Hall", "usage": "habitable", "polygon": [[0, 0], [10, 0], [10, 4], [0, 4]]}])
    refused(s, {"op": "move_wall", "wall": "A", "distance": 0.5}, "outline_straight")
    # a wall that ends on another interior wall near its end
    s = box(walls=[{"id": "A", "start": [0, 4], "end": [5, 4], "type": "int"},
                   {"id": "B", "start": [3, 4], "end": [3, 8], "type": "int"}])
    refused(s, {"op": "move_wall", "wall": "B", "distance": 2.5}, "wall_detached")
    # two walls meet the moved wall at one point at different angles
    s = box(walls=[{"id": "P", "start": [5, 0], "end": [5, 4], "type": "int"},
                   {"id": "Q", "start": [5, 0], "end": [7, 3], "type": "int"}])
    refused(s, {"op": "move_wall", "wall": "S", "distance": 0.5}, "corner_angle")
    # an exterior wall off the footprint
    s = box(walls=[{"id": "Z", "start": [2, 2], "end": [4, 2], "type": "ext"}])
    refused(s, {"op": "move_wall", "wall": "Z", "distance": 0.5}, "wall_not_on_footprint")


def test_move_wall_on_a_plot_is_accepted_with_the_setback_finding():
    spec = house(**generate.TEMPLATES[2]["params"])
    r = ok(spec, {"op": "move_wall", "wall": "GF_W", "distance": 0.5})
    found = [i for i in r["new_issues"] if i["code"] == "setback_left"]
    assert found and found[0]["level"] == "error" and "crosses the left setback" in found[0]["msg"]
    assert found[0] in r["issues"]


def test_move_wall_on_the_l_shape():
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        spec = json.load(f)
    r = ok(spec, {"op": "move_wall", "wall": "GF_e2", "distance": 0.4})
    s = r["spec"]
    assert s["footprint"][1] == [10.4, 0.0] and s["footprint"][2] == [10.4, 5.0]
    assert wall(s, "F1_e3")["start"] == [10.4, 5.0] and wall(s, "F1_e3")["end"] == [5, 5]
    assert not blocking(s)
    # the inner edge of the L runs on into interior wall GF_p2, so it cannot move alone
    refused(spec, {"op": "move_wall", "wall": "GF_e3", "distance": 0.4}, "collinear_wall")
    refused(spec, {"op": "move_wall", "wall": "GF_e4", "distance": -0.5}, "collinear_wall")
    r = ok(spec, {"op": "move_wall", "wall": "GF_e5", "distance": 0.5})
    assert r["spec"]["footprint"][4] == [5.0, 9.5] and r["spec"]["footprint"][5] == [0.0, 9.5]
    assert wall(r["spec"], "F1_e4")["end"] == [5.0, 9.5]


# ---------------------------------------------------------------- openings
def test_add_opening():
    spec = house(floors=1)
    r = ok(spec, {"op": "add_opening", "wall": "GF_E", "offset": 0.2, "width": 0.6, "height": 0.6, "sill": 1.5, "fill": "vent"})
    s = r["spec"]
    oid = r["changed"][0]
    assert opening(s, oid) == {"id": oid, "wall": "GF_E", "offset": 0.2, "sill": 1.5, "width": 0.6, "height": 0.6, "fill": {"type": "vent"}}
    assert s["acceptance"]["window_count"] == spec["acceptance"]["window_count"] + 1
    dv = quantities.quantities(spec)["check"]["walls_m3"] - quantities.quantities(s)["check"]["walls_m3"]
    assert dv == pytest.approx(0.6 * 0.6 * 0.23, abs=2e-3)
    r = ok(spec, {"op": "add_opening", "wall": "GF_back2", "offset": 0.1, "width": 0.8, "height": 2.1, "sill": 0, "fill": "door"})
    assert r["spec"]["acceptance"]["door_count"] == spec["acceptance"]["door_count"] + 1
    assert r["description"].startswith("Added a door 0.80 x 2.10 m on wall GF_back2")


def test_add_opening_refusals():
    spec = house(floors=1)
    base = {"op": "add_opening", "wall": "GF_E", "offset": 0.2, "width": 0.6, "height": 0.6, "sill": 1.5, "fill": "window"}
    refused(spec, dict(base, wall="nope"), "wall_missing")
    refused(spec, dict(base, offset=0.0), "opening_fit")
    refused(spec, dict(base, offset=9.0), "opening_fit")
    refused(spec, dict(base, sill=2.3), "opening_height")
    refused(spec, dict(base, offset=1.0), "opening_overlap")
    refused(spec, dict(base, fill="door"), "door_sill")
    refused(spec, dict(base, main=True), "main_not_door")


def test_move_resize_remove_opening():
    spec = house()
    r = ok(spec, {"op": "move_opening", "opening": "GF_S.o2", "offset": 0.3})
    assert opening(r["spec"], "GF_S.o2")["offset"] == 0.3
    assert r["description"] == "Moved opening GF_S.o2 to 0.30 m from the start of wall GF_S (was 0.50 m)."
    refused(spec, {"op": "move_opening", "opening": "GF_S.o2", "offset": opening(spec, "GF_S.o2")["offset"]}, "no_change")
    refused(spec, {"op": "move_opening", "opening": "GF_S.o2", "offset": 0.0}, "opening_fit")
    refused(spec, {"op": "move_opening", "opening": "GF_S.o2", "offset": opening(spec, "GF_S.o1")["offset"]}, "opening_overlap")
    refused(spec, {"op": "move_opening", "opening": "GF_S.o99", "offset": 1.0}, "opening_missing")
    r = ok(spec, {"op": "resize_opening", "opening": "GF_S.o3", "width": 1.0, "height": 1.0})
    o = opening(r["spec"], "GF_S.o3")
    assert (o["width"], o["height"], o["offset"]) == (1.0, 1.0, opening(spec, "GF_S.o3")["offset"])
    refused(spec, {"op": "resize_opening", "opening": "GF_S.o1", "sill": 0.3}, "door_sill")
    refused(spec, {"op": "resize_opening", "opening": "GF_S.o3", "height": 2.5}, "opening_height")
    refused(spec, {"op": "resize_opening", "opening": "GF_S.o3", "width": opening(spec, "GF_S.o3")["width"]}, "no_change")
    r = ok(spec, {"op": "remove_opening", "opening": "GF_S.o1"})
    assert len(r["spec"]["openings"]) == len(spec["openings"]) - 1
    assert r["spec"]["acceptance"]["door_count"] == spec["acceptance"]["door_count"] - 1
    refused(spec, {"op": "remove_opening", "opening": "GF_S.o99"}, "opening_missing")


def test_removing_windows_brings_back_the_window_finding():
    spec = house(floors=1)
    s = ok(spec, {"op": "remove_opening", "opening": "GF_N.o2"})["spec"]
    r = ok(s, {"op": "remove_opening", "opening": "GF_W.o1"})
    found = [i for i in r["new_issues"] if i["code"] == "window_area"]
    assert found and found[0]["level"] == "warn" and found[0]["where"].startswith("Kitchen")


# ---------------------------------------------------------------- storeys and walls
def test_set_storey_height_moves_the_storeys_above():
    spec = house(floors=3)
    r = ok(spec, {"op": "set_storey_height", "storey": "F1", "height": 3.25})
    st = r["spec"]["storeys"]
    assert st[0] == spec["storeys"][0]
    assert st[1]["height"] == 3.25 and st[2]["elevation"] == pytest.approx(spec["storeys"][2]["elevation"] + 0.25)
    assert r["changed"] == ["F1", "F2"]
    assert not any(i["code"] in ("storey_order", "storey_gap") for i in r["issues"])
    r = ok(spec, {"op": "set_storey_height", "storey": "GF", "height": 4.0})
    assert any(i["code"].startswith("stair_") for i in r["new_issues"])          # the stair is checked again
    refused(spec, {"op": "set_storey_height", "storey": "GF", "height": 2.2}, "opening_height")
    refused(spec, {"op": "set_storey_height", "storey": "F9", "height": 3.2}, "storey_missing")
    refused(spec, {"op": "set_storey_height", "storey": "GF", "height": 3.0}, "no_change")
    r = ok(spec, {"op": "set_storey_height", "storey": "F2", "height": 2.8})
    assert any(i["code"] == "storey_height" and i["level"] == "warn" for i in r["new_issues"])


def test_set_wall_thickness():
    spec = house(floors=1)
    r = ok(spec, {"op": "set_wall_thickness", "wall": "GF_mid", "thickness": 0.23})
    assert wall(r["spec"], "GF_mid")["thickness"] == 0.23
    refused(spec, {"op": "set_wall_thickness", "wall": "GF_S", "thickness": 0.3}, "ext_thickness")
    refused(spec, {"op": "set_wall_thickness", "wall": "GF_mid", "thickness": 0.115}, "no_change")


# ---------------------------------------------------------------- every operation, many designs
def test_random_edits_never_leave_a_broken_spec():
    rnd = random.Random(5)
    counts = {"ok": 0, "refused": 0}
    designs = []
    while len(designs) < 12:
        s = random_building(rnd)
        if not rules.errors(s):
            designs.append(s)
    for spec in designs:
        walls = [w["id"] for w in spec["walls"]]
        ids = rules.opening_ids(spec)
        for _ in range(25):
            k = rnd.choice(list(edits.HANDLERS))
            op = {"move_wall": lambda: {"wall": rnd.choice(walls), "distance": rnd.choice([-0.6, -0.2, 0.15, 0.4, 1.0])},
                  "add_opening": lambda: {"wall": rnd.choice(walls), "offset": rnd.uniform(0, 4), "width": 0.6, "height": 1.0,
                                          "sill": 0.9, "fill": "window"},
                  "move_opening": lambda: {"opening": rnd.choice(ids), "offset": rnd.uniform(0, 5)},
                  "resize_opening": lambda: {"opening": rnd.choice(ids), "width": rnd.uniform(0.5, 2)},
                  "remove_opening": lambda: {"opening": rnd.choice(ids)},
                  "set_storey_height": lambda: {"storey": rnd.choice(spec["storeys"])["name"], "height": rnd.uniform(2.6, 3.6)},
                  "set_wall_thickness": lambda: {"wall": rnd.choice(walls), "thickness": rnd.choice([0.1, 0.15, 0.2])},
                  "set_colour": lambda: {"part": rnd.choice(look.PART_NAMES), "colour": rnd.choice([None, "#2F5545", "#E6E9E4"])},
                  "set_wall_colour": lambda: {"wall": rnd.choice(walls), "colour": rnd.choice([None, "#2F5545"]),
                                              "all_storeys": rnd.choice([True, False])},
                  "apply_palette": lambda: {"palette": rnd.choice(look.PALETTES)["id"]},
                  "set_sunshades": lambda: {"on": rnd.choice([True, False]), "depth": rnd.choice([0.3, 0.5, 0.9])},
                  "set_parapet": lambda: {"height": rnd.choice([0, 0.9, 1.0, 1.2])},
                  "set_bands": lambda: {"on": rnd.choice([True, False]), "height": rnd.choice([0.15, 0.3])},
                  "set_canopy": lambda: {"on": rnd.choice([True, False]), "depth": rnd.choice([0.9, 1.2, 2.0])},
                  "set_steps": lambda: {"tread": rnd.choice([0.28, 0.3, 0.35])}}[k]()
            op["op"] = k
            before = edits.stable_dump(spec)
            r = edits.apply(spec, op)
            assert edits.stable_dump(spec) == before
            if r["ok"]:
                counts["ok"] += 1
                assert not blocking(r["spec"]), (op, blocking(r["spec"]))
                v = solids.volumes(solids.solids(r["spec"]))
                q = quantities.quantities(r["spec"])["check"]
                assert abs(v["wall"] - q["walls_m3"]) <= 0.01 * q["walls_m3"]
                assert abs(v["slab"] - q["slabs_m3"]) <= 0.01 * q["slabs_m3"]
                if "bands_m3" in q:
                    assert abs(v["band"] - q["bands_m3"]) <= 0.0005 + 1e-9      # the quantities keep 3 decimals
            else:
                counts["refused"] += 1
                assert r["refusal"]["code"] in edits.REFUSALS
    assert counts["ok"] > 50 and counts["refused"] > 10, counts


# ---------------------------------------------------------------- edit log
def test_undo_and_redo_restore_exactly():
    spec = house()
    log = edits.new_log()
    states = [spec]
    for op in ({"op": "move_wall", "wall": "GF_E", "distance": 0.3}, {"op": "move_wall", "wall": "GF_mid", "distance": -0.25},
               {"op": "set_storey_height", "storey": "GF", "height": 3.1}, {"op": "remove_opening", "opening": "GF_S.o2"}):
        log, r = edits.log_apply(log, states[-1], op)
        assert r["ok"], r.get("error")
        states.append(r["spec"])
    log = json.loads(json.dumps(log))                     # the log survives being stored as a file
    cur = states[-1]
    for k in range(len(states) - 1, 0, -1):
        u = edits.undo(log, cur)
        assert u["ok"] and u["description"].startswith("Undid: ")
        log, cur = u["log"], u["spec"]
        assert edits.stable_dump(cur) == edits.stable_dump(states[k - 1])
    assert not edits.undo(log, cur)["ok"]
    for k in range(1, len(states)):
        rd = edits.redo(log, cur)
        assert rd["ok"]
        log, cur = rd["log"], rd["spec"]
        assert edits.stable_dump(cur) == edits.stable_dump(states[k])
    assert not edits.redo(log, cur)["ok"]
    view = edits.log_view(log)
    assert view["position"] == 4 and view["can_undo"] and not view["can_redo"]
    assert "before" not in view["entries"][0] and view["entries"][0]["description"].startswith("Moved wall GF_E")


def test_a_new_edit_drops_the_redo_tail_and_refusals_do_not_log():
    spec = house()
    log, r1 = edits.log_apply(edits.new_log(), spec, {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    log, r2 = edits.log_apply(log, r1["spec"], {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    u = edits.undo(log, r2["spec"])
    log, cur = u["log"], u["spec"]
    log2, bad = edits.log_apply(log, cur, {"op": "move_wall", "wall": "nope", "distance": 0.3})
    assert not bad["ok"] and log2 == log
    log, r3 = edits.log_apply(log, cur, {"op": "remove_opening", "opening": "GF_S.o1"})
    v = edits.log_view(log)
    assert len(v["entries"]) == 2 and not v["can_redo"]


def test_changes_outside_the_log_become_a_replace_entry():
    spec = house()
    log, r = edits.log_apply(edits.new_log(), spec, {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    outside = copy.deepcopy(r["spec"])
    outside["name"] = "Changed by hand"
    assert not edits.undo(log, outside)["ok"]
    log = edits.sync(log, outside)
    assert edits.log_view(log)["entries"][-1]["kind"] == "replace"
    u = edits.undo(log, outside)
    assert edits.stable_dump(u["spec"]) == edits.stable_dump(r["spec"])
    u = edits.undo(u["log"], u["spec"])
    assert edits.stable_dump(u["spec"]) == edits.stable_dump(spec)


def test_descriptions_in_feet_and_inches_and_plain_directions():
    s = generate.generate("building", {})
    r = edits.apply(s, {"op": "move_wall", "wall": "GF_E", "distance": 0.3048}, units="ft")
    assert r["description"].startswith("Moved wall GF_E 1' 0\" outward.")
    r = edits.apply(s, {"op": "set_bands", "on": True}, units="ft")
    assert r["description"] == "Floor bands on at 1 upper floor, 1' 0\" high and 0' 3\" proud of the wall."
    ids = edits.rules.opening_ids(s)
    r = edits.apply(s, {"op": "add_opening", "wall": "GF_W", "offset": 0.1524, "width": 0.3048, "height": 0.3048, "sill": 1.8, "fill": "vent"}, units="ft")
    assert " 1' 0\" x 1' 0\" on wall GF_W, 0' 6\" from its start" in r["description"]
    r = edits.apply(s, {"op": "set_storey_height", "storey": "GF", "height": 30}, units="ft")
    assert not r["ok"]
    mid = next(w for w in s["walls"] if w["id"] == "GF_mid")
    assert mid["start"][1] == mid["end"][1]                   # runs side to side, so it moves to the front or the back
    assert edits.apply(s, {"op": "move_wall", "wall": "GF_mid", "distance": -0.2})["description"].startswith("Moved wall GF_mid 0.20 m towards the front.")
    assert "towards the back" in edits.apply(s, {"op": "move_wall", "wall": "GF_mid", "distance": 0.2}, units="ft")["description"]
    for w in s["walls"]:
        if w.get("type") != "ext" and w["start"][0] == w["end"][0]:
            r = edits.apply(s, {"op": "move_wall", "wall": w["id"], "distance": 0.1})
            if r["ok"]:
                assert " to the right." in r["description"] and "+x" not in r["description"]
                break
    else:
        raise AssertionError("no front to back interior wall that can move")
    # the metres default is unchanged, and the unit does not leak into the next call
    assert edits.apply(s, {"op": "move_wall", "wall": "GF_E", "distance": 0.3})["description"].startswith("Moved wall GF_E 0.30 m outward.")
