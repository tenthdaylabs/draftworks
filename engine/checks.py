"""Acceptance checks: measure the built scene and compare with what the spec asked for."""
import bpy
from mathutils import Vector

from core import mesh_volume
from shared.quantities import quantities

# Mesh volumes must match the pure Python quantities within this fraction.
VOLUME_TOL = 0.01


def _bounds(kinds=None, skip=("ground", "context")):
    lo, hi, n = Vector((1e9,) * 3), Vector((-1e9,) * 3), 0
    for ob in bpy.context.scene.objects:
        k = ob.get("kind")
        if ob.type != "MESH" or k in skip or (kinds and k not in kinds):
            continue
        n += 1
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi, n


def _count(kind):
    return sum(1 for ob in bpy.context.scene.objects if ob.get("kind") == kind)


def run(spec):
    acc = spec.get("acceptance") or {}
    out = []

    def add(name, want, got, ok, unit=""):
        out.append({"name": name, "want": want, "got": got, "ok": bool(ok), "unit": unit})

    def near(a, b, tol):
        return abs(a - b) <= tol

    lo, hi, _ = _bounds()
    if spec["kind"] == "building":
        lo, hi, _ = _bounds(("wall", "slab", "plinth", "parapet", "roof"))
        wl, wh, _ = _bounds(("wall",))
        if "storey_count" in acc:
            got = len({ob.get("storey") for ob in bpy.context.scene.objects if ob.get("kind") == "slab"})
            add("Storeys", acc["storey_count"], got, got == acc["storey_count"])
        if "window_count" in acc:
            add("Windows and vents", acc["window_count"], _count("window"), _count("window") == acc["window_count"])
        if "door_count" in acc:
            add("Doors", acc["door_count"], _count("door"), _count("door") == acc["door_count"])
        if "footprint" in acc:
            got = [round(wh.x - wl.x, 2), round(wh.y - wl.y, 2)]
            add("Footprint over walls", acc["footprint"], got,
                near(got[0], acc["footprint"][0], 0.05) and near(got[1], acc["footprint"][1], 0.05), "m")
        if "height" in acc:
            add("Overall height", acc["height"], round(hi.z, 2), near(hi.z, acc["height"], 0.1), "m")
    else:
        dl, dh, _ = _bounds(("deck",))
        if "total_length" in acc:
            add("Total length", acc["total_length"], round(dh.x - dl.x, 2), near(dh.x - dl.x, acc["total_length"], 0.05), "m")
        if "deck_width" in acc:
            add("Deck width", acc["deck_width"], round(dh.y - dl.y, 2), near(dh.y - dl.y, acc["deck_width"], 0.05), "m")
        if "span_count" in acc:
            got = _count("pier") + _count("pylon") + 1
            add("Spans", acc["span_count"], got, got == acc["span_count"])
        if "min_clearance" in acc:
            sl, _, _ = _bounds(("deck", "girder", "truss"))
            add("Clearance under the deck", acc["min_clearance"], round(sl.z, 2), sl.z >= acc["min_clearance"] - 0.01, "m")
    # Cross-check: measure the built mesh volumes and compare with the pure Python quantities.
    q = quantities(spec)["check"]
    if spec["kind"] == "building":
        pairs = (("Wall volume, mesh vs quantities", ("wall",), q["walls_m3"]),
                 ("Slab volume, mesh vs quantities", ("slab",), q["slabs_m3"]))
        if "bands_m3" in q:      # floor bands, only when they are on
            pairs += (("Floor band volume, mesh vs quantities", ("band",), q["bands_m3"]),)
    else:
        pairs = (("Deck volume, mesh vs quantities", ("deck",), q["deck_m3"]),)
    vols = {}
    for name, kinds, want in pairs:
        got = sum(mesh_volume(ob) for ob in bpy.context.scene.objects if ob.type == "MESH" and ob.get("kind") in kinds)
        vols[kinds[0]] = round(got, 3)
        diff = abs(got - want) / want if want else abs(got)
        add(name, round(want, 3), round(got, 3), diff <= VOLUME_TOL, "m3")
    if acc.get("ground_contact"):
        add("Sits on the ground", "0.00", "%.2f" % lo.z, abs(lo.z) < 0.35, "m")
    stats = {"objects": sum(1 for o in bpy.context.scene.objects if o.type == "MESH"),
             "faces": sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH"),
             "size": [round(hi.x - lo.x, 2), round(hi.y - lo.y, 2), round(hi.z - lo.z, 2)],
             "mesh_volumes_m3": vols, "volume_tolerance": VOLUME_TOL}
    return out, stats
