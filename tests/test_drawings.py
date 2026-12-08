import json
import os
import xml.etree.ElementTree as ET

import pytest

from shared import drawings, generate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def specs():
    out = [(t["id"], generate.generate(t["kind"], t["params"], t["title"])) for t in generate.TEMPLATES]
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        out.append(("l-shape", json.load(f)))
    return out


@pytest.mark.parametrize("name,spec", specs(), ids=lambda x: x if isinstance(x, str) else "")
@pytest.mark.parametrize("units", ["m", "ft"])
def test_every_view_is_valid_svg_with_title_block(name, spec, units):
    for v in drawings.views(spec):
        svg = drawings.drawing(spec, v, units)
        ET.fromstring(svg)                                   # well-formed XML
        assert "Draftworks, Tenth Day Labs" in svg
        assert "Concept, not for construction" in svg
        assert ("feet" if units == "ft" else "metres") in svg


def test_feet_labels():
    s = generate.generate("building", {})
    svg = drawings.drawing(s, "GF", "ft")
    assert "33' 7\"" in svg                                  # 10.23 m outer width
    assert "sq ft" in svg


def test_site_plan_only_with_a_plot():
    assert "site" not in drawings.views(generate.generate("building", {}))
    s = generate.generate("building", generate.TEMPLATES[2]["params"])
    assert drawings.views(s)[-1] == "site"
    svg = drawings.drawing(s, "site")
    assert "stroke-dasharray" in svg and "Road" in svg and "FSI" in svg


def test_names_are_escaped():
    s = generate.generate("building", {}, "A <b>&</b> house")
    svg = drawings.drawing(s, "GF")
    ET.fromstring(svg)
    assert "<b>" not in svg
