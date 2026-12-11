"""The look of a building (shared/look.py): colours for each part, feature walls, ready palettes and the
elevation kit, through the rules, the edit operations, the solids and the quantities."""
import copy
import json
import os

import pytest

from shared import edits, generate, look, quantities, rules, solids

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_KINDS = {"wall", "slab", "plinth", "parapet", "coping", "stair", "roof", "context"}


def house(**kw):
    return generate.generate("building", kw)


def l_shape():
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        return json.load(f)


def ok(spec, op):
    r = edits.apply(spec, op)
    assert r["ok"], r.get("error")
    return r


def refused(spec, op, code):
    before = edits.stable_dump(spec)
    r = edits.apply(spec, op)
    assert not r["ok"], r.get("description")
    assert r["refusal"]["code"] == code, r["refusal"]
    assert r["error"] and edits.stable_dump(spec) == before
    return r


def undo_is_exact(spec, op):
    """Apply through the log, undo, and get the same JSON back; redo gives the edited spec back."""
    log, r = edits.log_apply(edits.new_log(), spec, op)
    assert r["ok"], r.get("error")
    u = edits.undo(log, r["spec"])
    assert u["ok"] and edits.stable_dump(u["spec"]) == edits.stable_dump(spec)
    rd = edits.redo(u["log"], u["spec"])
    assert edits.stable_dump(rd["spec"]) == edits.stable_dump(r["spec"])
    return r


def wall(spec, wid):
    return next(w for w in spec["walls"] if w["id"] == wid)


def old_geometry(spec):
    return [{k: v for k, v in s.items() if k not in ("part", "colour")} for s in solids.solids(spec) if s["kind"] in OLD_KINDS]


# ---------------------------------------------------------------- the data
def test_parts_and_defaults():
    s = {"kind": "building"}
    c = look.colours(s)
    assert c["wall"] == "#E6E9E4" and c["accent"] == "#4F6D7A"
    for p in look.PARTS:
        assert look.is_colour(c[p["name"]]) and p["label"] and p["doc"]
        assert (p["default"] is None) != (p["follows"] is None), p["name"]
    assert c["parapet"] == c["wall"] and c["sunshade"] == c["accent"] and c["door_frame"] == c["frame"]
    s = {"kind": "building", "finish": {"wall": "#aabbcc", "accent": "#112233", "colours": {"frame": "#445566"}}}
    c = look.colours(s)
    assert c["wall"] == "#AABBCC" and c["parapet"] == "#AABBCC" and c["coping"] == "#112233" and c["door_frame"] == "#445566"


def test_eight_palettes_each_described_and_complete():
    assert len(look.PALETTES) == 8 and len(look.PALETTE) == 8
    names = set()
    for p in look.PALETTES:
        assert p["name"] not in names and p["description"].endswith(".")
        names.add(p["name"])
        assert set(p["colours"]) == {"wall", "accent", "frame", "door", "steps", "roof"}
        assert all(look.is_colour(v) and v == v.upper() for v in p["colours"].values())
    std = look.PALETTE["standard"]["colours"]
    assert all(look.colours({})[k] == v for k, v in std.items())          # the first palette is the starting colours


# ---------------------------------------------------------------- rules
@pytest.mark.parametrize("finish,code", [
    ({"wall": "red"}, "colour"), ({"accent": "#12345"}, "colour"), ({"wall": "E6E9E4"}, "colour"), ({"wall": 0xE6E9E4}, "colour"),
    ({"colours": {"door": "#12345G"}}, "colour"), ({"colours": {"chimney": "#123456"}}, "finish"), ({"colours": {"wall": "#123456"}}, "finish"),
    ({"colours": ["#123456"]}, "finish"), ({"sunshades": "yes"}, "finish"), ({"sunshade_depth": 3}, "finish"),
    ({"bands": {"on": True, "height": 2}}, "finish"), ({"bands": {"on": 1}}, "finish"), ({"bands": True}, "finish"),
    ({"canopy": {"depth": 0.1}}, "finish"), ({"canopy": {"side_overhang": -1}}, "finish"),
    ({"steps": {"tread": 0.1}}, "finish"), ({"steps": {"side_overhang": "wide"}}, "finish"), ("grey", "finish"),
])
def test_rules_refuse_bad_look_values(finish, code):
    s = house()
    s["finish"] = finish if not isinstance(finish, dict) else dict(s["finish"], **finish)
    errs = [i for i in rules.validate(s) if i["level"] == "error"]
    assert errs and code in {e["code"] for e in errs}, errs
    assert all("\u2014" not in e["msg"] for e in errs)          # no long dashes in messages


