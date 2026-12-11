"""Stage 2 changes in the core: the edit log stores only what changed and keeps at most 200 entries,
old logs still load, and an interior wall moved in front of an opening comes back as a finding."""
import copy
import json

from shared import edits, generate, rules


def house():
    t = next(t for t in generate.TEMPLATES if t["id"] == "house_g1")
    return generate.generate(t["kind"], t["params"], t["title"])


def v1_log(spec, ops):
    """A log in the old version 1 format, with the whole spec before and after each entry."""
    log = {"format": edits.LOG_FORMAT, "version": 1, "position": 0, "entries": []}
    cur = spec
    for k, op in enumerate(ops):
        r = edits.apply(cur, op)
        assert r["ok"], r.get("error")
        log["entries"].append({"n": k + 1, "kind": "edit", "op": r["op"], "description": r["description"], "changed": r["changed"],
                               "time": 1796960757.0 + k, "before": copy.deepcopy(cur), "after": copy.deepcopy(r["spec"])})
        cur = r["spec"]
    log["position"] = len(ops)
    return log, cur


OPS = [{"op": "move_wall", "wall": "GF_E", "distance": 0.3}, {"op": "move_wall", "wall": "GF_mid", "distance": -0.25},
       {"op": "remove_opening", "opening": "GF_S.o2"}]


def test_diff_and_patch_are_exact_both_ways():
    a = {"x": 3, "y": [1, 2, {"z": 0.1}], "keep": True, "gone": "here", "neg": 0.0, "list": [1, 2]}
    b = {"x": 3.0, "y": [1, 2, {"z": 0.30000000000000004}], "keep": 1, "new": None, "neg": -0.0, "list": [1, 2, 3]}
    d = edits.diff(a, b)
    assert edits.stable_dump(edits.patch(a, d, "new")) == edits.stable_dump(b)
    assert edits.stable_dump(edits.patch(b, d, "old")) == edits.stable_dump(a)
    assert edits.diff(a, copy.deepcopy(a)) == []
    json.dumps(d)                                            # a diff is plain JSON


def test_entries_store_only_the_change():
    spec = house()
    log, cur = edits.new_log(), spec
    for op in OPS:
        log, r = edits.log_apply(log, cur, op)
        cur = r["spec"]
    sizes = [len(json.dumps(e)) for e in log["entries"]]
    whole = len(json.dumps(spec))
    assert all("before" not in e and "after" not in e for e in log["entries"])
    assert max(sizes) < whole, (sizes, whole)                # under one spec, where version 1 kept two
    assert edits.stable_dump(log["head"]) == edits.stable_dump(cur)


def test_log_is_capped_and_says_so():
    spec = house()
    log, cur = edits.new_log(), spec
    n = edits.MAX_ENTRIES + 7
    for k in range(n):
        op = {"op": "set_storey_height", "storey": "F1", "height": 3.0 + (0.01 if k % 2 == 0 else 0.02)}
        log, r = edits.log_apply(log, cur, op)
        assert r["ok"], r.get("error")
        cur = r["spec"]
    v = edits.log_view(log)
    assert len(v["entries"]) == edits.MAX_ENTRIES and v["dropped"] == 7 and v["limit"] == edits.MAX_ENTRIES
    assert v["entries"][-1]["n"] == n and v["entries"][0]["n"] == 8
    # undo all the way back gives the spec as it was before the first kept entry, exactly
    for _ in range(edits.MAX_ENTRIES):
        u = edits.undo(log, cur)
        assert u["ok"]
        log, cur = u["log"], u["spec"]
    assert not edits.undo(log, cur)["ok"]
    assert cur["storeys"][1]["height"] == 3.01                # entry 7 set 3.01; entry 8 is the oldest kept


def test_a_version_1_log_still_loads_and_undoes_exactly():
    spec = house()
    old, cur = v1_log(spec, OPS)
    old = json.loads(json.dumps(old))
    assert edits.valid_log(old) and edits.in_step(old, cur)
    v = edits.log_view(old)
    assert v["position"] == 3 and [e["n"] for e in v["entries"]] == [1, 2, 3]
    log = old
    for _ in OPS:
        u = edits.undo(log, cur)
        assert u["ok"]
        log, cur = u["log"], u["spec"]
    assert edits.stable_dump(cur) == edits.stable_dump(spec) and log["version"] == 2
    r = edits.redo(log, cur)
    assert r["ok"] and r["spec"]["walls"][1]["start"][0] == 10.3
    # a new edit on top of an old log works and is numbered after it
    log2, res = edits.log_apply(old, edits.expected(old), {"op": "set_storey_height", "storey": "GF", "height": 3.1})
    assert res["ok"] and edits.log_view(log2)["entries"][-1]["n"] == 4


def test_interior_wall_moved_in_front_of_a_window_is_a_finding():
    spec = house()
    assert not [i for i in rules.validate(spec) if i["code"] == "wall_at_opening"]
    r = edits.apply(spec, {"op": "move_wall", "wall": "GF_front", "distance": -0.8})   # x 6.0 -> 5.2, window GF_S.o3 runs 4.0 to 5.5
    assert r["ok"]
    found = [i for i in r["new_issues"] if i["code"] == "wall_at_opening"]
    assert len(found) == 1 and found[0]["level"] == "warn" and found[0]["where"] == "GF_S.o3"
    assert "GF_front" in found[0]["msg"] and "GF_S" in found[0]["msg"]
    # a small move that keeps the partition clear of the window gives no such finding
    r = edits.apply(spec, {"op": "move_wall", "wall": "GF_front", "distance": -0.3})
    assert r["ok"] and not [i for i in r["new_issues"] if i["code"] == "wall_at_opening"]


