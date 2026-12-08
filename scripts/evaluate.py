"""Run Draftworks through the real engine and write a dated report.

    python scripts/evaluate.py                 # starting points, random variants, bad inputs (no renders, fast)
    python scripts/evaluate.py --renders       # also one full build with renders per starting point
    python scripts/evaluate.py --renders --images docs/img   # and copy the hero renders there

Needs Blender (or the bpy module in this Python), found the same way as the app.
Writes reports/<date>-evaluation.md and reports/<date>-evaluation.json.
"""
import argparse
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shared import blender, generate, rules  # noqa: E402
from tests.cases import BAD  # noqa: E402


def random_building(rnd):
    p = {"width": round(rnd.uniform(6, 16), 1), "depth": round(rnd.uniform(7, 16), 1), "floors": rnd.randint(1, 5),
         "floor_height": rnd.choice([2.9, 3.0, 3.1, 3.2, 3.3]), "plinth": rnd.choice([0.3, 0.45, 0.6]),
         "roof": rnd.choice(["flat", "flat", "gable"]), "parapet": rnd.choice([0.9, 1.0, 1.2]),
         "window_width": rnd.choice([1.0, 1.2, 1.5, 1.8]), "sunshades": rnd.random() < 0.7}
    if rnd.random() < 0.4:                       # some on a plot, sized so a few do not fit
        p.update(plot_width=round(p["width"] + rnd.uniform(0.5, 4), 2), plot_depth=round(p["depth"] + rnd.uniform(0.5, 6), 2),
                 setback_front=rnd.choice([0, 1, 1.5, 3]), setback_rear=rnd.choice([0, 1, 1.5]),
                 setback_left=rnd.choice([0, 0.5, 1]), setback_right=rnd.choice([0, 0.5, 1]))
    return generate.generate("building", p)


def random_bridge(rnd, t):
    if t == "cable_stayed":
        m = rnd.randint(90, 260)
        spans = [round(m * rnd.uniform(0.3, 0.45)), m, round(m * rnd.uniform(0.3, 0.45))]
    elif t == "truss":
        spans = [rnd.randint(30, 80) for _ in range(rnd.randint(1, 4))]
    else:
        spans = [rnd.randint(12, 50) for _ in range(rnd.randint(1, 6))]
    p = {"type": t, "spans": spans, "lanes": rnd.randint(1, 6), "footpath": rnd.choice([0, 1.5, 2.0]),
         "clearance": rnd.choice([5.5, 6.5, 8, 12]), "crossing": rnd.choice(["road", "river", "rail"]),
         "pier": rnd.choice(["hammerhead", "twin", "wall"])}
    return generate.generate("bridge", p)


