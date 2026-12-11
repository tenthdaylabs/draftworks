"""SheetZero local server. Standard library only.

Run:  python server/server.py            (opens the browser)
      python server/server.py --no-browser
Listens on 127.0.0.1 only. It makes no network calls of its own, except AI options: when a person has saved an
access key and asks for options, it calls the model service named in config.json ("assist"), and nothing else.
"""
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shared import assist, blender, drawings, dxf, edits, generate, look, quantities, rules, solids  # noqa: E402
from shared.outputs import write_drawings  # noqa: E402

VERSION = "0.4.0"
WEB = os.path.join(ROOT, "web")
PROJECTS = os.path.abspath(os.environ.get("SHEETZERO_PROJECTS") or os.path.join(ROOT, "projects"))
ARCHIVE = os.path.join(PROJECTS, "_archive")
LOCK = threading.RLock()
MAX_BODY = 5 * 1024 * 1024


def load_config():
    cfg = {"blender": "", "ffmpeg": "ffmpeg", "port": 8777, "gpu": True}
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


CFG = load_config()


# ---------------------------------------------------------------- AI options: settings, the access key, proposals
# The key lives in its own local file, never in config.json, and is never sent back to the browser.
KEY_FILE = os.environ.get("SHEETZERO_ASSIST_KEY_FILE") or os.path.join(ROOT, "assist.key")
PROPOSALS = {}
PROPOSAL_TTL = 30 * 60
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")


def assist_cfg():
    c = dict(assist.DEFAULTS)
    if isinstance(CFG.get("assist"), dict):
        c.update({k: v for k, v in CFG["assist"].items() if k in assist.DEFAULTS and isinstance(v, str)})
    return c


def read_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def write_key(key):
    if not key:
        try:
            os.remove(KEY_FILE)
        except OSError:
            pass
        return
    fd = os.open(KEY_FILE + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key)
    os.replace(KEY_FILE + ".tmp", KEY_FILE)


def assist_status():
    key, c = read_key(), assist_cfg()
    return {"key": bool(key), "ends": key[-4:] if len(key) >= 8 else "", "model": c["model"],
            "service": urlparse(c["endpoint"]).hostname or "", "credits_mail": assist.CREDITS_MAIL,
            "limits": {"text": assist.MAX_TEXT, "options": assist.MAX_OPTIONS, "operations": assist.MAX_OPS, "timeout": assist.TIMEOUT}}


def make_client(key):
    """The model client. Tests replace this with one that returns recorded answers."""
    c = assist_cfg()
    return assist.Client(c["endpoint"], c["model"], key, reasoning=c.get("reasoning") or None, data_collection=c.get("data_collection") or None)


def keep_proposal(pid, spec, res):
    now = time.time()
    with LOCK:
        for k in [k for k, v in PROPOSALS.items() if now - v["time"] > PROPOSAL_TTL]:
            PROPOSALS.pop(k, None)
        while len(PROPOSALS) >= 40:
            PROPOSALS.pop(min(PROPOSALS, key=lambda k: PROPOSALS[k]["time"]))
        prid = uuid.uuid4().hex[:12]
        PROPOSALS[prid] = {"project": pid, "base": edits.stable_dump(spec), "model": res["model"], "time": now,
                           "options": [{"title": o["title"], "ops": [a["op"] for a in o["accepted"]]} for o in res["options"]]}
    return prid


ASSIST_STATUS = {"no_key": 400, "text_empty": 400, "text_long": 400, "credits": 402, "busy": 429, "timeout": 504}


def find_blender():
    return blender.find(CFG)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def pdir(pid):
    if not re.fullmatch(r"[a-z0-9\-]{3,60}", pid or ""):
        raise KeyError("project")
    d = os.path.join(PROJECTS, pid)
    if not os.path.isdir(d):
        raise KeyError("project")
    return d


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:32] or "design"
    return "%s-%s" % (s, uuid.uuid4().hex[:5])


