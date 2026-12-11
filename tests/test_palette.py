"""Brand rule: no red and no yellow anywhere in the UI, the drawings, the default model colours or the ready palettes.
A colour a person picks is their own choice and is not checked."""
import colorsys
import os
import re

from shared import drawings, generate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["web/style.css", "web/app.js", "web/index.html", "web/viewer.js", "web/editor.js", "web/brand/favicon.svg", "web/brand/logo.svg",
         "web/brand/logo-mark.svg", "shared/drawings.py", "shared/generate.py", "shared/look.py", "engine/core.py"]
HEX = re.compile(r"(?:#|0x)([0-9A-Fa-f]{6})\b")


def warm(hexcode):
    r, g, b = (int(hexcode[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    hue *= 360
    return sat > 0.25 and 0.12 < light < 0.95 and (hue < 70 or hue > 330)


def test_no_red_or_yellow_in_source():
    bad = []
    for f in FILES:
        with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
            for m in HEX.finditer(fh.read()):
                if warm(m.group(1)):
                    bad.append((f, m.group(0)))
    assert not bad, bad


def test_no_red_or_yellow_in_the_shipped_palettes_and_part_colours():
    from shared import look
    found = [p["default"] for p in look.PARTS if p["default"]] + list(look.FIXED.values())
    for p in look.PALETTES:
        found += list(p["colours"].values())
    assert len(found) > 50
    bad = [c for c in found if warm(c.lstrip("#"))]
    assert not bad, bad


def test_no_red_or_yellow_in_drawings():
    for t in generate.TEMPLATES:
        s = generate.generate(t["kind"], t["params"])
        for v in drawings.views(s):
            for m in HEX.finditer(drawings.drawing(s, v)):
                assert not warm(m.group(1)), (t["id"], v, m.group(0))


def test_warm_detector_works():
    assert warm("F2B705") and warm("B3362B") and warm("B5533C")
    assert not warm("0B5D4B") and not warm("3DDC97") and not warm("14213D") and not warm("E6E9E4")
