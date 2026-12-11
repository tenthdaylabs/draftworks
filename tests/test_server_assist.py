"""Server paths for AI options, with recorded model answers. No test here calls the network."""
import http.client
import json
import os
import threading

import pytest

from server import server as srv
from shared import assist, edits

KEY = "test-key-0123456789abcdefWXYZ"


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    d = tmp_path_factory.mktemp("projects")
    old = srv.PROJECTS, srv.ARCHIVE, srv.KEY_FILE, srv.make_client
    srv.PROJECTS = str(d)
    srv.ARCHIVE = os.path.join(str(d), "_archive")
    srv.KEY_FILE = os.path.join(str(tmp_path_factory.mktemp("key")), "assist.key")
    httpd = srv.make_server(0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    srv.PROJECTS, srv.ARCHIVE, srv.KEY_FILE, srv.make_client = old


@pytest.fixture
def answers(monkeypatch):
    """Set the recorded answers the next requests get."""
    box = {}

    def make(key):
        assert key == KEY
        return box["client"]

    def set_answers(*a):
        box["client"] = assist.FakeClient(list(a), model="maker/model-1")
        return box["client"]
    monkeypatch.setattr(srv, "make_client", make)
    return set_answers


def call(port, path, method="GET", body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    try:
        return r.status, json.loads(raw)
    except ValueError:
        return r.status, raw.decode("utf-8", "replace")


def new_project(port):
    code, d = call(port, "/api/projects", "POST", {"template": "house_g1", "name": "Sharma residence"})
    assert code == 200
    return d["meta"]["id"], d["spec"]


def set_key(port, key):
    return call(port, "/api/assist/key", "POST", {"key": key})


def ans(*options, cannot=None):
    return json.dumps({"cannot": cannot, "options": [{"title": t, "why": "Because.", "operations": ops} for t, ops in options]})


GREEN = [{"op": "set_colour", "part": "wall", "colour": "#DDE8DA"}, {"op": "set_bands", "on": True, "height": None, "projection": None}]


def test_no_key_says_how_to_get_test_credits(base):
    set_key(base, None)
    code, st = call(base, "/api/assist/status")
    assert code == 200 and st["key"] is False and st["ends"] == "" and st["credits_mail"] == "hello@tenthdaylabs.com"
    assert st["model"] == assist.DEFAULTS["model"] and st["service"] == "openrouter.ai"
    pid, _ = new_project(base)
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "green walls", "options": 3})
    assert code == 400 and r["code"] == "no_key"
    assert r["error"] == "AI options need test credits from Tenth Day Labs. Write to hello@tenthdaylabs.com."


def test_the_key_is_saved_locally_and_never_sent_back(base):
    code, st = set_key(base, KEY)
    assert code == 200 and st["key"] is True and st["ends"] == "WXYZ"
    assert KEY not in json.dumps(st)
    with open(srv.KEY_FILE, encoding="utf-8") as f:
        assert f.read() == KEY
    if os.name == "posix":
        assert oct(os.stat(srv.KEY_FILE).st_mode & 0o777) == "0o600"
    for path in ("/api/assist/status", "/api/state", "/assist.key", "/files/assist.key", "/../assist.key", "/api/assist/key"):
        code, body = call(base, path)
        assert KEY not in json.dumps(body) if not isinstance(body, str) else KEY not in body
    with open(os.path.join(srv.ROOT, "config.json"), encoding="utf-8") as f:
        assert "key" not in json.load(f).get("assist", {})


def test_a_bad_key_is_refused_and_the_key_can_be_cleared(base):
    code, r = set_key(base, "short")
    assert code == 400 and "access key" in r["error"]
    code, r = set_key(base, "has spaces in it 0123456789")
    assert code == 400
    set_key(base, KEY)
    code, st = set_key(base, None)
    assert st["key"] is False and not os.path.exists(srv.KEY_FILE)
    set_key(base, KEY)


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Host": "evil.example:8777"}, {"Origin": "http://evil.example"},
                                     {"Host": "127.0.0.1.evil.example"}])
def test_not_local_is_refused(base, headers):
    code, r = call(base, "/api/assist/key", "POST", {"key": "x" * 30}, headers)
    assert code == 403 and "this computer" in r["error"]
    assert call(base, "/api/assist/status", headers=headers)[0] == 403
    pid, _ = new_project(base)
    assert call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "x"}, headers)[0] == 403
    with open(srv.KEY_FILE, encoding="utf-8") as f:
        assert f.read() == KEY


def test_local_names_are_accepted(base):
    for h in ({"Host": "localhost:%d" % base}, {"Origin": "http://127.0.0.1:%d" % base}, {"Host": "[::1]:%d" % base}):
        assert call(base, "/api/assist/status", headers=h)[0] == 200


