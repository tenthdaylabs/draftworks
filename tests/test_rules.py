import json
import os

import pytest

from shared import generate, rules
from tests.cases import BAD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("t", generate.TEMPLATES, ids=lambda t: t["id"])
def test_every_starting_point_passes_all_rules(t):
    assert rules.validate(generate.generate(t["kind"], t["params"])) == []


def test_hand_written_l_shape_passes():
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        assert rules.validate(json.load(f)) == []


@pytest.mark.parametrize("name,spec,code", BAD, ids=[b[0] for b in BAD])
def test_bad_input_is_stopped(name, spec, code):
    errs = [i for i in rules.validate(spec) if i["level"] == "error"]
    assert errs, "%s was not stopped" % name
    if code:
        assert code in {e["code"] for e in errs}, errs


def test_validator_never_crashes_on_junk():
    junk = [None, 1, "x", {}, {"kind": "building"}, {"kind": "bridge"}, {"kind": "building", "storeys": "GF"},
            {"kind": "building", "storeys": [{"name": "GF", "elevation": 0, "height": 3}], "footprint": [[0, 0], [5, 0], [5, 5]],
             "walls": [{"id": 1}], "openings": [None]},
            {"kind": "bridge", "spans": [10], "girders": {"count": "4"}}]
    for j in junk:
        out = rules.validate(j)
        assert any(i["level"] == "error" for i in out)


def g(**kw):
    return generate.generate("building", kw)


def codes(spec, level=None):
    return {i["code"] for i in rules.validate(spec) if level is None or i["level"] == level}


def test_guideline_warnings():
    assert "storey_height" in codes(g(floor_height=2.8))           # 2.65 m clear < 2.75
    assert "plinth" in codes(g(plinth=0.3))
    assert "parapet" in codes(g(parapet=1.4))                      # NBC 12.11: 1.0 to 1.2 m
    assert "parapet" not in codes(g(parapet=1.2))
    assert "window_area" in codes(g(width=15, depth=8, window_width=1.0))
    b = generate.generate("bridge", {"lanes": 3, "carriageway": 9})
    assert "carriageway" in codes(b)                               # IRC:5 3 lanes = 11.0 m
    assert "footpath" in codes(generate.generate("bridge", {"footpath": 1.0}))
    assert "clearance" in codes(generate.generate("bridge", {"crossing": "rail", "clearance": 6}))


def test_carriageway_numbers_follow_irc5():
    assert rules.carriageway_min(1) == 4.25
    assert rules.carriageway_min(2) == 7.5
    assert rules.carriageway_min(4) == 14.5


def test_stair_width_threshold_and_message_agree():
    s = g()
    s["stairs"][0]["size"][0] = 1.95                               # flight (1.95 - 0.1) / 2 = 0.925 m
    msg = [i["msg"] for i in rules.validate(s) if i["code"] == "stair_width"]
    assert msg and "1.0 m" in msg[0]


def test_room_area_is_measured_inside_the_walls():
    s = g()
    living = s["rooms"][0]
    a, w = rules.room_clear_size(s, living)
    # living runs 0..6.0 by 0..4.56 on wall centre lines; ext walls are 0.23, interior 0.115
    assert abs(w - (4.56 - 0.115 - 0.0575)) < 1e-6
    assert abs(a - (6.0 - 0.115 - 0.0575) * (4.56 - 0.115 - 0.0575)) < 1e-6


def test_plot_numbers():
    s = generate.generate("building", generate.TEMPLATES[2]["params"])   # 30 by 40 ft
    n = rules.plot_numbers(s)
    assert abs(n["plot_area"] - 9.14 * 12.19) < 1e-9
    assert abs(n["coverage_pct"] - 100 * 7.13 * 9.63 / (9.14 * 12.19)) < 1e-6
    assert abs(n["fsi"] - 2 * 7.13 * 9.63 / (9.14 * 12.19)) < 1e-6
    assert n["over"] == {}
    s["plot"]["limits"] = {"coverage": 50, "fsi": 1.0}
    assert {"coverage", "fsi"} <= codes(s, "warn")
