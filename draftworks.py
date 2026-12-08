"""Draftworks from the command line, for people who do not want the browser.

    python draftworks.py templates
    python draftworks.py new house_g1 my-house.json
    python draftworks.py validate my-house.json
    python draftworks.py quantities my-house.json [--csv]
    python draftworks.py draw my-house.json out/ [--units ft]
    python draftworks.py build my-house.json out/ [--quality draft] [--outputs stills,glb]
    python draftworks.py blender
    python draftworks.py serve [--no-browser]

Exit codes: 0 ok, 1 the spec has errors or a check failed, 2 bad usage or Blender missing.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from shared import blender, generate, quantities, rules  # noqa: E402
from shared.outputs import write_drawings  # noqa: E402

VERSION = "0.2.0"


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError as e:
        sys.exit("Could not read %s: %s" % (path, e.strerror))
    except ValueError as e:
        sys.exit("%s is not valid JSON: %s" % (path, e))


def config():
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def print_issues(issues):
    for i in issues:
        print("  %-5s %-16s %s%s" % ("ERROR" if i["level"] == "error" else "warn", i["code"], i["msg"],
                                     "  [%s]" % i["where"] if i.get("where") else ""))


def cmd_templates(a):
    for t in generate.TEMPLATES:
        print("%-14s %-8s %s. %s" % (t["id"], t["kind"], t["title"], t["note"]))


def cmd_new(a):
    t = next((t for t in generate.TEMPLATES if t["id"] == a.template), None)
    if not t:
        sys.exit("No starting point called %s. Run: python draftworks.py templates" % a.template)
    spec = generate.generate(t["kind"], t["params"], a.name or t["title"])
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    print("Wrote %s" % a.out)


def cmd_validate(a):
    spec = load(a.spec)
    issues = rules.validate(spec)
    errs = [i for i in issues if i["level"] == "error"]
    if not issues:
        print("Passes all rules.")
    else:
        print("%d error(s), %d guideline warning(s):" % (len(errs), len(issues) - len(errs)))
        print_issues(issues)
    return 1 if errs else 0


def cmd_quantities(a):
    spec = load(a.spec)
    errs = rules.errors(spec)
    if errs:
        print_issues(errs)
        return 1
    q = quantities.quantities(spec)
    if a.csv:
        sys.stdout.write(quantities.to_csv(q))
        return 0
    print(q["note"])
    group = None
    for ln in q["lines"]:
        if ln["group"] != group:
            group = ln["group"]
            print("\n" + group)
        print("  %-55s %12.3f %s" % (ln["label"], ln["qty"], ln["unit"]))
    return 0


def cmd_draw(a):
    spec = load(a.spec)
    errs = rules.errors(spec)
    if errs:
        print_issues(errs)
        return 1
    os.makedirs(a.out, exist_ok=True)
    for f in write_drawings(spec, a.out, a.units):
        print("Wrote %s" % os.path.join(a.out, f))
    return 0


def cmd_blender(a):
    found = blender.find(config())
    for n in found["notes"]:
        print("Note: " + n)
    if not found["ok"]:
        print(found["label"])
        return 2
    print("Found %s (%s)" % (found["label"], found["how"]))
    return 0


def cmd_build(a):
    spec = load(a.spec)
    issues = rules.validate(spec)
    if any(i["level"] == "error" for i in issues):
        print("The spec has errors. Fix them before building:")
        print_issues(issues)
        return 1
    cfg = config()
    found = blender.find(cfg)
    if not found["ok"]:
        print(found["label"])
        return 2
    os.makedirs(a.out, exist_ok=True)
    spec_copy = os.path.join(os.path.abspath(a.out), "spec.json")
    if os.path.abspath(a.spec) != spec_copy:
        with open(spec_copy, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=1)
    outs = [o for o in a.outputs.split(",") if o] + ["drawings"]
    args = blender.build_command(found, spec_copy, os.path.abspath(a.out), a.quality, outs,
                                 gpu=cfg.get("gpu", True) and not a.no_gpu, ffmpeg=cfg.get("ffmpeg", "ffmpeg"))
    print("Building with %s" % found["label"])
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    for line in p.stdout:
        if line.startswith("PROGRESS "):
            print("  " + line[9:].rstrip())
        elif line.startswith("NOTE "):
            print("  Note: " + line[5:].rstrip())
        elif a.verbose:
            print("    " + line.rstrip())
    p.wait()
    try:
        with open(os.path.join(a.out, "report.json"), encoding="utf-8") as f:
            rep = json.load(f)
    except (OSError, ValueError):
        print("Blender stopped before it wrote a report (exit code %s). Run again with --verbose." % p.returncode)
        return 1
    if rep.get("error"):
        print("Failed: " + rep["error"])
        return 1
    for c in rep.get("checks", []):
        want = c["want"] if not isinstance(c["want"], list) else " x ".join(map(str, c["want"]))
        got = c["got"] if not isinstance(c["got"], list) else " x ".join(map(str, c["got"]))
        print("  %-4s %-36s asks %s, model has %s %s" % ("ok" if c["ok"] else "FAIL", c["name"], want, got, c["unit"]))
    print("Done in %.1f s. Files are in %s" % (rep.get("seconds", 0), a.out))
    return 0 if rep.get("ok") else 1


def cmd_serve(a):
    sys.argv = [sys.argv[0]] + (["--no-browser"] if a.no_browser else [])
    from server import server
    server.main()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="draftworks", description="Draftworks %s by Tenth Day Labs. Concept models, not construction documents." % VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("templates", help="list the starting points").set_defaults(f=cmd_templates)
    p = sub.add_parser("new", help="write a starting point as a spec file")
    p.add_argument("template")
    p.add_argument("out")
    p.add_argument("--name")
    p.set_defaults(f=cmd_new)
    p = sub.add_parser("validate", help="check a spec against the rules")
    p.add_argument("spec")
    p.set_defaults(f=cmd_validate)
    p = sub.add_parser("quantities", help="concept quantities for a spec")
    p.add_argument("spec")
    p.add_argument("--csv", action="store_true")
    p.set_defaults(f=cmd_quantities)
    p = sub.add_parser("draw", help="write SVG and DXF drawings and quantities.csv")
    p.add_argument("spec")
    p.add_argument("out")
    p.add_argument("--units", choices=["m", "ft"], default="m")
    p.set_defaults(f=cmd_draw)
    p = sub.add_parser("build", help="build the model in Blender")
    p.add_argument("spec")
    p.add_argument("out")
    p.add_argument("--quality", choices=["draft", "standard", "final"], default="draft")
    p.add_argument("--outputs", default="stills,glb", help="any of stills,glb,blend,turntable")
    p.add_argument("--no-gpu", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(f=cmd_build)
    sub.add_parser("blender", help="show which Blender would be used").set_defaults(f=cmd_blender)
    p = sub.add_parser("serve", help="start the browser app")
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(f=cmd_serve)
    a = ap.parse_args(argv)
    return a.f(a) or 0


if __name__ == "__main__":
    sys.exit(main())