def build(found, spec, workdir, outputs="glb"):
    os.makedirs(workdir, exist_ok=True)
    p = os.path.join(workdir, "spec.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    out = os.path.join(workdir, "out")
    t0 = time.time()
    r = subprocess.run(blender.build_command(found, p, out, "draft", outputs.split(",")), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=ROOT)
    wall = time.time() - t0
    try:
        with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
            rep = json.load(f)
    except (OSError, ValueError):
        rep = {"ok": False, "error": "no report (exit %s): %s" % (r.returncode, r.stdout[-400:])}
    note_volumes(rep)
    return rep, wall, out


VOLUME_DIFFS = []


def note_volumes(rep):
    """Keep the gap between mesh volume and Python quantity for every volume check."""
    for c in rep.get("checks", []):
        if "volume" in c["name"].lower() and isinstance(c["want"], (int, float)) and isinstance(c["got"], (int, float)):
            VOLUME_DIFFS.append((abs(c["got"] - c["want"]), abs(c["got"] - c["want"]) / c["want"] if c["want"] else 0.0))


def summary(times):
    if not times:
        return {}
    return {"n": len(times), "min_s": round(min(times), 2), "median_s": round(statistics.median(times), 2), "max_s": round(max(times), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", type=int, default=24, help="random valid variants per kind (at least 20)")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--renders", action="store_true", help="one full build with renders per starting point")
    ap.add_argument("--images", help="copy each starting point's hero render into this folder")
    ap.add_argument("--out", default=os.path.join(ROOT, "reports"))
    a = ap.parse_args()
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    found = blender.find(cfg)
    if not found["ok"]:
        sys.exit(found["label"])
    rnd = random.Random(a.seed)
    tmp = tempfile.mkdtemp(prefix="dw-eval-")
    res = {"date": time.strftime("%Y-%m-%d", time.gmtime()), "started": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "seed": a.seed,
           "machine": {"platform": "%s %s" % (platform.system(), platform.machine()), "python": platform.python_version(),
                       "cpus": os.cpu_count(), "blender": None, "how": found["how"]},
           "templates": [], "variants": {}, "bad_inputs": [], "renders": []}
    print("Blender: %s" % found["label"])   # printed only; the report keeps the version, not local paths

    # 1. every starting point, no renders
    for t in generate.TEMPLATES:
        spec = generate.generate(t["kind"], t["params"], t["title"])
        rep, wall, _ = build(found, spec, os.path.join(tmp, "t-" + t["id"]))
        row = {"id": t["id"], "ok": bool(rep.get("ok")), "error": rep.get("error"), "seconds": round(wall, 2),
               "engine_seconds": rep.get("seconds"), "failed_checks": [c["name"] for c in rep.get("checks", []) if not c["ok"]],
               "warnings": len([i for i in rules.validate(spec) if i["level"] == "warn"])}
        res["machine"]["blender"] = res["machine"]["blender"] or rep.get("blender")
        res["templates"].append(row)
        print("template %-14s %s %.1f s" % (t["id"], "ok" if row["ok"] else "FAIL", wall))

    # 2. random valid variants of each kind (and bridge type)
    plan = [("building", None, a.variants)] + [("bridge", bt, max(1, a.variants // 3)) for bt in ("girder", "truss", "cable_stayed")]
    for kind, bt, n in plan:
        key = kind if not bt else "bridge_" + bt
        got, rejected, tries, rows = 0, {}, 0, []
        while got < n and tries < n * 20:
            tries += 1
            spec = random_building(rnd) if kind == "building" else random_bridge(rnd, bt)
            errs = rules.errors(spec)
            if errs:
                for e in errs:
                    rejected[e["code"]] = rejected.get(e["code"], 0) + 1
                continue
            rep, wall, _ = build(found, spec, os.path.join(tmp, "%s-%d" % (key, got)))
            rows.append({"ok": bool(rep.get("ok")), "error": rep.get("error"), "seconds": round(wall, 2),
                         "failed_checks": [c["name"] for c in rep.get("checks", []) if not c["ok"]],
                         "params": {k: v for k, v in spec["params"].items() if v not in (None, "")}})
            got += 1
        res["variants"][key] = {"built": got, "passed": sum(r["ok"] for r in rows), "random_draws": tries,
                                "rejected_by_rules": tries - got, "rejection_codes": rejected, "timing": summary([r["seconds"] for r in rows]),
                                "failures": [r for r in rows if not r["ok"]]}
        print("variants %-20s %d/%d passed, %d draws stopped by the rules" % (key, sum(r["ok"] for r in rows), got, tries - got))

    # 3. deliberately bad inputs: the rules must stop them, and the engine must refuse them too
    for name, spec, code in BAD:
        errs = rules.errors(spec)
        rep, wall, _ = build(found, spec, os.path.join(tmp, "bad-%d" % len(res["bad_inputs"])))
        res["bad_inputs"].append({"name": name, "stopped_by_rules": bool(errs), "expected_code": code,
                                  "codes": sorted({e["code"] for e in errs}),
                                  "engine_refused": bool(rep.get("error")) and not rep.get("ok")})
    nb = len(BAD)
    print("bad inputs: %d/%d stopped by the rules, %d/%d refused by the engine" % (
        sum(b["stopped_by_rules"] for b in res["bad_inputs"]), nb, sum(b["engine_refused"] for b in res["bad_inputs"]), nb))

    # 4. one full build with renders per starting point
    if a.renders:
        for t in generate.TEMPLATES:
            spec = generate.generate(t["kind"], t["params"], t["title"])
            rep, wall, out = build(found, spec, os.path.join(tmp, "r-" + t["id"]), "stills,glb")
            r = rep.get("render") or {}
            res["renders"].append({"id": t["id"], "ok": bool(rep.get("ok")), "error": rep.get("error"), "seconds": round(wall, 2),
                                   "stills": len((rep.get("files") or {}).get("stills") or []), "device": r.get("device"),
                                   "samples": r.get("samples"), "size": r.get("size"), "note": r.get("note")})
            print("render   %-14s %s %.1f s" % (t["id"], "ok" if rep.get("ok") else "FAIL", wall))
            if a.images:
                os.makedirs(a.images, exist_ok=True)
                for still in (rep.get("files") or {}).get("stills") or []:
                    view = still.replace("render_", "").replace(".png", "")
                    if view in ("hero", "top") or (t["id"] == "house_g1"):
                        shutil.copy(os.path.join(out, still), os.path.join(a.images, "%s-%s.png" % (t["id"], view)))

    res["volume_checks"] = {"count": len(VOLUME_DIFFS), "max_abs_m3": round(max((d[0] for d in VOLUME_DIFFS), default=0), 4),
                            "max_rel": round(max((d[1] for d in VOLUME_DIFFS), default=0), 6)}
    res["finished"] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, "%s-evaluation" % res["date"])
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write(markdown(res))
    shutil.rmtree(tmp, ignore_errors=True)
    print("Wrote %s.md and .json" % base)
    bad_ok = all(b["stopped_by_rules"] and b["engine_refused"] for b in res["bad_inputs"])
    all_ok = all(r["ok"] for r in res["templates"]) and all(v["passed"] == v["built"] for v in res["variants"].values()) and bad_ok
    return 0 if all_ok else 1


def markdown(r):
    m = r["machine"]
    L = ["# Draftworks evaluation, %s" % r["date"], "",
         "Run with `python scripts/evaluate.py%s`. Seed %d." % (" --renders" if r["renders"] else "", r["seed"]), "",
         "Machine: %s, Python %s, %s CPUs. Blender %s, run as the %s." % (
             m["platform"], m["python"], m["cpus"], m["blender"], "bpy Python module" if m["how"] == "bpy module" else "Blender program"), "",
         "Builds without renders make the model, measure it against the spec and export a GLB. Times are wall-clock per build, including starting Blender.", "",
         "## Starting points", "", "| Starting point | Result | Seconds | Rule warnings |", "|---|---|---|---|"]
    for t in r["templates"]:
        L.append("| %s | %s | %.1f | %d |" % (t["id"], "pass" if t["ok"] else "FAIL " + ", ".join(t["failed_checks"]) + (t["error"] or ""), t["seconds"], t["warnings"]))
    L += ["", "## Random variants", "", "Random size fields, kept when the rules found no errors, then built through the engine.", "",
          "| Kind | Built | Passed all checks | Random draws | Stopped by the rules | Median s | Max s |", "|---|---|---|---|---|---|---|"]
    for k, v in r["variants"].items():
        L.append("| %s | %d | %d | %d | %d | %s | %s |" % (k, v["built"], v["passed"], v["random_draws"], v["rejected_by_rules"],
                                                          v["timing"].get("median_s", ""), v["timing"].get("max_s", "")))
    rej = {}
    for v in r["variants"].values():
        for c, n in v["rejection_codes"].items():
            rej[c] = rej.get(c, 0) + n
    if rej:
        L += ["", "Why the rules stopped random draws: " + ", ".join("%s %d" % kv for kv in sorted(rej.items(), key=lambda kv: -kv[1])) + "."]
    fails = [(k, f) for k, v in r["variants"].items() for f in v["failures"]]
    if fails:
        L += ["", "Failures:", ""] + ["- %s: %s %s" % (k, f["failed_checks"] or f["error"], json.dumps(f["params"])) for k, f in fails]
    b = r["bad_inputs"]
    L += ["", "## Bad inputs", "", "%d deliberately bad specs. Stopped by the rules: %d. Refused by the engine: %d." % (
        len(b), sum(x["stopped_by_rules"] for x in b), sum(x["engine_refused"] for x in b)), "",
        "| Input | Stopped | Error codes |", "|---|---|---|"]
    for x in b:
        L.append("| %s | %s | %s |" % (x["name"], "yes" if x["stopped_by_rules"] and x["engine_refused"] else "NO", ", ".join(x["codes"])))
    v = r.get("volume_checks") or {}
    if v.get("count"):
        L += ["", "## Volume cross-check", "",
              "%d volume checks (mesh volume in Blender against the Python quantity). Largest gap %.4f cubic metres, %.4f percent. The check allows 1 percent." % (
                  v["count"], v["max_abs_m3"], 100 * v["max_rel"])]
    if r["renders"]:
        L += ["", "## Full builds with renders", "", "Draft quality: 960 x 540, 24 samples, four stills plus GLB.", "",
              "| Starting point | Result | Seconds | Device | Note |", "|---|---|---|---|---|"]
        for x in r["renders"]:
            L.append("| %s | %s | %.1f | %s | %s |" % (x["id"], "pass" if x["ok"] else "FAIL", x["seconds"], x["device"], x["note"] or ""))
    L += ["", "Started %s, finished %s." % (r["started"], r["finished"]), ""]
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
