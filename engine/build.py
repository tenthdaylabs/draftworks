"""Entry point. Run as:  blender -b --factory-startup -P engine/build.py -- spec.json out_dir [options]
or, where the bpy Python module is installed:  python engine/build.py -- spec.json out_dir [options]

Options: --quality draft|standard|final   --outputs stills,glb,turntable,blend,drawings   --no-gpu
Writes report.json into out_dir. Exit code 0 means the build ran, report["ok"] says whether checks passed.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import core  # noqa: E402
import checks  # noqa: E402
from shared.rules import validate  # noqa: E402
from shared.quantities import quantities  # noqa: E402
from shared.outputs import write_drawings  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--quality", default="draft")
    ap.add_argument("--outputs", default="stills,glb")
    ap.add_argument("--no-gpu", action="store_true")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    report = {"ok": False, "started": time.time(), "files": {}, "quality": a.quality,
              "blender": bpy.app.version_string}
    try:
        run(a, report)
    except Exception as e:
        report["error"] = "%s: %s" % (type(e).__name__, e)
        report["trace"] = traceback.format_exc()
        print(report["trace"], flush=True)
    report["seconds"] = round(time.time() - report["started"], 1)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    core.progress(100, "Finished" if "error" not in report else "Failed: " + report["error"])


def run(a, report):
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    issues = validate(spec)
    report["issues"] = issues
    if any(i["level"] == "error" for i in issues):
        raise ValueError("The design has errors. Fix them before building.")
    outputs = set(a.outputs.split(","))
    report["quantities"] = quantities(spec)
    if "drawings" in outputs:
        report["files"]["drawings"] = write_drawings(spec, a.out)
    core.progress(5, "Starting a clean scene")
    sc = core.reset_scene()
    if spec["kind"] == "building":
        import building
        building.build(spec)
    else:
        import bridge
        bridge.build(spec)
    core.progress(60, "Checking the model against the spec")
    report["checks"], report["stats"] = checks.run(spec)
    report["ok"] = all(c["ok"] for c in report["checks"])
    lo, hi = core.scene_bounds()
    if "glb" in outputs:
        core.progress(64, "Exporting the 3D model")
        core.export_glb(os.path.join(a.out, "model.glb"))
        report["files"]["glb"] = "model.glb"
    if "blend" in outputs:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, "model.blend"))
        report["files"]["blend"] = "model.blend"
    if outputs & {"stills", "turntable"}:
        core.setup_light(sc)
        report["render"] = core.setup_render(sc, a.quality, {"gpu": not a.no_gpu})
    if "stills" in outputs:
        if spec["kind"] == "building":
            views = [("hero", (-0.75, -1.0, 0.42), False), ("rear", (0.8, 1.0, 0.5), False),
                     ("front", (0, -1, 0), True), ("top", (0, -0.001, 1), True)]
        else:
            views = [("hero", (-0.55, -1.0, 0.28), False), ("elevation", (0, -1, 0), True),
                     ("deck", None, False), ("top", (0, -0.001, 1), True)]
        stills = []
        for i, (name, d, ortho) in enumerate(views):
            core.progress(68 + int(24 * i / len(views)), "Rendering the %s view" % name)
            if d is None:      # driver's-eye view along the deck
                cam = core.camera(sc)
                cam.data.type, cam.data.lens = "PERSP", 24
                dk = checks._bounds(("deck",))[1].z
                cam.location = (lo.x - 14, -1.8, dk + 1.7)
                tgt = Vector(((lo.x + hi.x) / 2, 0, dk + 1.5))
                cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
            else:
                core.frame_view(sc, d, lo, hi, ortho=ortho)
            fn = "render_%s.png" % name
            # Side views look exactly level, like a drawing. The ground and the very wide river or road
            # planes would otherwise rise behind the structure as a band, so they are hidden for these views.
            hidden = [ob for ob in sc.objects if name in ("front", "elevation") and (ob.get("kind") == "ground" or ob.get("wide"))]
            for ob in hidden:
                ob.hide_render = True
            if core.render_still(sc, os.path.join(a.out, fn), report["render"]):
                stills.append(fn)
            for ob in hidden:
                ob.hide_render = False
        report["files"]["stills"] = stills
    if "turntable" in outputs:
        n = {"draft": 36, "standard": 72, "final": 120}.get(a.quality, 36)
        tdir = os.path.join(a.out, "turntable")
        os.makedirs(tdir, exist_ok=True)
        sc.cycles.samples = min(sc.cycles.samples, 48)
        for i in range(n):
            core.progress(70 + int(28 * i / n), "Turntable frame %d of %d" % (i + 1, n))
            ang = 2 * math.pi * i / n
            core.frame_view(sc, (math.sin(ang) * -1.0, -math.cos(ang), 0.4), lo, hi, margin=1.25)
            core.render_still(sc, os.path.join(tdir, "f%04d.png" % i), report["render"])
        mp4 = os.path.join(a.out, "turntable.mp4")
        try:
            subprocess.run([a.ffmpeg, "-y", "-framerate", "12" if n <= 36 else "24", "-i", os.path.join(tdir, "f%04d.png"),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", mp4], check=True, capture_output=True)
            report["files"]["turntable"] = "turntable.mp4"
        except Exception as e:
            report["turntable_error"] = "ffmpeg could not join the frames: %s" % e


if __name__ == "__main__":
    main()