def builds_of(pid):
    d = os.path.join(pdir(pid), "builds")
    out = []
    if os.path.isdir(d):
        for b in sorted(os.listdir(d), reverse=True):
            rep = read_json(os.path.join(d, b, "report.json"))
            if rep:
                rep["build"] = b
                rep.pop("trace", None)
                rep.pop("quantities", None)
                out.append(rep)
    return out


def project_summary(pid):
    meta = read_json(os.path.join(PROJECTS, pid, "meta.json"), {}) or {}
    thumb = None
    for b in builds_of(pid):
        st = (b.get("files") or {}).get("stills") or []
        if st:
            thumb = "/files/%s/builds/%s/%s" % (pid, b["build"], st[0])
            break
    return {**meta, "id": pid, "thumb": thumb}


def structure_ok(issues):
    return not any(i["code"] in ("structure", "kind", "spec", "storeys", "footprint", "spans", "type", "lanes") and i["level"] == "error"
                   for i in issues)


def project_detail(pid):
    d = pdir(pid)
    spec = read_json(os.path.join(d, "spec.json"), {})
    issues = rules.validate(spec)
    return {"meta": project_summary(pid), "spec": spec, "issues": issues,
            "views": drawings.views(spec) if structure_ok(issues) else [], "builds": builds_of(pid)}


def save_spec(pid, spec, name=None):
    d = pdir(pid)
    meta = read_json(os.path.join(d, "meta.json"), {})
    if name:
        meta["name"] = name
        spec["name"] = name
    meta["updated"] = time.time()
    meta["kind"] = spec.get("kind")
    write_json(os.path.join(d, "spec.json"), spec)
    write_json(os.path.join(d, "meta.json"), meta)


def log_path(pid):
    return os.path.join(pdir(pid), "edits.json")


def read_log(pid):
    log = read_json(log_path(pid))
    return log if edits.valid_log(log) else edits.new_log()


def model_of(spec):
    """Solids and volumes by kind for a building, and the look as a screen shows it (shared/look.py summary).
    None for a bridge (the Python model covers buildings only)."""
    if spec.get("kind") != "building":
        return None
    sl = solids.solids(spec)
    return {"solids": sl, "volumes": solids.volumes(sl), "bounds": solids.bounds(sl), "look": look.summary(spec)}


def create_project(spec, name):
    os.makedirs(PROJECTS, exist_ok=True)
    pid = slug(name)
    d = os.path.join(PROJECTS, pid)
    os.makedirs(os.path.join(d, "builds"))
    spec["name"] = name
    write_json(os.path.join(d, "meta.json"), {"name": name, "kind": spec["kind"], "created": time.time(), "updated": time.time()})
    write_json(os.path.join(d, "spec.json"), spec)
    return pid


def safe_drawing(spec, view, units, style="line"):
    issues = rules.validate(spec)
    if not structure_ok(issues):
        msg = issues[0]["msg"] if issues else "The spec cannot be drawn."
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 90" width="640" height="90"><rect width="100%%" height="100%%" fill="#FBFCFD"/>'
                '<text x="20" y="50" font-family="sans-serif" font-size="14" fill="#14213D">Nothing to draw yet. %s</text></svg>') \
            % msg.replace("&", "&amp;").replace("<", "&lt;")
    return drawings.drawing(spec, view, units, style)


# ---------------------------------------------------------------- build jobs
JOBS = {}
QUEUE = deque()
WAKE = threading.Event()
_worker = None


def ensure_worker():
    global _worker
    if _worker is None:
        _worker = threading.Thread(target=worker, daemon=True)
        _worker.start()