def test_rules_accept_a_full_look_and_bad_wall_colours_are_named():
    s = house()
    s["finish"].update({"colours": {"door": "#2b4237", "band": "#2F5545"}, "sunshade_depth": 0.7,
                        "bands": {"on": True, "height": 0.3, "projection": 0.1}, "canopy": {"on": False, "depth": 2.0, "side_overhang": 0.2},
                        "steps": {"tread": 0.35, "side_overhang": 0.6}})
    wall(s, "GF_S")["colour"] = "#4A6B5A"
    assert rules.validate(s) == []
    wall(s, "GF_S")["colour"] = "teal"
    errs = [i for i in rules.validate(s) if i["level"] == "error"]
    assert errs[0]["code"] == "colour" and errs[0]["where"] == "GF_S" and "#RRGGBB" in errs[0]["msg"]


def test_old_specs_check_exactly_as_before():
    for t in generate.TEMPLATES:
        assert rules.validate(generate.generate(t["kind"], t["params"])) == []
    assert rules.validate(l_shape()) == []


# ---------------------------------------------------------------- operations: colours
def test_set_colour():
    s = house()
    r = undo_is_exact(s, {"op": "set_colour", "part": "accent", "colour": "#2f5545"})
    assert r["spec"]["finish"]["accent"] == "#2F5545" and r["spec"]["params"]["accent_color"] == "#2F5545"
    assert r["changed"] == ["colour:accent"] and not r["spec"].get("custom")
    assert r["description"] == "Set the colour of the trim to #2F5545 (was #4F6D7A)."
    r = undo_is_exact(s, {"op": "set_colour", "part": "sunshade", "colour": "#112233"})
    assert r["spec"]["finish"]["colours"] == {"sunshade": "#112233"}
    r2 = ok(r["spec"], {"op": "set_colour", "part": "sunshade", "colour": None})
    assert "colours" not in r2["spec"]["finish"] and "follow the trim again" in r2["description"]
    r = ok(s, {"op": "set_colour", "part": "wall", "colour": "#DDE3E8"})
    assert r["spec"]["params"]["wall_color"] == "#DDE3E8" and any("Wall colour" in n for n in r["notes"])
    refused(s, {"op": "set_colour", "part": "accent", "colour": "#4f6d7a"}, "no_change")
    refused(s, {"op": "set_colour", "part": "sill", "colour": None}, "no_change")
    refused(s, {"op": "set_colour", "part": "wall", "colour": None}, "no_change")          # it is already the default colour
    for bad in ({"op": "set_colour", "part": "chimney", "colour": "#123456"}, {"op": "set_colour", "part": "wall", "colour": "red"},
                {"op": "set_colour", "part": "wall"}, {"op": "set_colour", "part": "wall", "colour": "#123456", "storey": "GF"},
                {"op": "set_colour", "part": "glass", "colour": "#123456"}):
        refused(s, bad, "op")


def test_set_colour_keeps_a_custom_flag_and_does_not_add_one():
    s = house()
    s["custom"] = True
    assert ok(s, {"op": "set_colour", "part": "door", "colour": "#2B4237"})["spec"]["custom"] is True
    s = l_shape()                                               # no params: nothing to keep in step
    r = ok(s, {"op": "set_colour", "part": "wall", "colour": "#DDE3E8"})
    assert "params" not in r["spec"] and not any("Design tab" in n for n in r["notes"])


