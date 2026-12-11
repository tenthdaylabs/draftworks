"""Write the drawings (SVG and DXF) and the quantities CSV for a spec into a folder. Pure Python.
Building elevations are written twice as SVG: in the line style and in the colour style (name ending in -colour)."""
import json
import os

from . import drawings, dxf, quantities


def safe_name(view):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in view) or "view"


def write_drawings(spec, folder, units="m"):
    """Returns the relative paths written, for report.json."""
    d = os.path.join(folder, "drawings")
    os.makedirs(d, exist_ok=True)
    files = []
    for v in drawings.views(spec):
        n = safe_name(v)
        with open(os.path.join(d, n + ".svg"), "w", encoding="utf-8") as f:
            f.write(drawings.drawing(spec, v, units))
        with open(os.path.join(d, n + ".dxf"), "w", encoding="ascii", newline="\n") as f:
            f.write(dxf.dxf(spec, v))
        files += ["drawings/%s.svg" % n, "drawings/%s.dxf" % n]
        if drawings.elevation_side(v):          # elevations also in the colour style
            with open(os.path.join(d, n + "-colour.svg"), "w", encoding="utf-8") as f:
                f.write(drawings.drawing(spec, v, units, "colour"))
            files.append("drawings/%s-colour.svg" % n)
    q = quantities.quantities(spec)
    with open(os.path.join(folder, "quantities.csv"), "w", encoding="utf-8", newline="") as f:
        f.write(quantities.to_csv(q))
    with open(os.path.join(folder, "quantities.json"), "w", encoding="utf-8") as f:
        json.dump(q, f, indent=1)
    return files + ["quantities.csv", "quantities.json"]