def start_job(pid, quality, outputs):
    d = pdir(pid)
    spec = read_json(os.path.join(d, "spec.json"), {})
    if any(i["level"] == "error" for i in rules.validate(spec)):
        raise ValueError("Fix the errors in the design before building.")
    build = time.strftime("%Y%m%d-%H%M%S")
    out = os.path.join(d, "builds", build)
    k = 1
    while os.path.exists(out):
        k += 1
        out = os.path.join(d, "builds", "%s-%d" % (build, k))
    build = os.path.basename(out)
    os.makedirs(out)
    shutil.copy(os.path.join(d, "spec.json"), os.path.join(out, "spec.json"))
    write_drawings(spec, out)
    job = {"id": uuid.uuid4().hex[:8], "project": pid, "name": spec.get("name", pid), "build": build, "status": "queued",
           "pct": 0, "msg": "Waiting to start", "quality": quality, "outputs": outputs, "log": deque(maxlen=400),
           "created": time.time(), "proc": None, "note": ""}
    with LOCK:
        JOBS[job["id"]] = job
        QUEUE.append(job["id"])
    ensure_worker()
    WAKE.set()
    return job


def job_view(j, with_log=False):
    v = {k: j[k] for k in ("id", "project", "name", "build", "status", "pct", "msg", "quality", "outputs", "created", "note")}
    v["seconds"] = round((j.get("ended") or time.time()) - j.get("started", time.time()), 1) if j.get("started") else 0
    if with_log:
        v["log"] = list(j["log"])[-120:]
    return v


def run_job(j):
    found = find_blender()
    out = os.path.join(PROJECTS, j["project"], "builds", j["build"])
    if not found["ok"]:
        j.update(status="failed", msg=found["label"], ended=time.time())
        write_json(os.path.join(out, "report.json"), {"ok": False, "error": found["label"], "files": {}})
        return
    for n in found["notes"]:
        j["log"].append(n)
    args = blender.build_command(found, os.path.join(out, "spec.json"), out, j["quality"], j["outputs"],
                                 gpu=bool(CFG.get("gpu", True)), ffmpeg=CFG.get("ffmpeg", "ffmpeg"))
    j.update(status="running", started=time.time(), msg="Starting Blender (%s)" % found["how"])
    j["log"].append("Blender: " + found["label"])
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace", cwd=ROOT, creationflags=flags)
        j["proc"] = p
        for line in p.stdout:
            line = line.rstrip()
            m = re.match(r"PROGRESS (\d+) (.*)", line)
            if m:
                j["pct"], j["msg"] = int(m.group(1)), m.group(2)
                j["log"].append(line[9:])
            elif line.startswith("NOTE "):
                j["note"] = line[5:]
                j["log"].append(line[5:])
            elif "could not be found at" in line and ("Draco" in line or "MeshOptimizer" in line):
                continue    # optional GLB compression libraries; the export works without them
            elif line and not line.startswith(("Fra:", " ")) and "INFO" not in line:
                j["log"].append(line[:300])
        p.wait()
        rep = read_json(os.path.join(out, "report.json"))
        if j["status"] == "cancelled":
            pass
        elif not rep:
            j.update(status="failed", msg="Blender stopped before it wrote a report (exit code %s). Open Activity for the log." % p.returncode)
            write_json(os.path.join(out, "report.json"), {"ok": False, "error": j["msg"], "files": {}})
        elif rep.get("error"):
            j.update(status="failed", msg=rep["error"])
        else:
            msg = "Built. All checks passed." if rep.get("ok") else "Built, but some checks failed."
            if j["note"]:
                msg += " " + j["note"]
            j.update(status="done", pct=100, msg=msg)
    except Exception as e:
        j.update(status="failed", msg="Could not run Blender: %s" % e)


def worker():
    while True:
        WAKE.wait()
        with LOCK:
            jid = QUEUE.popleft() if QUEUE else None
            if not QUEUE:
                WAKE.clear()
        if not jid:
            continue
        j = JOBS[jid]
        if j["status"] == "cancelled":
            continue
        run_job(j)
        j["ended"] = time.time()
        j["proc"] = None


# ---------------------------------------------------------------- http
def rates_of(pid):
    return (read_json(os.path.join(pdir(pid), "meta.json"), {}) or {}).get("rates") or {}