def test_set_wall_colour():
    s = house()
    r = undo_is_exact(s, {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4a6b5a"})
    assert wall(r["spec"], "GF_S")["colour"] == "#4A6B5A" and "colour" not in wall(r["spec"], "F1_S") and r["changed"] == ["GF_S"]
    r = undo_is_exact(s, {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True})
    assert r["changed"] == ["GF_S", "F1_S"] and "F1_S" in r["description"]
    r2 = undo_is_exact(r["spec"], {"op": "set_wall_colour", "wall": "F1_S", "colour": None})
    assert "colour" not in wall(r2["spec"], "F1_S") and wall(r2["spec"], "GF_S")["colour"] == "#4A6B5A"
    refused(r["spec"], {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True}, "no_change")
    refused(s, {"op": "set_wall_colour", "wall": "GF_S", "colour": None}, "no_change")
    refused(s, {"op": "set_wall_colour", "wall": "GF_mid", "colour": "#4A6B5A"}, "wall_interior")
    refused(s, {"op": "set_wall_colour", "wall": "GF_nope", "colour": "#4A6B5A"}, "wall_missing")
    refused(s, {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": "yes"}, "op")


def test_set_wall_colour_on_every_storey_of_an_l_shape_face():
    s = l_shape()
    ext = [w for w in s["walls"] if w.get("type") == "ext" and w["storey"] == s["storeys"][0]["name"]]
    r = ok(s, {"op": "set_wall_colour", "wall": ext[0]["id"], "colour": "#4A6B5A", "all_storeys": True})
    assert len(r["changed"]) == len(s["storeys"])


def test_a_feature_wall_off_the_footprint_cannot_take_every_storey():
    s = house(floors=1)
    s["walls"] = [w for w in s["walls"] if w["id"] != "GF_S"] + [
        {"id": "GF_S1", "storey": "GF", "start": [0, 0], "end": [5, 0], "type": "ext"},
        {"id": "GF_S2", "storey": "GF", "start": [5, 0], "end": [10, 0], "type": "ext"}]
    s["openings"] = []
    s["footprint"] = [[0, 0], [10, 0], [10, 9.5], [0, 9.5]]
    ok(s, {"op": "set_wall_colour", "wall": "GF_S1", "colour": "#4A6B5A", "all_storeys": True})        # on the edge: fine
    t = copy.deepcopy(s)
    t["footprint"] = [[0, -0.5], [10, -0.5], [10, 9.5], [0, 9.5]]
    r = edits.apply(t, {"op": "set_wall_colour", "wall": "GF_S1", "colour": "#4A6B5A", "all_storeys": True})
    assert not r["ok"] and r["refusal"]["code"] in ("wall_not_on_footprint", "spec")


def test_apply_palette():
    s = house()
    s = ok(s, {"op": "set_colour", "part": "sunshade", "colour": "#112233"})["spec"]
    s = ok(s, {"op": "set_wall_colour", "wall": "GF_E", "colour": "#556677"})["spec"]
    r = undo_is_exact(s, {"op": "apply_palette", "palette": "green_stone"})
    f = r["spec"]["finish"]
    assert f["wall"] == "#E2DFD6" and f["accent"] == "#2F5545" and "sunshade" not in f["colours"]
    assert wall(r["spec"], "GF_E")["colour"] == "#556677"              # feature walls stay
    assert look.colours(r["spec"])["sunshade"] == "#2F5545"
    assert r["spec"]["params"]["wall_color"] == "#E2DFD6" and r["spec"]["params"]["accent_color"] == "#2F5545"
    assert "Deep green and stone" in r["description"]
    refused(r["spec"], {"op": "apply_palette", "palette": "green_stone"}, "no_change")
    refused(house(), {"op": "apply_palette", "palette": "standard"}, "no_change")
    refused(house(), {"op": "apply_palette", "palette": "pink"}, "op")
    for p in look.PALETTES[1:]:
        assert ok(house(), {"op": "apply_palette", "palette": p["id"]})["ok"]


# ---------------------------------------------------------------- operations: the elevation kit
def test_set_sunshades():
    s = house()
    r = undo_is_exact(s, {"op": "set_sunshades", "on": False})
    assert r["spec"]["finish"]["sunshades"] is False and r["spec"]["params"]["sunshades"] is False
    assert not any(x["kind"] == "sunshade" for x in solids.solids(r["spec"]))
    r = undo_is_exact(s, {"op": "set_sunshades", "on": True, "depth": 0.8})
    sh = [x for x in solids.solids(r["spec"]) if x["kind"] == "sunshade" and x["element"] == "GF_S.o2"][0]
    assert sh["max"][1] - sh["min"][1] == pytest.approx(0.8)
    refused(s, {"op": "set_sunshades", "on": True}, "no_change")
    refused(s, {"op": "set_sunshades", "on": True, "depth": 0.1}, "op")
    refused(s, {"op": "set_sunshades", "on": True, "depth": 1.5}, "op")
    refused(s, {"op": "set_sunshades"}, "op")


def test_set_parapet():
    s = house()
    s["acceptance"]["height"] = 7.45
    r = undo_is_exact(s, {"op": "set_parapet", "height": 1.2})
    assert r["spec"]["roof"]["parapet_height"] == 1.2 and r["spec"]["params"]["parapet"] == 1.2
    assert r["spec"]["acceptance"]["height"] == 7.65 and r["new_issues"] == []
    r = ok(s, {"op": "set_parapet", "height": 0.6})
    assert [i["code"] for i in r["new_issues"]] == ["parapet"]          # a guideline finding, not a refusal
    r = ok(s, {"op": "set_parapet", "height": 0})
    assert not any(x["kind"] in ("parapet", "coping") for x in solids.solids(r["spec"])) and "Removed the parapet" in r["description"]
    refused(s, {"op": "set_parapet", "height": 1.0}, "no_change")
    refused(s, {"op": "set_parapet", "height": 6}, "op")
    refused(house(floors=1, roof="gable"), {"op": "set_parapet", "height": 1.1}, "roof_not_flat")


def test_set_bands_and_their_quantity_line():
    s = house(floors=3)
    assert not any(ln["key"] == "band_vol" for ln in quantities.quantities(s)["lines"])
    r = undo_is_exact(s, {"op": "set_bands", "on": True, "height": 0.25, "projection": 0.1})
    t = r["spec"]
    sl = solids.solids(t)
    bands = [x for x in sl if x["kind"] == "band"]
    assert {x["element"] for x in bands} == {"GF", "F1"}                # named like the slab they wrap
    q = quantities.quantities(t)
    line = next(ln for ln in q["lines"] if ln["key"] == "band_vol")
    assert line["group"] == "Elevation" and "2 levels" in line["label"]
    assert solids.volumes(sl)["band"] == pytest.approx(line["qty"], abs=5e-4) == pytest.approx(q["check"]["bands_m3"], abs=1e-9)
    ring = (10.23 + 2 * 0.1) * (9.73 + 2 * 0.1) - 10.23 * 9.73          # the band is mitred round a rectangle
    assert line["qty"] == pytest.approx(2 * ring * 0.25, abs=5e-4)
    for b in bands:                                                     # centred on the slab edge
        st = next(x for x in t["storeys"] if x["name"] == b["element"])
        assert (b["base"][0][2] + b["base"][0][2] + b["extrude"][2]) / 2 == pytest.approx(st["elevation"] + st["height"] - 0.075)
    off = ok(t, {"op": "set_bands", "on": False})["spec"]
    assert quantities.quantities(off)["lines"] == quantities.quantities(s)["lines"]
    refused(s, {"op": "set_bands", "on": False}, "no_change")
    refused(house(floors=1), {"op": "set_bands", "on": True}, "no_upper_floor")
    refused(s, {"op": "set_bands", "on": True, "height": 1}, "op")
    refused(s, {"op": "set_bands", "on": True, "projection": 0.01}, "op")


def test_set_canopy_and_steps():
    s = house()
    r = undo_is_exact(s, {"op": "set_canopy", "on": True, "depth": 1.8, "side_overhang": 0.8})
    c = [x for x in solids.solids(r["spec"]) if x["kind"] == "canopy"][0]
    assert c["max"][0] - c["min"][0] == pytest.approx(1.0 + 1.6) and c["max"][1] - c["min"][1] == pytest.approx(1.8)
    r = undo_is_exact(s, {"op": "set_canopy", "on": False})
    assert not any(x["kind"] == "canopy" for x in solids.solids(r["spec"]))
    refused(s, {"op": "set_canopy", "on": True}, "no_change")
    refused(s, {"op": "set_canopy", "on": True, "depth": 0.2}, "op")
    r = undo_is_exact(s, {"op": "set_steps", "tread": 0.4, "side_overhang": 0.2})
    st = sorted((x for x in solids.solids(r["spec"]) if x["kind"] == "steps"), key=lambda x: -x["max"][2])
    assert len(st) == 3 and st[0]["max"][1] - st[0]["min"][1] == pytest.approx(0.6) and st[1]["max"][1] - st[1]["min"][1] == pytest.approx(0.4)
    assert st[0]["max"][0] - st[0]["min"][0] == pytest.approx(1.0 + 0.4)
    refused(s, {"op": "set_steps", "tread": 0.3}, "no_change")
    refused(s, {"op": "set_steps"}, "op")
    refused(s, {"op": "set_steps", "tread": 0.2}, "op")
    nodoor = house()
    for o in nodoor["openings"]:
        o["fill"].pop("main", None)
    refused(nodoor, {"op": "set_canopy", "on": False}, "no_main_door")
    refused(nodoor, {"op": "set_steps", "tread": 0.35}, "no_main_door")


def test_kit_defaults_are_the_old_sizes():
    s = house()
    sl = solids.solids(s)
    c = [x for x in sl if x["kind"] == "canopy"][0]
    assert c["max"][1] - c["min"][1] == pytest.approx(1.2) and c["max"][2] - c["min"][2] == pytest.approx(0.1)
    sh = [x for x in sl if x["kind"] == "sunshade"][0]
    assert sh["max"][1] - sh["min"][1] == pytest.approx(0.5) and sh["max"][2] - sh["min"][2] == pytest.approx(0.08)
    assert look.bands(s)["on"] is False and not any(x["kind"] == "band" for x in sl)


# ---------------------------------------------------------------- solids
def test_every_solid_carries_a_part_and_a_resolved_colour():
    s = house()
    s = ok(s, {"op": "apply_palette", "palette": "sea_blue"})["spec"]
    s = ok(s, {"op": "set_wall_colour", "wall": "GF_E", "colour": "#556677"})["spec"]
    s = ok(s, {"op": "set_bands", "on": True})["spec"]
    sl = solids.solids(s)
    names = set(look.PART_NAMES) | set(look.FIXED)
    for x in sl:
        assert x["part"] in names and look.is_colour(x["colour"]), x
    c = look.colours(s)
    for x in sl:
        if x["kind"] == "wall":
            want = "#556677" if x["element"] == "GF_E" else c["wall"]
            assert x["colour"] == want
        elif x["part"] in c:
            assert x["colour"] == c[x["part"]], x
    assert {x["part"] for x in sl} >= {"wall", "slab", "plinth", "parapet", "coping", "band", "sill", "sunshade", "frame", "glass",
                                        "door", "door_frame", "canopy", "steps", "stair", "site"}


def test_a_feature_wall_colours_its_corners_on_its_own_face():
    s = ok(house(), {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True})["spec"]
    sl = solids.solids(s)
    faces = {(x["element"], tuple(x["start_face"]["normal"]), x["start_face"]["colour"]) for x in sl if "start_face" in x}
    # GF_S owns the front left corner: its end shows on the west face, in the wall colour. GF_E owns the front right
    # corner: its end shows on the front face, in the feature colour.
    assert faces == {("GF_S", (-1.0, 0.0, 0.0), "#E6E9E4"), ("GF_E", (0.0, -1.0, 0.0), "#4A6B5A"),
                     ("F1_S", (-1.0, 0.0, 0.0), "#E6E9E4"), ("F1_E", (0.0, -1.0, 0.0), "#4A6B5A")}
    corner = next(x for x in sl if x["element"] == "GF_E" and "start_face" in x)
    assert corner["min"][1] == pytest.approx(-0.115)
    assert not any("start_face" in x for x in solids.solids(house()))


@pytest.mark.parametrize("name", [t["id"] for t in generate.TEMPLATES if t["kind"] == "building"] + ["l-shape"])
def test_the_look_does_not_move_walls_slabs_or_the_frame(name):
    s = l_shape() if name == "l-shape" else generate.generate("building", next(t for t in generate.TEMPLATES if t["id"] == name)["params"])
    base_geom, base_bounds = old_geometry(s), solids.bounds(solids.solids(s))
    base_q = quantities.quantities(s)
    t = s
    for op in ({"op": "apply_palette", "palette": "graphite_mist"}, {"op": "set_sunshades", "on": True, "depth": 1.1},
               {"op": "set_canopy", "on": True, "depth": 2.5, "side_overhang": 1.5}, {"op": "set_steps", "tread": 0.45, "side_overhang": 1.2},
               {"op": "set_bands", "on": True, "height": 0.5, "projection": 0.3}):
        r = edits.apply(t, op)
        if r["ok"]:
            t = r["spec"]
    assert old_geometry(t) == base_geom and solids.bounds(solids.solids(t)) == base_bounds
    q = quantities.quantities(t)
    assert [ln for ln in q["lines"] if ln["key"] != "band_vol"] == base_q["lines"]
    assert q["check"]["walls_m3"] == base_q["check"]["walls_m3"] and q["check"]["slabs_m3"] == base_q["check"]["slabs_m3"]


# ---------------------------------------------------------------- the Design tab and the look
def test_carry_keeps_the_look_on_a_rebuild_from_the_fields():
    s = house()
    for op in ({"op": "apply_palette", "palette": "sand_charcoal"}, {"op": "set_colour", "part": "sill", "colour": "#556677"},
               {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True},
               {"op": "set_bands", "on": True}, {"op": "set_canopy", "on": True, "depth": 1.6}, {"op": "set_sunshades", "on": True, "depth": 0.7},
               {"op": "set_parapet", "height": 1.1}):
        s = ok(s, op)["spec"]
    rebuilt = look.carry(s, generate.generate("building", s["params"]))
    assert look.summary(rebuilt) == look.summary(s)
    for k in ("wall", "accent", "colours", "bands", "canopy", "sunshade_depth", "sunshades"):
        assert rebuilt["finish"][k] == s["finish"][k]
    assert rebuilt["roof"]["parapet_height"] == 1.1
    wider = look.carry(s, generate.generate("building", dict(s["params"], width=12)))
    assert wall(wider, "GF_S")["colour"] == "#4A6B5A" and wall(wider, "F1_S")["colour"] == "#4A6B5A"
    plain = house()
    assert look.carry(plain, generate.generate("building", plain["params"])) == generate.generate("building", plain["params"])


def test_summary_is_plain_json_and_matches_the_spec():
    s = ok(house(), {"op": "set_colour", "part": "door", "colour": "#2B4237"})["spec"]
    m = look.summary(s)
    assert json.loads(json.dumps(m)) == m
    door = next(p for p in m["parts"] if p["name"] == "door")
    assert door["own"] and door["colour"] == "#2B4237"
    assert not next(p for p in m["parts"] if p["name"] == "wall")["own"]          # set, but to the default
    assert m["canopy"]["main_door"] and m["bands"]["upper_floors"] == 1 and m["parapet"] == {"flat": True, "height": 1.0}
    assert not next(p for p in m["parts"] if p["name"] == "roof")["shown"]
    g = look.summary(house(floors=1, roof="gable"))
    assert g["parapet"]["flat"] is False and next(p for p in g["parts"] if p["name"] == "roof")["shown"]


def test_schema_lists_the_look_operations_parts_and_palettes():
    sc = edits.schema()
    names = [o["name"] for o in sc["operations"]]
    assert names[-8:] == list(edits.LOOK_OPS)
    assert [p["name"] for p in sc["parts"]] == look.PART_NAMES and len(sc["palettes"]) == 8
    shapes = {x["title"]: x for x in sc["json_schema"]["oneOf"]}
    col = shapes["set_colour"]["properties"]["colour"]
    assert col["type"] == ["string", "null"] and col["pattern"] == look.HEX.pattern
    assert shapes["set_colour"]["properties"]["part"]["enum"] == look.PART_NAMES
    assert shapes["apply_palette"]["properties"]["palette"]["enum"] == [p["id"] for p in look.PALETTES]
    assert shapes["set_steps"]["anyOf"] == [{"required": ["tread"]}, {"required": ["side_overhang"]}]
    for code in ("wall_interior", "roof_not_flat", "no_upper_floor", "no_main_door"):
        assert code in sc["refusal_codes"]
