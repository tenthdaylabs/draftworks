"""Server routes, run against a real server on a free port with a temporary projects folder."""
import importlib.util
import json
import os
import threading
import time
import urllib.error
import urllib.request

import pytest

from server import server as srv


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("projects")
    srv.PROJECTS = str(d)
    srv.ARCHIVE = os.path.join(str(d), "_archive")
    httpd = srv.make_server(0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield "http://127.0.0.1:%d" % httpd.server_address[1]
    httpd.shutdown()


def call(base, path, method="GET", body=None, raw=False):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            data = r.read()
            return r.status, (data if raw else (json.loads(data) if r.headers.get("Content-Type", "").startswith("application/json") else data.decode()))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_state_and_index(base):
    code, st = call(base, "/api/state")
    assert code == 200 and st["version"] == "0.5.0" and len(st["templates"]) == 7
    code, html = call(base, "/")
    assert code == 200 and "SheetZero" in html and "Tenth Day Labs" in html


def test_project_lifecycle(base):
    code, d = call(base, "/api/projects", "POST", {"template": "house_30x40"})
    assert code == 200 and d["meta"]["name"] == "House on a 30 by 40 ft plot" and d["issues"] == []
    pid = d["meta"]["id"]
    assert d["views"] == ["GF", "F1", "elevation:front", "elevation:rear", "elevation:left", "elevation:right", "site"]
    code, svg = call(base, "/api/projects/%s/drawing?view=site&units=ft" % pid)
    assert code == 200 and svg.startswith("<svg") and "30' 0\"" in svg
    code, text = call(base, "/api/projects/%s/drawing.dxf?view=GF" % pid, raw=True)
    assert code == 200 and b"AC1009" in text
    code, svg = call(base, "/api/projects/%s/drawing?view=elevation:front&style=colour&units=ft" % pid)
    assert code == 200 and "Front elevation, colour" in svg and "feet" in svg
    code, text = call(base, "/api/projects/%s/drawing.dxf?view=elevation:rear" % pid, raw=True)
    assert code == 200 and b"A-ELEV-WALL" in text
    code, q = call(base, "/api/projects/%s/quantities" % pid)
    assert code == 200 and q["cost"]["total"] is None
    code, q = call(base, "/api/projects/%s/rates" % pid, "PUT", {"rates": {"brickwork": 5000}})
    assert code == 200 and q["cost"]["total"] > 0
    code, csv = call(base, "/api/projects/%s/quantities.csv" % pid)
    assert code == 200 and "Rough cost" in csv
    # a 9.5 m wide house cannot fit a 9.14 m plot
    code, d = call(base, "/api/projects/%s" % pid, "PUT", {"params": {"width": 9.5, "plot_width": 9.14, "plot_depth": 12.19}})
    assert code == 200 and any(i["code"].startswith("setback") for i in d["issues"])
    code, err = call(base, "/api/projects/%s/drawing.dxf?view=GF" % pid)
    assert code == 400
    code, r = call(base, "/api/projects/%s/archive" % pid, "POST")
    assert code == 200 and not any(p["id"] == pid for p in call(base, "/api/projects")[1])


def test_check_route_for_pasted_specs(base):
    code, r = call(base, "/api/check", "POST", {"spec": {"kind": "bridge", "spans": [30, 40]}})
    assert code == 200 and any(i["level"] == "error" for i in r["issues"]) and r["svg"] is None
    with open(os.path.join(srv.ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        spec = json.load(f)
    code, r = call(base, "/api/check", "POST", {"spec": spec})
    assert code == 200 and r["issues"] == [] and r["svg"].startswith("<svg")
    code, d = call(base, "/api/projects", "POST", {"spec": spec, "name": "Pasted L"})
    assert code == 200 and d["spec"]["custom"] is True


def test_bad_requests(base):
    assert call(base, "/api/projects/../../etc")[0] == 404
    assert call(base, "/files/../server/server.py")[0] == 404
    assert call(base, "/api/projects", "POST", {"template": "nope"})[0] == 400
    assert call(base, "/api/projects", "POST", {"spec": {"kind": "rocket"}})[0] == 400
    code, d = call(base, "/api/projects", "POST", {"template": "flyover"})
    pid = d["meta"]["id"]
    assert call(base, "/api/projects/%s/rates" % pid, "PUT", {"rates": {"concrete": -1}})[0] == 400


def test_build_route(base):
    code, d = call(base, "/api/projects", "POST", {"template": "flyover"})
    pid = d["meta"]["id"]
    code, job = call(base, "/api/projects/%s/build" % pid, "POST", {"outputs": ["glb"]})
    assert code == 200
    folder = os.path.join(srv.PROJECTS, pid, "builds", job["build"])
    assert os.path.isfile(os.path.join(folder, "drawings", "elevation.dxf"))
    assert os.path.isfile(os.path.join(folder, "quantities.csv"))
    for _ in range(240):
        job = call(base, "/api/jobs/%s" % job["id"])[1]
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.5)
    if importlib.util.find_spec("bpy") or srv.find_blender()["ok"]:
        assert job["status"] == "done", job
    else:
        assert job["status"] == "failed" and "Blender was not found" in job["msg"]
