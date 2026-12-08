import io

import pytest

ezdxf = pytest.importorskip("ezdxf")

from shared import drawings, dxf, generate  # noqa: E402
from tests.test_drawings import specs  # noqa: E402


@pytest.mark.parametrize("name,spec", specs(), ids=lambda x: x if isinstance(x, str) else "")
def test_dxf_reads_back(name, spec):
    for v in drawings.views(spec):
        text = dxf.dxf(spec, v)
        text.encode("ascii")                                 # plain ASCII
        doc = ezdxf.read(io.StringIO(text))
        assert doc.dxfversion == "AC1009"                    # R12
        assert not doc.audit().has_errors
        msp = doc.modelspace()
        assert len(msp) > 10
        texts = " ".join(e.dxf.text for e in msp if e.dxftype() == "TEXT")
        assert "Draftworks, Tenth Day Labs" in texts
        for layer in doc.layers:
            assert layer.color not in (1, 2), "no red or yellow layers"


def test_plan_has_walls_doors_windows_and_rooms():
    s = generate.generate("building", {})
    doc = ezdxf.read(io.StringIO(dxf.dxf(s, "GF")))
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert {"A-WALL", "A-DOOR", "A-GLAZ", "A-ROOM-NAME", "A-ROOM-AREA", "A-DIMS", "A-STAIR"} <= layers
    arcs = [e for e in doc.modelspace() if e.dxftype() == "ARC"]
    assert len(arcs) == sum(1 for o in s["openings"] if o["wall"].startswith("GF_") and o["fill"]["type"] == "door")


def test_site_plan_layers_and_dashed_setback():
    s = generate.generate("building", generate.TEMPLATES[2]["params"])
    doc = ezdxf.read(io.StringIO(dxf.dxf(s, "site")))
    assert doc.layers.get("A-SETBACK").dxf.linetype == "DASHED"
    plot = [e for e in doc.modelspace() if e.dxf.layer == "A-PLOT" and e.dxftype() == "POLYLINE"][0]
    xs = [v.dxf.location.x for v in plot.vertices]
    assert max(xs) - min(xs) == pytest.approx(9.14, abs=1e-3)


def test_bridge_elevation_layers():
    s = generate.generate("bridge", {"type": "cable_stayed", "spans": [60, 150, 60]})
    doc = ezdxf.read(io.StringIO(dxf.dxf(s)))
    layers = {e.dxf.layer for e in doc.modelspace()}
    assert {"B-DECK", "B-PYLON", "B-CABLE", "B-GROUND"} <= layers
