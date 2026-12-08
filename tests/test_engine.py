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
