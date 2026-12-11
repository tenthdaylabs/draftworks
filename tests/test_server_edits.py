"""Server paths for the 3D model in Python and for edits: solids, schema, edit, undo, redo and the log."""
import json
import os
import threading
import urllib.error
import urllib.request

import pytest

from server import server as srv
from shared import edits


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("projects")
    old = srv.PROJECTS, srv.ARCHIVE
    srv.PROJECTS = str(d)
    srv.ARCHIVE = os.path.join(str(d), "_archive")
    httpd = srv.make_server(0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()
    srv.PROJECTS, srv.ARCHIVE = old


def call(base, path, method="GET", body=None):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def new_project(base, template="house_g1"):
    code, d = call(base, "/api/projects", "POST", {"template": template})
    assert code == 200
    return d["meta"]["id"], d["spec"]


def on_disk(pid, name):
    with open(os.path.join(srv.PROJECTS, pid, name), encoding="utf-8") as f:
        return json.load(f)


def test_schema_paths(base):
    code, sc = call(base, "/api/edits/schema")
    assert code == 200 and [o["name"] for o in sc["operations"]] == list(edits.OPS)
    pid, _ = new_project(base)
    assert call(base, "/api/projects/%s/edits/schema" % pid) == (200, sc)


def test_solids_path(base):
    pid, spec = new_project(base)
    code, m = call(base, "/api/projects/%s/solids" % pid)
    assert code == 200 and m["solids"] and m["volumes"]["wall"] > 0 and len(m["bounds"]) == 2
    pid2, _ = new_project(base, "flyover")
    code, err = call(base, "/api/projects/%s/solids" % pid2)
    assert code == 400 and "buildings only" in err["error"]
    bad = dict(spec, footprint=[[0, 0], [1, 0]])
    assert call(base, "/api/projects/%s" % pid, "PUT", {"spec": bad})[0] == 200
    code, err = call(base, "/api/projects/%s/solids" % pid)
    assert code == 400 and "Fix the errors" in err["error"]


def test_edit_undo_redo_and_log(base):
    pid, spec = new_project(base)
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    assert code == 200 and r["ok"] and r["description"].startswith("Moved wall GF_E 0.30 m outward")
    assert r["model"]["volumes"]["wall"] > 0 and r["log"]["position"] == 1
    assert on_disk(pid, "spec.json") == r["spec"]
    assert on_disk(pid, "edits.json")["position"] == 1
    after_one = r["spec"]
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "remove_opening", "opening": "GF_S.o2"})
    assert code == 200 and r["log"]["position"] == 2
    # a refusal changes nothing
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "move_wall", "wall": "nope", "distance": 0.3})
    assert code == 400 and not r["ok"] and r["refusal"]["code"] == "wall_missing" and r["log"]["position"] == 2
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "explode"})
    assert code == 400 and r["refusal"]["code"] == "op"
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert code == 200 and r["description"].startswith("Undid: Removed opening")
    assert edits.stable_dump(on_disk(pid, "spec.json")) == edits.stable_dump(after_one)
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert edits.stable_dump(on_disk(pid, "spec.json")) == edits.stable_dump(spec)
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert code == 400 and r["error"] == "Nothing to undo."
    code, r = call(base, "/api/projects/%s/redo" % pid, "POST")
    assert code == 200 and edits.stable_dump(on_disk(pid, "spec.json")) == edits.stable_dump(after_one)
    code, log = call(base, "/api/projects/%s/edits" % pid)
    assert code == 200 and log["position"] == 1 and log["can_redo"] and len(log["entries"]) == 2
    assert "before" not in log["entries"][0]


def test_put_adds_a_spec_replaced_entry_that_undo_steps_over(base):
    pid, spec = new_project(base)
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_storey_height", "storey": "GF", "height": 3.2})
    edited = r["spec"]
    pasted = dict(edited, name="Pasted by hand")
    code, d = call(base, "/api/projects/%s" % pid, "PUT", {"spec": pasted})
    assert code == 200
    code, log = call(base, "/api/projects/%s/edits" % pid)
    assert [e["kind"] for e in log["entries"]] == ["edit", "replace"] and log["entries"][1]["description"] == "Spec replaced"
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert edits.stable_dump(on_disk(pid, "spec.json")) == edits.stable_dump(edited)
    # a PUT that changes nothing adds nothing
    n = len(call(base, "/api/projects/%s/edits" % pid)[1]["entries"])
    call(base, "/api/projects/%s" % pid, "PUT", {"spec": on_disk(pid, "spec.json")})
    assert len(call(base, "/api/projects/%s/edits" % pid)[1]["entries"]) == n