class H(BaseHTTPRequestHandler):
    server_version = "SheetZero/" + VERSION

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", cache=False, filename=None):
        if not isinstance(body, (bytes, bytearray)):
            body = (json.dumps(body) if ctype == "application/json" else str(body)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text/", "application/json", "image/svg")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if filename:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % re.sub(r'[^A-Za-z0-9 ._\-]', "_", filename))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("That request is too large.")
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def static(self, base, rel, cache=False):
        full = os.path.realpath(os.path.join(base, rel))
        if not full.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(full):
            return self.send(404, {"error": "Not found"})
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js"):
            ctype = "text/javascript"
        elif full.endswith(".glb"):
            ctype = "model/gltf-binary"
        elif full.endswith(".svg"):
            ctype = "image/svg+xml"
        elif full.endswith(".dxf"):
            ctype = "application/dxf"
        with open(full, "rb") as f:
            self.send(200, f.read(), ctype, cache)

    def route(self, method):
        u = urlparse(self.path)
        path = unquote(u.path)
        q = parse_qs(u.query)
        units = "ft" if (q.get("units") or ["m"])[0] == "ft" else "m"
        parts = [p for p in path.split("/") if p]
        try:
            if method == "GET" and (not parts or parts[0] != "api"):
                if parts and parts[0] == "files":
                    return self.static(PROJECTS, os.path.join(*parts[1:]) if len(parts) > 1 else "")
                return self.static(WEB, os.path.join(*parts) if parts else "index.html", cache=bool(parts and parts[0] == "vendor"))
            if parts[:2] == ["api", "state"]:
                found = find_blender()
                return self.send(200, {"version": VERSION, "blender": {"ok": found["ok"], "label": found["label"], "how": found["how"],
                                                                       "notes": found["notes"]},
                                       "templates": generate.TEMPLATES, "rate_keys": quantities.RATE_KEYS,
                                       "defaults": {"building": generate.BUILDING_DEFAULTS, "bridge": generate.BRIDGE_DEFAULTS}})
            if parts[:2] == ["api", "check"] and method == "POST":
                spec = self.body().get("spec")
                issues = rules.validate(spec)
                ok = isinstance(spec, dict) and structure_ok(issues)
                return self.send(200, {"issues": issues, "views": drawings.views(spec) if ok else [],
                                       "svg": safe_drawing(spec, None, units) if ok else None})
            if parts[:2] == ["api", "preview"] and method == "POST":
                b = self.body()
                spec = b.get("spec") or generate.generate(b["kind"], b.get("params"))
                return self.send(200, {"svg": safe_drawing(spec, b.get("view"), units), "issues": rules.validate(spec),
                                       "views": drawings.views(spec), "spec": spec})
            if parts[:2] == ["api", "jobs"]:
                if len(parts) == 2:
                    return self.send(200, [job_view(j) for j in sorted(JOBS.values(), key=lambda x: -x["created"])][:30])
                j = JOBS[parts[2]]
                if len(parts) == 4 and parts[3] == "cancel" and method == "POST":
                    if j["status"] in ("queued", "running"):
                        j.update(status="cancelled", msg="Cancelled", ended=time.time())
                        if j.get("proc"):
                            j["proc"].terminate()
                return self.send(200, job_view(j, True))
            if parts[:2] == ["api", "assist"]:
                return self.assist_paths(method, parts)
            if parts == ["api", "edits", "schema"] and method == "GET":
                return self.send(200, edits.schema())
            if parts[:2] == ["api", "projects"]:
                return self.projects(method, parts, q, units)
            self.send(404, {"error": "Not found"})
        except KeyError:
            self.send(404, {"error": "That project or job does not exist."})
        except (ValueError, json.JSONDecodeError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:  # keep the server up and say what went wrong
            self.send(500, {"error": "%s: %s" % (type(e).__name__, e)})

    def projects(self, method, parts, q, units):
        if len(parts) == 2 and method == "GET":
            ids = [p for p in os.listdir(PROJECTS) if not p.startswith("_") and os.path.isfile(os.path.join(PROJECTS, p, "meta.json"))] \
                if os.path.isdir(PROJECTS) else []
            return self.send(200, sorted((project_summary(p) for p in ids), key=lambda m: -m.get("updated", 0)))
        if len(parts) == 2 and method == "POST":
            b = self.body()
            if b.get("spec"):
                spec = b["spec"]
                if not isinstance(spec, dict) or spec.get("kind") not in ("building", "bridge"):
                    raise ValueError("The spec needs a kind: building or bridge.")
                spec["custom"] = True
            else:
                t = next((t for t in generate.TEMPLATES if t["id"] == b.get("template")), None)
                if not t:
                    raise ValueError("Pick a starting point.")
                spec = generate.generate(t["kind"], t["params"], t["title"])
            pid = create_project(spec, (b.get("name") or "").strip()[:80] or spec.get("name") or "New design")
            return self.send(200, project_detail(pid))
        pid = parts[2]
        d = pdir(pid)
        tail = parts[3] if len(parts) > 3 else None
        if tail is None and method == "GET":
            return self.send(200, project_detail(pid))
        if tail is None and method == "PUT":
            b = self.body()
            spec = b.get("spec") or read_json(os.path.join(d, "spec.json"))
            if not isinstance(spec, dict) or spec.get("kind") not in ("building", "bridge"):
                raise ValueError("The spec needs a kind: building or bridge.")
            with LOCK:
                old = read_json(os.path.join(d, "spec.json"), {})
                if b.get("params") is not None:
                    # a rebuild from the Design tab's fields keeps the look set in the 3D model tab (shared/look.py)
                    spec = look.carry(old, generate.generate(spec["kind"], b["params"], spec.get("name")))
                log = edits.sync(read_log(pid), old)
                save_spec(pid, spec, (b.get("name") or "").strip()[:80] or None)
                new = read_json(os.path.join(d, "spec.json"), {})
                if edits.stable_dump(new) != edits.stable_dump(old):
                    write_json(log_path(pid), edits.record(log, old, new, "replace", "Spec replaced"))
            return self.send(200, project_detail(pid))
        spec = read_json(os.path.join(d, "spec.json"), {})
        name = spec.get("name") or pid
        view = (q.get("view") or [None])[0]
        if tail == "drawing":
            style = "colour" if (q.get("style") or ["line"])[0] == "colour" else "line"
            return self.send(200, safe_drawing(spec, view, units, style), "image/svg+xml")
        if tail == "drawing.dxf":
            if rules.errors(spec):
                raise ValueError("Fix the errors in the design before exporting DXF.")
            return self.send(200, dxf.dxf(spec, view), "application/dxf",
                             filename="%s %s.dxf" % (name, drawings.view_label(view) if drawings.elevation_side(view) else view or "drawing"))
        if tail == "quantities" and method == "GET":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see quantities.")
            return self.send(200, quantities.quantities(spec, rates_of(pid)))
        if tail == "quantities.csv":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see quantities.")
            return self.send(200, quantities.to_csv(quantities.quantities(spec, rates_of(pid))), "text/csv", filename="%s quantities.csv" % name)
        if tail == "solids" and method == "GET":
            if not structure_ok(rules.validate(spec)):
                raise ValueError("Fix the errors in the design to see the 3D model.")
            if spec.get("kind") != "building":
                raise ValueError("The 3D model in Python covers buildings only. Bridges are built by the engine.")
            return self.send(200, model_of(spec))
        if tail == "edits" and method == "GET" and len(parts) == 4:
            return self.send(200, edits.log_view(read_log(pid)))
        if tail == "edits" and method == "GET" and parts[4:] == ["schema"]:
            return self.send(200, edits.schema())
        if tail in ("edit", "undo", "redo") and method == "POST":
            return self.edit(pid, d, tail, units)
        if tail == "assist" and method == "POST" and parts[4:] in ([], ["use"]):
            if not self.local():
                return self.send(403, {"error": "AI options answer only to this computer."})
            return self.assist_use(pid, d, units) if parts[4:] == ["use"] else self.assist(pid, spec, units)
        if tail == "rates" and method == "PUT":
            b = self.body().get("rates") or {}
            clean = {}
            for k, v in b.items():
                if v in (None, ""):
                    continue
                v = float(v)
                if v < 0:
                    raise ValueError("Rates cannot be negative.")
                clean[str(k)[:40]] = v
            meta = read_json(os.path.join(d, "meta.json"), {})
            meta["rates"] = clean
            write_json(os.path.join(d, "meta.json"), meta)
            return self.send(200, quantities.quantities(spec, clean))
        if tail == "build" and method == "POST":
            b = self.body()
            outs = [o for o in (b.get("outputs") or ["stills", "glb"]) if o in ("stills", "glb", "turntable", "blend")]
            quality = b.get("quality", "draft") if b.get("quality") in ("draft", "standard", "final") else "draft"
            return self.send(200, job_view(start_job(pid, quality, outs or ["glb"])))
        if tail == "duplicate" and method == "POST":
            return self.send(200, project_detail(create_project(spec, spec.get("name", "Design") + " copy")))
        if tail == "archive" and method == "POST":
            os.makedirs(ARCHIVE, exist_ok=True)
            dest = os.path.join(ARCHIVE, pid)
            if os.path.exists(dest):
                dest += "-" + uuid.uuid4().hex[:4]
            shutil.move(d, dest)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "Not found"})

    def edit(self, pid, d, what, units="m"):
        """Apply one edit operation, or undo or redo, under the lock. The spec and the log file are written together.
        units (from ?units=) is the unit the description is written in."""
        op = self.body() if what == "edit" else None
        with LOCK:
            spec = read_json(os.path.join(d, "spec.json"), {})
            log = edits.sync(read_log(pid), spec)
            if what == "edit":
                log, res = edits.log_apply(log, spec, op, units)
                if not res["ok"]:
                    if edits.stable_dump(log) != edits.stable_dump(read_log(pid)):
                        write_json(log_path(pid), log)
                    return self.send(400, dict(res, log=edits.log_view(log)))
                new = res["spec"]
                out = {k: v for k, v in res.items() if k != "spec"}
            else:
                res = (edits.undo if what == "undo" else edits.redo)(log, spec)
                if not res["ok"]:
                    return self.send(400, {"ok": False, "error": res["error"], "log": edits.log_view(log)})
                log, new = res["log"], res["spec"]
                out = {"ok": True, "description": res["description"], "entry": res["entry"], "issues": rules.validate(new)}
            save_spec(pid, new)
            write_json(log_path(pid), log)
        out["spec"] = new
        out["log"] = edits.log_view(log)
        out["model"] = model_of(new)
        return self.send(200, out)

    # ---------------------------------------------------------------- AI options
    def local(self):
        """True when the request names this computer in Host and, if sent, in Origin. Stops other sites from using the
        local server through the browser (DNS rebinding, cross-site posts)."""
        def ok(host):
            if not host:
                return False
            host = host.strip().lower()
            if host.startswith("["):
                name = host.split("]")[0] + "]"
            else:
                name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
            return name in LOCAL_HOSTS
        if not ok(self.headers.get("Host")):
            return False
        origin = self.headers.get("Origin")
        return origin is None or ok(urlparse(origin).netloc)

    def assist_paths(self, method, parts):
        if not self.local():
            return self.send(403, {"error": "AI options answer only to this computer."})
        if parts == ["api", "assist", "status"] and method == "GET":
            return self.send(200, assist_status())
        if parts == ["api", "assist", "key"] and method == "POST":
            k = self.body().get("key")
            if k in (None, ""):
                write_key("")
                return self.send(200, assist_status())
            if not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9_\-.:]{16,300}", k.strip()):
                return self.send(400, {"error": "That does not look like an access key. Paste the whole key, with no spaces."})
            write_key(k.strip())
            return self.send(200, assist_status())
        return self.send(404, {"error": "Not found"})

    def assist(self, pid, spec, units="m"):
        """Ask the model for options. Nothing is saved: the options are kept in memory for a short time."""
        try:
            b = self.body()
            if spec.get("kind") != "building":
                return self.send(400, {"error": "AI options work on buildings only.", "code": "kind"})
            key = read_key()
            if not key:
                raise assist.AssistError("no_key")
            text = assist.check_text(b.get("text"))
            n = b.get("options", 3)
            n = n if isinstance(n, int) and not isinstance(n, bool) else 3
            geometry = b.get("geometry") is True
            try:
                edits._precheck(spec)
            except edits.Refusal as r:
                return self.send(400, {"error": r.msg, "code": "spec"})
            res = assist.propose(spec, text, n, make_client(key), geometry=geometry, units=units)
        except assist.AssistError as e:
            return self.send(ASSIST_STATUS.get(e.code, 502), {"error": e.msg, "code": e.code})
        except Exception:
            return self.send(500, {"error": "Something went wrong while checking the options. Nothing was changed.", "code": "internal"})
        prid = keep_proposal(pid, spec, res)
        out = {"proposal": prid, "model": res["model"], "cannot": res["cannot"], "left_out": res.get("left_out"),
               "repaired": res["repaired"], "geometry": geometry,
               "note": "Proposed by an AI model (%s). Every change was checked by SheetZero's rules. Concept only." % res["model"],
               "dropped": [{"title": d["title"], "refused": [{"op": r["op"], "reason": r["reason"]} for r in d["refused"]]} for d in res["dropped"]],
               "options": []}
        for o in res["options"]:
            out["options"].append({"title": o["title"], "why": o["why"], "partial": o["partial"],
                                   "accepted": [{"op": a["op"], "description": a["description"]} for a in o["accepted"]],
                                   "refused": [{"op": r["op"], "reason": r["reason"]} for r in o["refused"]],
                                   "new_issues": o["new_issues"], "model": model_of(o["spec"])})
        return self.send(200, out)

    def assist_use(self, pid, d, units="m"):
        """Apply one option of a proposal through the edit log: one entry of kind "assist", one undo step."""
        b = self.body()
        pr = PROPOSALS.get(str(b.get("proposal") or ""))
        k = b.get("option")
        if not pr or pr["project"] != pid or time.time() - pr["time"] > PROPOSAL_TTL:
            return self.send(400, {"ok": False, "error": "These options are too old or were not made for this design. Ask again."})
        if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k < len(pr["options"]):
            return self.send(400, {"ok": False, "error": "There is no such option."})
        o = pr["options"][k]
        with LOCK:
            spec = read_json(os.path.join(d, "spec.json"), {})
            log = edits.sync(read_log(pid), spec)
            log, res = edits.log_apply_many(log, spec, o["ops"], o["title"], pr["model"], units)
            if not res["ok"]:
                return self.send(400, {"ok": False, "error": res["error"] + " The design changed after these options were made. Ask again.",
                                       "log": edits.log_view(log)})
            new = res["spec"]
            save_spec(pid, new)
            write_json(log_path(pid), log)
        out = {k2: v for k2, v in res.items() if k2 != "spec"}
        out["op"] = {"op": "assist", "title": o["title"], "model": pr["model"], "ops": res["ops"]}
        out["spec"] = new
        out["log"] = edits.log_view(log)
        out["model"] = model_of(new)
        return self.send(200, out)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")


def make_server(port=0):
    os.makedirs(PROJECTS, exist_ok=True)
    return ThreadingHTTPServer(("127.0.0.1", port), H)


def main():
    port = int(os.environ.get("SHEETZERO_PORT") or CFG.get("port", 8777))
    try:
        srv = make_server(port)
    except OSError as e:
        print("Could not start on port %d (%s). Is SheetZero already running? Set SHEETZERO_PORT to use another port." % (port, e))
        sys.exit(1)
    found = find_blender()
    ensure_worker()
    print("SheetZero %s is running at http://127.0.0.1:%d" % (VERSION, port))
    print("Blender: %s" % found["label"])
    for n in found["notes"]:
        print("Note: " + n)
    print("Keep this window open while you work. Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        try:
            import webbrowser
            webbrowser.open("http://127.0.0.1:%d" % port)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