def test_options_use_and_undo(base, answers):
    set_key(base, KEY)
    pid, spec = new_project(base)
    fake = answers(ans(("Soft green", GREEN), ("Sea blue", [{"op": "apply_palette", "palette": "sea_blue"}, {"op": "set_parapet", "height": 7}])),
                   ans(("Soft green", GREEN), ("Sea blue", [{"op": "apply_palette", "palette": "sea_blue"}, {"op": "set_parapet", "height": 7}])))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "light green walls", "options": 3})
    assert code == 200 and len(fake.calls) == 2
    sent = json.dumps(fake.calls[0]["messages"])
    assert "Sharma" not in sent and "light green walls" in sent
    assert r["note"] == "Proposed by an AI model (maker/model-1). Every change was checked by SheetZero's rules. Concept only."
    assert [o["title"] for o in r["options"]] == ["Soft green", "Sea blue"]
    o = r["options"][1]
    assert len(o["accepted"]) == 1 and "height must be from 0 to 5 m" in o["refused"][0]["reason"]
    assert o["partial"] is True and r["options"][0]["partial"] is False and r["left_out"] is None
    assert r["options"][0]["model"]["solids"] and r["options"][0]["model"]["look"]["bands"]["on"] is True
    # nothing saved yet
    assert call(base, "/api/projects/%s" % pid)[1]["spec"] == spec
    assert call(base, "/api/projects/%s/edits" % pid)[1]["position"] == 0
    code, u = call(base, "/api/projects/%s/assist/use" % pid, "POST", {"proposal": r["proposal"], "option": 0})
    assert code == 200 and u["ok"] and u["log"]["position"] == 1
    e = u["log"]["entries"][0]
    assert e["kind"] == "assist" and e["op"]["model"] == "maker/model-1" and e["op"]["title"] == "Soft green"
    assert u["model"]["look"]["bands"]["on"] is True and u["spec"]["finish"]["wall"] == "#DDE8DA"
    code, un = call(base, "/api/projects/%s/undo" % pid, "POST")
    assert code == 200 and edits.stable_dump(un["spec"]) == edits.stable_dump(call(base, "/api/projects/%s" % pid)[1]["spec"])
    assert un["spec"]["finish"] == spec["finish"] and un["log"]["position"] == 0


def test_cannot_and_geometry_flag(base, answers):
    pid, _ = new_project(base)
    answers(ans(cannot="SheetZero cannot add a third floor."))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "add a third floor"})
    assert code == 200 and r["cannot"] == "SheetZero cannot add a third floor." and r["options"] == []
    mv = [{"op": "move_wall", "wall": "GF_E", "distance": 0.3}, {"op": "set_colour", "part": "accent", "colour": "#2F5545"}]
    answers(ans(("Wider", mv)), ans(("Wider", mv)))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "wider"})
    assert r["geometry"] is False and "not allowed" in r["options"][0]["refused"][0]["reason"]
    answers(ans(("Wider", mv)))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "wider", "geometry": True})
    assert r["geometry"] is True and len(r["options"][0]["accepted"]) == 2


@pytest.mark.parametrize("code_name,status,words", [
    ("credits", 402, "used up"), ("busy", 429, "busy"), ("connection", 502, "internet connection"), ("timeout", 504, "took too long"),
    ("unreadable", 502, "could not be read"), ("key_refused", 502, "not accepted"), ("service", 502, "had a problem")])
def test_errors_in_plain_words(base, answers, code_name, status, words):
    pid, _ = new_project(base)
    answers(assist.AssistError(code_name), assist.AssistError(code_name))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "green"})
    assert code == status and words in r["error"] and r["code"] == code_name
    assert "Traceback" not in r["error"] and "Error" not in r["error"]


def test_request_limits_and_stale_proposals(base, answers):
    pid, _ = new_project(base)
    answers(ans(("G", GREEN)))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "x" * 501})
    assert code == 400 and r["code"] == "text_long" and "500 characters" in r["error"]
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": ""})
    assert code == 400 and r["code"] == "text_empty"
    code, r = call(base, "/api/projects/%s/assist/use" % pid, "POST", {"proposal": "nope", "option": 0})
    assert code == 400 and "Ask again" in r["error"]
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "green"})
    other, _ = new_project(base)
    assert call(base, "/api/projects/%s/assist/use" % other, "POST", {"proposal": r["proposal"], "option": 0})[0] == 400
    assert call(base, "/api/projects/%s/assist/use" % pid, "POST", {"proposal": r["proposal"], "option": 5})[0] == 400


def test_an_option_that_no_longer_fits_is_refused(base, answers):
    pid, _ = new_project(base)
    answers(ans(("Bands", [{"op": "set_bands", "on": True}])))
    code, r = call(base, "/api/projects/%s/assist" % pid, "POST", {"text": "bands"})
    assert call(base, "/api/projects/%s/edit" % pid, "POST", {"op": "set_bands", "on": True})[0] == 200
    code, u = call(base, "/api/projects/%s/assist/use" % pid, "POST", {"proposal": r["proposal"], "option": 0})
    assert code == 400 and not u["ok"] and "already on" in u["error"] and u["log"]["position"] == 1


def test_bridges_have_no_ai_options(base, answers):
    code, d = call(base, "/api/projects", "POST", {"template": "flyover"})
    answers(ans(("G", GREEN)))
    code, r = call(base, "/api/projects/%s/assist" % d["meta"]["id"], "POST", {"text": "green"})
    assert code == 400 and r["error"] == "AI options work on buildings only."