def test_a_change_on_disk_is_recorded_before_the_next_edit(base):
    pid, spec = new_project(base)
    call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
    s = on_disk(pid, "spec.json")
    s["name"] = "Edited in a text editor"
    with open(os.path.join(srv.PROJECTS, pid, "spec.json"), "w", encoding="utf-8") as f:
        json.dump(s, f)
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert code == 200 and r["description"] == "Undid: Spec changed outside the edit log"
    assert on_disk(pid, "spec.json")["name"] != "Edited in a text editor"


def test_bridge_edits_are_refused(base):
    pid, _ = new_project(base, "flyover")
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "remove_opening", "opening": "x.o1"})
    assert code == 400 and r["refusal"]["code"] == "kind"


def test_look_edits_through_the_server(base):
    pid, spec = new_project(base)
    code, m = call(base, "/api/projects/%s/solids" % pid)
    assert code == 200 and m["look"]["parts"][0] == dict(m["look"]["parts"][0], name="wall", colour="#E6E9E4")
    assert all(s["colour"].startswith("#") and s["part"] for s in m["solids"])
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "apply_palette", "palette": "teal_concrete"})
    assert code == 200 and r["ok"] and "Teal and concrete" in r["description"]
    assert {s["colour"] for s in r["model"]["solids"] if s["kind"] == "slab"} == {"#1F6A66"}
    assert next(p for p in r["model"]["look"]["palettes"] if p["id"] == "teal_concrete")
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True})
    assert code == 200 and r["changed"] == ["GF_S", "F1_S"] and r["model"]["look"]["feature_walls"] == ["F1_S", "GF_S"]
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_bands", "on": True})
    assert code == 200 and r["model"]["volumes"]["band"] > 0
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_colour", "part": "wall", "colour": "blue"})
    assert code == 400 and r["refusal"]["code"] == "op" and "#RRGGBB" in r["error"] and r["log"]["position"] == 3
    code, q = call(base, "/api/projects/%s/quantities" % pid)
    assert any(ln["key"] == "band_vol" for ln in q["lines"])
    code, r = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert code == 200 and r["description"].startswith("Undid: Floor bands on") and "band" not in r["model"]["volumes"]
    # the spec stays a plain design: a field on the Design tab rebuilds it and keeps the look
    assert not on_disk(pid, "spec.json").get("custom")
    params = dict(on_disk(pid, "spec.json")["params"], width=11)
    code, d = call(base, "/api/projects/%s" % pid, "PUT", {"params": params})
    s = on_disk(pid, "spec.json")
    assert code == 200 and s["footprint"][1][0] == 11 and s["finish"]["accent"] == "#1F6A66"
    assert next(w for w in s["walls"] if w["id"] == "F1_S")["colour"] == "#4A6B5A"
    code, log = call(base, "/api/projects/%s/edits" % pid)
    assert log["entries"][-1]["description"] == "Spec replaced"


def test_the_description_is_in_the_units_of_the_request_and_the_log_keeps_it(base):
    pid, _ = new_project(base)
    code, r = call(base, "/api/projects/%s/edit?units=ft" % pid, "POST", {"op": "move_wall", "wall": "GF_E", "distance": 0.3048})
    assert code == 200 and r["description"].startswith("Moved wall GF_E 1' 0\" outward.")
    code, r = call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_sunshades", "on": True, "depth": 0.6})
    assert code == 200 and r["description"] == "Sunshades on, 0.60 m deep (was on, 0.50 m)."
    code, log = call(base, "/api/projects/%s/edits" % pid)
    assert [e["description"].split(".")[0] for e in log["entries"]] == ["Moved wall GF_E 1' 0\" outward", "Sunshades on, 0"]
    code, r = call(base, "/api/projects/%s/edit?units=ft" % pid, "POST", {"op": "set_parapet", "height": 7})
    assert code == 400                                       # a refusal of check_op keeps the operation's own unit, metres
