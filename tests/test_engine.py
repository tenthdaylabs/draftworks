"""Engine tests. They run only where the bpy module can be imported (pip install bpy==5.2.5 on Python 3.13).
Every starting point and the hand-written L-shape must build and pass every acceptance check,
including the mesh volume cross-checks."""
import importlib.util
import json
import os
import subprocess
import sys

import pytest

from shared import generate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(importlib.util.find_spec("bpy") is None, reason="bpy is not installed in this Python")


def cases():
    out = [(t["id"], generate.generate(t["kind"], t["params"], t["title"])) for t in generate.TEMPLATES]
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        out.append(("l-shape", json.load(f)))
    out.append(("five-storey", generate.generate("building", {"floors": 5, "width": 11.3, "depth": 13.7})))
    out.append(("single-span", generate.generate("bridge", {"spans": [32]})))
    out.append(("five-span", generate.generate("bridge", {"spans": [30, 35, 35, 35, 30], "pier": "twin"})))
    return out


@pytest.mark.parametrize("name,spec", cases(), ids=lambda x: x if isinstance(x, str) else "")
def test_builds_and_passes_checks(name, spec, tmp_path):
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec))
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, os.path.join(ROOT, "engine", "build.py"), "--", str(p), str(out), "--outputs", "glb,drawings"],
                       capture_output=True, text=True, timeout=600)
    rep = json.loads((out / "report.json").read_text())
    assert "error" not in rep, rep.get("error", "") + r.stdout[-2000:]
    failed = [c for c in rep["checks"] if not c["ok"]]
    assert not failed, failed
    names = {c["name"] for c in rep["checks"]}
    assert any("volume" in n for n in names)
    assert (out / "model.glb").stat().st_size > 1000
    assert rep["quantities"]["note"].startswith("Concept quantities")


def look_spec():
    """House, ground plus one, with a palette, a feature wall on the front face, bands, a deeper canopy, deeper sunshades and wider steps."""
    from shared import edits
    s = generate.generate("building", {}, "House, ground plus one")
    for op in ({"op": "apply_palette", "palette": "green_stone"}, {"op": "set_wall_colour", "wall": "GF_S", "colour": "#4A6B5A", "all_storeys": True},
               {"op": "set_colour", "part": "sunshade", "colour": "#556677"}, {"op": "set_bands", "on": True},
               {"op": "set_canopy", "on": True, "depth": 1.8}, {"op": "set_sunshades", "on": True, "depth": 0.7},
               {"op": "set_steps", "tread": 0.35, "side_overhang": 0.6}):
        r = edits.apply(s, op)
        assert r["ok"], r.get("error")
        s = r["spec"]
    return s


def test_the_look_builds_and_passes_checks(tmp_path):
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(look_spec()))
    out = tmp_path / "out"
    subprocess.run([sys.executable, os.path.join(ROOT, "engine", "build.py"), "--", str(p), str(out), "--outputs", "glb"],
                   capture_output=True, text=True, timeout=600)
    rep = json.loads((out / "report.json").read_text())
    assert "error" not in rep and rep["ok"], rep.get("error") or [c for c in rep["checks"] if not c["ok"]]
    band = next(c for c in rep["checks"] if c["name"].startswith("Floor band volume"))
    assert band["ok"] and band["got"] > 0


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_the_look_reaches_the_blender_materials():
    sys.path[:0] = [os.path.join(ROOT, "engine")]
    import bpy
    import building
    import core
    from shared import look, solids
    s = look_spec()
    core.reset_scene()
    building.build(s)
    obs = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}

    def colour(ob, mi=0):
        return tuple(round(x, 4) for x in ob.data.materials[mi].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3])

    def want(hexc):
        return tuple(round(x, 4) for x in core.hex_rgba(hexc)[:3])

    c = look.colours(s)
    assert colour(obs["wall_GF_S"]) == colour(obs["wall_F1_S"]) == want("#4A6B5A")
    assert colour(obs["wall_GF_E"]) == want(c["wall"]) == want("#E2DFD6")
    # each corner takes the colour of the face it shows on: GF_E owns the front right corner, GF_S the front left one
    assert colour(obs["wall_GF_E"], 1) == want("#4A6B5A") and colour(obs["wall_GF_S"], 1) == want("#E2DFD6")
    assert len(obs["wall_GF_N"].data.materials) == 1
    assert colour(obs["slab_GF"]) == colour(obs["plinth"]) == colour(obs["band_GF"]) == want("#2F5545")
    win = obs["window_GF_S_1"]
    assert [colour(win, i) for i in (0, 2, 3)] == [want(c["frame"]), want(c["sill"]), want("#556677")]
    door = obs["door_GF_S_0"]
    assert [colour(door, i) for i in (0, 1, 2, 3)] == [want(c["door_frame"]), want(c["door"]), want(c["canopy"]), want(c["steps"])]
    assert obs["band_GF"].get("kind") == "band" and obs["band_GF"].get("storey") == "GF"
    # the new parts sit where the Python solids say: canopy, steps and bands by bounding box
    sl = solids.solids(s)
    band = solids.bounds([x for x in sl if x["kind"] == "band"], skip=())
    lo = [min((obs["band_GF"].matrix_world @ core.Vector(v))[k] for v in obs["band_GF"].bound_box) for k in range(3)]
    hi = [max((obs["band_GF"].matrix_world @ core.Vector(v))[k] for v in obs["band_GF"].bound_box) for k in range(3)]
    assert max(abs(a - b) for a, b in zip(lo + hi, band[0] + band[1])) < 1e-5