def test_wall_at_opening_counts_the_partition_face():
    s = {"kind": "building", "footprint": [[0, 0], [10, 0], [10, 8], [0, 8]],
         "storeys": [{"name": "GF", "elevation": 0.45, "height": 3.0, "slab_thickness": 0.15}],
         "walls": [{"id": "S", "storey": "GF", "start": [0, 0], "end": [10, 0], "type": "ext"},
                   {"id": "E", "storey": "GF", "start": [10, 0], "end": [10, 8], "type": "ext"},
                   {"id": "N", "storey": "GF", "start": [10, 8], "end": [0, 8], "type": "ext"},
                   {"id": "W", "storey": "GF", "start": [0, 8], "end": [0, 0], "type": "ext"},
                   {"id": "P", "storey": "GF", "start": [5, 0], "end": [5, 8], "type": "int"}],
         "openings": [], "rooms": [], "stairs": [], "roof": {"type": "flat", "parapet_height": 1.0}}

    def found(offset, width=1.0):
        s["openings"] = [{"wall": "S", "offset": offset, "sill": 0.9, "width": width, "height": 1.2, "fill": {"type": "window"}}]
        return [(i["where"], i["level"]) for i in rules.validate(s) if i["code"] == "wall_at_opening"]

    assert found(4.5) == [("S.o1", "warn")]           # the partition's centre line is inside the window
    assert found(3.95) == []                          # window ends at 4.95: the 115 mm wall's face reaches 7.5 mm in
    assert found(3.5) == []                           # well clear
    s["walls"][4]["thickness"] = 0.23
    assert found(3.95) == [("S.o1", "warn")]          # a 230 mm wall's face reaches 65 mm in, more than 50 mm


def test_duplicate_has_its_own_empty_log():
    """Documented in docs/EDITS.md: a duplicated design starts with an empty edit log."""
    import os
    import threading
    import urllib.request
    import tempfile
    from server import server as srv
    d = tempfile.mkdtemp()
    old = srv.PROJECTS, srv.ARCHIVE
    srv.PROJECTS, srv.ARCHIVE = d, os.path.join(d, "_archive")
    httpd = srv.make_server(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % httpd.server_address[1]

    def call(path, method="GET", body=None):
        req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())
    try:
        pid = call("/api/projects", "POST", {"template": "house_g1"})["meta"]["id"]
        call("/api/projects/%s/edit" % pid, "POST", {"op": "move_wall", "wall": "GF_E", "distance": 0.3})
        dup = call("/api/projects/%s/duplicate" % pid, "POST")
        assert dup["spec"]["walls"][1]["start"][0] == 10.3
        v = call("/api/projects/%s/edits" % dup["meta"]["id"])
        assert v["entries"] == [] and not v["can_undo"]
        assert len(call("/api/projects/%s/edits" % pid)["entries"]) == 1
    finally:
        httpd.shutdown()
        srv.PROJECTS, srv.ARCHIVE = old


def test_diff_of_lists_that_change_length():
    cases = [([1, 2, 3], [1, 3]), ([1, 2, 3], [1, 2, 3, 4]), ([], [1]), ([1], []), ([1, 2, 3, 4], [1, 9, 8, 7, 4]),
             ([{"a": 1}, {"b": 2}], [{"b": 2}]), ([1, 1, 1], [1, 1])]
    for a, b in cases:
        d = edits.diff({"l": a}, {"l": b})
        assert edits.patch({"l": a}, d, "new") == {"l": b}, (a, b, d)
        assert edits.patch({"l": b}, d, "old") == {"l": a}, (a, b, d)


def test_random_edit_chains_undo_and_redo_exactly():
    import random
    from scripts.evaluate import random_building
    rnd = random.Random(11)
    done = 0
    while done < 6:
        spec = random_building(rnd)
        if rules.errors(spec):
            continue
        done += 1
        log, cur, states = edits.new_log(), spec, [spec]
        walls = [w["id"] for w in spec["walls"]]
        for _ in range(20):
            ids = rules.opening_ids(cur)
            k = rnd.choice(["move_wall", "add_opening", "remove_opening", "set_storey_height", "set_wall_thickness"])
            op = {"move_wall": lambda: {"wall": rnd.choice(walls), "distance": rnd.choice([-0.4, 0.15, 0.5])},
                  "add_opening": lambda: {"wall": rnd.choice(walls), "offset": rnd.uniform(0, 4), "width": 0.6, "height": 1.0,
                                          "sill": 0.9, "fill": "window"},
                  "remove_opening": lambda: {"opening": rnd.choice(ids) if ids else "x.o1"},
                  "set_storey_height": lambda: {"storey": rnd.choice(cur["storeys"])["name"], "height": rnd.uniform(2.9, 3.4)},
                  "set_wall_thickness": lambda: {"wall": rnd.choice(walls), "thickness": rnd.choice([0.1, 0.2])}}[k]()
            op["op"] = k
            log, r = edits.log_apply(log, cur, op)
            if r["ok"]:
                cur = r["spec"]
                states.append(cur)
        log = json.loads(json.dumps(log))
        for k in range(len(states) - 1, 0, -1):
            u = edits.undo(log, cur)
            log, cur = u["log"], u["spec"]
            assert edits.stable_dump(cur) == edits.stable_dump(states[k - 1])
        for k in range(1, len(states)):
            rd = edits.redo(log, cur)
            log, cur = rd["log"], rd["spec"]
            assert edits.stable_dump(cur) == edits.stable_dump(states[k])
